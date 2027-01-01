#!/usr/bin/env python3
"""Load bounded, scoped startup context and emit Claude hook responses."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from nmem_startup import automatic_bridge_enabled, automatic_session_observation, render_automatic_session_context, memory_scope, session_observation, render_session_context, valid_context_bundle, valid_selection, render_host_session_context

TOTAL_TIMEOUT_SECONDS = 10.0
ATTEMPT_TIMEOUT_SECONDS = 7.0
MAX_RESPONSE_BYTES = 64 * 1024
COMPACT_GUIDANCE = """Context was compacted. If you discovered important insights,
save them before continuing:
nmem m add "<insight>" --title "<short title>" --importance 0.8"""
SKILL_USAGE_GUIDANCE = "After you actually use a Skill, including external Skills on local Mem, print `nmem-skill-used: <name>` on its own line in the final answer. Replace <name> with the Skill name. Omit it for discovery or reading alone. On Cloud, skip external Skills. Follow a managed Skill’s own usage line exactly once."
ROUTING_GUIDANCE = """[Nowledge Mem] For continuation, review, regression, release,
connector, prior-decision, cross-tool, or exact-history work, run one targeted
memory or thread search before concluding. Startup Context Bundle / Working
Memory is a briefing, not a substitute for that search. Use
nmem --json m search "query" -n 5 for durable knowledge, or
nmem --json t search "query" --limit 5 for prior conversations; inspect only
relevant results. Keep the configured identity and Space. If NMEM_CLI_PATH is
set, use its quoted value as the executable. If an AI Identity resolved a lane
and no NMEM_SPACE override is set, pass that existing lane with --space.
If retrieval is unavailable, say so briefly and continue; do not report a
failed search as no matches.
Before searching, briefly tell the user what prior context you are looking for.
Skip retrieval for trivial, independent tasks or an explicit fresh start.
Save durable decisions and learnings autonomously with
nmem m add "content" -t "Title" -i 0.8. For recurring procedural work, check
managed skills with MCP find_skills or nmem skills match "task"; for explicit feedback,
use report_skill_outcome with the returned ID and version. On Cloud, wait
for the exact saved Mem thread_id and include it to avoid double counting.
""" + "\n" + SKILL_USAGE_GUIDANCE
# Repeated on every prompt and retained in the transcript, so keep it to the
# routing decision. Startup and compaction carry the full guidance above.
PROMPT_GUIDANCE = """[Nowledge Mem] For continuation, review, regression, release,
connector, prior-decision, cross-tool, or exact-history work, run one targeted
nmem memory or thread search before concluding; the startup briefing is
not a substitute. Keep the configured identity and Space. If retrieval fails,
say so briefly; do not report a failed search as no matches.
""" + "\n" + SKILL_USAGE_GUIDANCE
# The graph route depends on the host. Claude Code reports how it was started;
# only Claude Desktop Code offers the inline widget.
DESKTOP_GRAPH_GUIDANCE = """[Nowledge Mem] Host: Claude Desktop Code. Load
claude-memory-graph before a Memory search so its widget helper performs the
search once, and follow it after a non-empty Memory search. Before any
explore_graph call, including an explicit graph request, pass its connector checks."""
TEXT_GRAPH_GUIDANCE = """[Nowledge Mem] Host: Claude Code without an inline
widget. Answer Memory searches in text. Do not call explore_graph, open a browser
or return a graph link unless the user asks to see the graph; then load
claude-memory-graph and pass its connector checks first."""
# Per-turn reminders of the same routes.
DESKTOP_GRAPH_PROMPT = "Desktop Code: load claude-memory-graph before a Memory search."
TEXT_GRAPH_PROMPT = ("No inline widget: answer Memory searches in text; no graph tool,"
                     " page or link unless the user asks.")


class ContextRead(NamedTuple):
    content: str
    source: str
    reason: str = ""
    scope: dict | None = None


def graph_guidance(*, prompt: bool = False) -> str:
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop":
        return DESKTOP_GRAPH_PROMPT if prompt else DESKTOP_GRAPH_GUIDANCE
    return TEXT_GRAPH_PROMPT if prompt else TEXT_GRAPH_GUIDANCE


def prompt_reminder_disabled() -> bool:
    return os.environ.get("NMEM_NO_PROMPT_REMINDER", "").strip() == "1"


def is_grok_runtime() -> bool:
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "").replace("\\", "/")
    return (
        any(
            os.environ.get(name)
            for name in (
                "GROK_SESSION_ID",
                "GROK_HOOK_EVENT",
                "GROK_WORKSPACE_ROOT",
                "GROK_PLUGIN_ROOT",
            )
        )
        or "/.grok/" in root
        or root.endswith("/.grok")
    )


def find_nmem() -> str | None:
    configured = os.environ.get("NMEM_CLI_PATH", "").strip()
    if configured:
        candidate = os.path.expandvars(os.path.expanduser(configured))
        return shutil.which(candidate)
    for name in ("nmem", "nmem.cmd", "nmem.exe"):
        if command := shutil.which(name):
            return command
    home = Path.home()
    candidates = [
        home / ".local/share/nowledge-mem/bin/nmem-wrapper",
        home / ".local/bin/nmem",
        Path("/usr/local/bin/nmem"),
        Path("/opt/homebrew/bin/nmem"),
    ]
    if local_app_data := os.environ.get("LOCALAPPDATA"):
        candidates.extend(
            [
                Path(local_app_data) / "Nowledge Mem CLI/bin/nmem.cmd",
                Path(local_app_data) / "Programs/Nowledge Mem/cli/nmem.cmd",
            ]
        )
    return next((str(path) for path in candidates if shutil.which(str(path))), None)


def escape_cmd_meta(value: str) -> str:
    return re.sub(r'([()%!^"<>&|;, *?])', r"^\1", value)


def batch_argument(value: str) -> str:
    value = re.sub(r'(\\*)"', lambda match: match[1] * 2 + '\\"', value)
    value = re.sub(r"(\\+)$", lambda match: match[1] * 2, value)
    # Batch shims parse arguments in cmd /c and again when forwarding %*.
    return escape_cmd_meta(escape_cmd_meta(f'"{value}"'))


def command_args(nmem: str, args: list[str]) -> list[str] | str:
    # WSL needs Windows interop, using an argument list rather than shell text.
    if nmem.lower().endswith(".cmd") and (
        os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP")
    ):
        if nmem.startswith("/mnt/") and len(nmem) > 7 and nmem[6] == "/":
            nmem = nmem[5].upper() + ":\\" + nmem[7:].replace("/", "\\")
        command = subprocess.list2cmdline([nmem, *args])
        return ["cmd.exe", "/d", "/s", "/c", f'"{command}"']
    if sys.platform == "win32" and nmem.lower().endswith(".cmd"):
        command = escape_cmd_meta(nmem.replace("/", "\\"))
        command += " " + " ".join(batch_argument(arg) for arg in args)
        shell = subprocess.list2cmdline([os.environ.get("COMSPEC", "cmd.exe")])
        # A string avoids Python applying CRT quoting to cmd's command text.
        return f'{shell} /d /v:off /s /c "{command}"'
    return [nmem, *args]


def read_json(
    nmem: str,
    args: list[str],
    timeout: float,
    *,
    allow_failure: bool = False,
    env: dict[str, str] | None = None,
) -> tuple[dict, str]:
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        result = subprocess.run(
            command_args(nmem, ["--json", *args]),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            env=env,
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        return {}, "timeout"
    except OSError:
        return {}, "cli_unavailable"
    if result.returncode != 0 and not allow_failure:
        return {}, "cli_error"
    if len(result.stdout.encode("utf-8")) > MAX_RESPONSE_BYTES:
        return {}, "response_too_large"
    try:
        payload = json.loads(result.stdout)
    except (ValueError, TypeError):
        if result.returncode == 2 and "--cloud-only" in (result.stderr or ""):
            return {}, "unsupported_flag"
        return {}, "invalid_response"
    if not isinstance(payload, dict):
        return {}, "invalid_response"
    if (
        payload.get("success") is False
        or payload.get("error")
        or payload.get("error_code")
    ):
        return (payload if allow_failure else {}), "cli_error"
    if result.returncode != 0:
        return payload, "cli_error"
    return payload, ""


def _mailbox_json(nmem, args, *, timeout_seconds):
    payload, error = read_json(nmem, args, timeout_seconds)
    return payload if not error else None


def _mailbox_result(nmem, args, *, timeout_seconds, env=None):
    payload, error = read_json(nmem, args, timeout_seconds, allow_failure=True, env=env)
    return (1 if error else 0, payload) if payload else None


def _run_nmem_outcome(
    nmem: str,
    args: list[str],
    *,
    timeout_seconds: float,
    env: dict[str, str] | None = None,
) -> tuple[int | None, dict | None, str]:
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        result = subprocess.run(
            command_args(nmem, ["--json", *args]),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(0.1, timeout_seconds),
            check=False,
            env=env,
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        return None, None, "timeout"
    except OSError:
        return None, None, "cli_unavailable"
    if len(result.stdout.encode("utf-8")) > MAX_RESPONSE_BYTES:
        return result.returncode, None, "response_too_large"
    try:
        payload = json.loads(result.stdout)
    except (ValueError, TypeError):
        if result.returncode == 2 and "--cloud-only" in (result.stderr or ""):
            return result.returncode, None, "unsupported_flag"
        return result.returncode, None, "invalid_response"
    if not isinstance(payload, dict):
        return result.returncode, None, "invalid_response"
    if (
        result.returncode == 2
        and payload.get("error") == "bad_arguments"
        and (
            payload.get("invalid_arg") == "--cloud-only"
            or "--cloud-only" in str(payload.get("message") or "")
        )
    ):
        return result.returncode, None, "unsupported_flag"
    return result.returncode, payload, ""


def _automatic_mailbox_result(nmem, args, *, timeout_seconds, env=None):
    return _run_nmem_outcome(nmem, args, timeout_seconds=timeout_seconds, env=env)


def space_args() -> list[str]:
    if space := os.environ.get("NMEM_SPACE", "").strip():
        return ["--space", space]
    if space_id := os.environ.get("NMEM_SPACE_ID", "").strip():
        return ["--space-id", space_id]
    return []


def local_fallback() -> str:
    scope = space_args()
    # Explicit lanes and identities must never inherit another lane's file.
    if (scope and scope[1].lower() != "default") or any(
        os.environ.get(name)
        for name in (
            "NMEM_AGENT_ID",
            "NMEM_HOST_AGENT_ID",
            "NMEM_APP_DATA",
            "NMEM_APP_CONFIG_DIR",
            "NMEM_CLI_CONFIG_DIR",
        )
    ):
        return ""
    folder = os.environ.get("NMEM_AI_NOW_HOME")
    if folder is not None and not folder.strip():
        return ""
    path = Path(folder).expanduser() if folder else Path.home() / "ai-now"
    try:
        return (path / "memory.md").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def load_context(total_timeout: float = TOTAL_TIMEOUT_SECONDS) -> ContextRead:
    reason = "cli_unavailable"
    deadline = time.monotonic() + total_timeout
    nmem = find_nmem()
    if nmem:
        scope = space_args()
        context_args = ["context", "--source-app", "claude-code"]
        for env_name, flag in (
            ("NMEM_AGENT_ID", "--agent-id"),
            ("NMEM_HOST_AGENT_ID", "--host-agent-id"),
        ):
            if value := os.environ.get(env_name, "").strip():
                context_args.extend([flag, value])
        selected = None
        isolated_mailbox = (os.environ.get("NMEM_BRIDGE_SESSION_MAILBOX") == "1"
                            or any(os.environ.get(key) for key in ("NMEM_AGENT_CONTEXT", "NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID")))
        if isolated_mailbox:
            selected = memory_scope(find_nmem=find_nmem, read_json=_mailbox_json,
                                    validate_selection=valid_selection,
                                    source_app="claude-code",
                                    timeout_seconds=max(0.001, min(3.0, deadline - time.monotonic())))
            if selected is None:
                return ContextRead("", "", "scope_unresolved")
            if "bundle_args" in selected:
                attempts = [(selected["bundle_args"], "Context Bundle", selected)]
                if selected["args"]:
                    attempts.append((selected["args"], "Working Memory", None))
            else:
                attempts = [(selected["args"], "Working Memory", None)]
        else:
            attempts = [(context_args + scope, "Context Bundle", None)]
        # Without a resolved lane, an identity-owned context cannot fall back
        # to an anonymous default-space Working Memory read.
        if not isolated_mailbox and (scope or not any(
            os.environ.get(key) for key in ("NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID")
        )):
            attempts.append((["wm", "read", *scope], "Working Memory", None))
        for args, source, expected_bundle in attempts:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                reason = "timeout"
                break
            payload, error = read_json(
                nmem, args, min(ATTEMPT_TIMEOUT_SECONDS, remaining)
            )
            if error:
                reason = error
                continue
            if expected_bundle and not valid_context_bundle(
                payload, agent_id=expected_bundle["agent_id"], space_id=expected_bundle["space_id"]
            ):
                return ContextRead("", "", "bundle_scope_mismatch")
            if payload.get("exists") is False:
                reason = "no_briefing"
                continue
            for key in ("rendered_markdown", "content"):
                content = payload.get(key)
                if isinstance(content, str) and content.strip():
                    return ContextRead(content.strip(), source, scope=selected)
            reason = (
                "no_briefing"
                if any(
                    isinstance(payload.get(key), str)
                    for key in ("rendered_markdown", "content")
                )
                else "invalid_response"
            )
    if (os.environ.get("NMEM_BRIDGE_SESSION_MAILBOX") == "1"
            or any(os.environ.get(key) for key in ("NMEM_AGENT_CONTEXT", "NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID"))):
        return ContextRead("", "", reason)
    if content := local_fallback():
        return ContextRead(content, "legacy Default-space briefing")
    return ContextRead("", "", reason)


def write_response(event: str, content: str, message: str = "") -> None:
    response = {
        "hookSpecificOutput": {
            "hookEventName": event,
            "additionalContext": content,
        },
    }
    if message:
        response["systemMessage"] = message
    json.dump(response, sys.stdout, ensure_ascii=True)
    sys.stdout.write("\n")


def main(
    *,
    event: str = "SessionStart",
    raw: bool = False,
    compact: bool = False,
    timeout: float = TOTAL_TIMEOUT_SECONDS,
) -> int:
    # Grok discards passive hook stdout; keep its model-invoked skill path.
    if is_grok_runtime():
        return 0
    if event == "UserPromptSubmit":
        if prompt_reminder_disabled():
            return 0
        write_response(event, PROMPT_GUIDANCE.strip() + "\n" + graph_guidance(prompt=True))
        return 0
    deadline = time.monotonic() + timeout
    result = load_context(timeout)
    if raw:
        if result.content:
            print(result.content)
        return 0
    content = ROUTING_GUIDANCE.strip() + "\n\n" + graph_guidance()
    if result.content:
        content += "\n\n## Current Nowledge context\n\n" + result.content
        message = f"[Nowledge Mem] Loaded session context: {result.source}."
    elif result.reason == "no_briefing":
        message = "[Nowledge Mem] No startup briefing available. Targeted search remains available."
    else:
        message = f"[Nowledge Mem] Startup context unavailable ({result.reason}). Check /nowledge-mem:status."
    try:
        raw_payload = "" if sys.stdin.isatty() else sys.stdin.read(256 * 1024 + 1)
        payload = json.loads(raw_payload) if len(raw_payload.encode("utf-8")) <= 256 * 1024 else {}
        if not isinstance(payload, dict):
            payload = {}
    except (ValueError, OSError):
        payload = {}
    if host_context := render_host_session_context(payload, "claude-code"):
        content += "\n\n" + host_context
    if os.environ.get("NMEM_BRIDGE_SESSION_MAILBOX") == "1":
        # Registration is optional and follows the independent memory read.
        def bounded_read(nmem, args, *, timeout_seconds):
            remaining = deadline - time.monotonic()
            return _mailbox_json(nmem, args, timeout_seconds=min(timeout_seconds, remaining)) if remaining > 0 else None

        def bounded_result(nmem, args, *, timeout_seconds):
            remaining = deadline - time.monotonic()
            return _mailbox_result(nmem, args, timeout_seconds=min(timeout_seconds, remaining)) if remaining > 0 else None

        observation = session_observation(payload, host="claude-code", find_nmem=find_nmem,
                                          read_json=bounded_read, run_result=bounded_result,
                                          validate_selection=valid_selection,
                                          expected_context=result.scope.get("context") if result.scope else None)
        content += "\n\n" + render_session_context(observation, "claude-code")
    if automatic_bridge_enabled():
        def automatic_result(nmem, args, *, timeout_seconds, env=None):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return (None, None, "timeout")
            return _automatic_mailbox_result(nmem, args, timeout_seconds=min(timeout_seconds, remaining), env=env)
        automatic = automatic_session_observation(payload, host="claude-code", find_nmem=find_nmem,
            run_result=automatic_result, validate_selection=valid_selection,
            expected_context=result.scope.get("context") if result.scope else None)
        content += "\n\n" + render_automatic_session_context(automatic)
    if compact:
        content += "\n\n" + COMPACT_GUIDANCE
    write_response(event, content, message)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--event", choices=("SessionStart", "UserPromptSubmit"), default="SessionStart"
    )
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--timeout", type=float, default=TOTAL_TIMEOUT_SECONDS)
    options = parser.parse_args()
    try:
        # Raw subagent context is decoded as UTF-8 even on Windows pipes.
        sys.stdout.reconfigure(encoding="utf-8")
        raise SystemExit(
            main(
                event=options.event,
                raw=options.raw,
                compact=options.compact,
                timeout=options.timeout,
            )
        )
    except Exception:  # noqa: BLE001 - Lifecycle hooks must fail open.
        if options.event == "UserPromptSubmit" and prompt_reminder_disabled():
            raise SystemExit(0)
        if not options.raw and not is_grok_runtime():
            write_response(
                options.event,
                PROMPT_GUIDANCE.strip() + "\n" + graph_guidance(prompt=True)
                if options.event == "UserPromptSubmit"
                else ROUTING_GUIDANCE.strip() + "\n\n" + graph_guidance(),
                "[Nowledge Mem] Startup context unavailable. Check /nowledge-mem:status."
                if options.event == "SessionStart"
                else "",
            )
        raise SystemExit(0)
