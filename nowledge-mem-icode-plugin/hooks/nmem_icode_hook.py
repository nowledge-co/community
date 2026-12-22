#!/usr/bin/env python3
"""iCode user_prompt_submit hook for Nowledge Mem.

Behavior (fail-open: any error exits 0 without touching the result file):

- On the first prompt of a session (tracked per session id under
  ~/.nowledge-mem/icode-hook-state/), run ``nmem context`` (falling back to
  ``nmem working-memory``) and return it as the turn's ``system_reminder``.
- On later prompts, return a short recall/save reminder unless
  NMEM_ICODE_RECALL is ``first`` or ``off``.

Environment knobs:
- NMEM_ICODE_CONTEXT=off     disable context injection entirely
- NMEM_ICODE_RECALL=every|first|off   reminder frequency (default: every)
- NMEM_ICODE_TIMEOUT_SECONDS total CLI budget (default: 8, capped at 8)

iCode contract: the event payload is a JSON file at CHRYS_HOOK_PAYLOAD_FILE;
blocking hooks write a JSON object to CHRYS_HOOK_RESULT, and only a
``system_reminder`` string is honored for user_prompt_submit.
"""

from __future__ import annotations

import json
import hashlib
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_bridge_startup import bridge_automatic_session_hint, bridge_role_startup_hint
from agent_bridge_notices import bridge_notice_hint


RECALL_REMINDER = (
    "[Nowledge Mem] If this continues earlier work, a review, or a prior "
    "decision, search first (memory_search MCP tool, or nmem --json m search "
    '"query"). Save durable decisions, procedures, and learnings proactively '
    "(memory_add, or nmem m add \"...\"). Do not wait to be asked."
)

CONTEXT_PREFIX = (
    "[Nowledge Mem] Session context loaded below. Use it to resume work; "
    "search memories when past knowledge helps and save durable outcomes "
    "proactively."
)


def _state_dir() -> Path:
    override = os.environ.get("NMEM_CLI_CONFIG_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming" / ".nowledge-mem"
    else:
        base = Path.home() / ".nowledge-mem"
    path = base / "icode-hook-state"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _nmem_argv() -> list[str] | None:
    if shutil.which("nmem"):
        return ["nmem"]
    if shutil.which("uvx"):
        return ["uvx", "--from", "nmem-cli", "nmem"]
    return None


def _run_nmem(prefix: list[str], args: list[str], timeout: float) -> str | None:
    try:
        proc = subprocess.run(
            [*prefix, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    text = (proc.stdout or "").strip()
    return text or None


def _load_context(timeout: float) -> str | None:
    prefix = _nmem_argv()
    if prefix is None:
        return None
    deadline = time.monotonic() + timeout
    context = _run_nmem(prefix, ["context", "--source-app", "icode"], min(timeout, 6.0))
    if context:
        return context[:12000]
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None
    context = _run_nmem(prefix, ["working-memory"], remaining)
    return context[:12000] if context else None


def _already_injected(session_key: str) -> bool:
    marker = _state_dir() / f"{session_key}.json"
    return marker.exists()


def _mark_injected(session_key: str) -> None:
    marker = _state_dir() / f"{session_key}.json"
    try:
        marker.write_text(json.dumps({"context": True}) + "\n", encoding="utf-8")
    except OSError:
        pass


def _safe_session_key(payload: dict) -> str:
    scope = [payload.get("session_id"), payload.get("profile"), payload.get("cwd")]
    scope += [os.environ.get(key, "") for key in ("NMEM_API_URL", "NMEM_SPACE", "NMEM_AGENT_ID")]
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


def main() -> int:
    if os.environ.get("NMEM_ICODE_CONTEXT", "").strip().lower() == "off":
        return 0

    payload_file = os.environ.get("CHRYS_HOOK_PAYLOAD_FILE", "")
    if not payload_file:
        return 0
    try:
        payload = json.loads(Path(payload_file).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return 0
    except (OSError, ValueError):
        return 0

    if payload.get("event") != "user_prompt_submit":
        return 0
    if not payload.get("session_id"):
        return 0  # No session identity: do not share a context marker across sessions.

    recall_mode = os.environ.get("NMEM_ICODE_RECALL", "every").strip().lower()
    timeout = 8.0
    try:
        configured = float(os.environ.get("NMEM_ICODE_TIMEOUT_SECONDS", "8"))
        if math.isfinite(configured):
            timeout = min(8.0, max(1.0, configured))
    except ValueError:
        pass

    session_id = payload.get("session_id")
    session_key = _safe_session_key(payload)
    bridge_key = f"bridge-{session_key}"
    bridge_auto_key = f"bridge-auto-{session_key}"
    role_hint = "" if _already_injected(bridge_key) else bridge_role_startup_hint(host="icode", session_id=session_id)
    auto_hint = ""
    auto_attempted = False
    if not _already_injected(bridge_auto_key):
        auto_attempted = True
        auto_hint = bridge_automatic_session_hint("icode", session_id)
        if not auto_hint:
            _mark_injected(bridge_auto_key)
    hint = "\n\n".join(part for part in (role_hint, auto_hint) if part)
    reminder: str | None = None
    context = None

    if not _already_injected(session_key):
        context = _load_context(timeout)
        if context:
            reminder = f"{CONTEXT_PREFIX}\n\n{context}"
        elif recall_mode != "off":
            reminder = RECALL_REMINDER
    elif recall_mode == "every":
        reminder = RECALL_REMINDER

    reminder = "\n\n".join(part for part in (hint, bridge_notice_hint("icode", session_id), reminder) if part)
    if not reminder:
        return 0

    result_file = os.environ.get("CHRYS_HOOK_RESULT", "")
    if not result_file:
        return 0
    try:
        Path(result_file).write_text(
            json.dumps({"system_reminder": reminder}) + "\n", encoding="utf-8"
        )
    except OSError:
        return 0
    if context:
        _mark_injected(session_key)
    if role_hint:
        _mark_injected(bridge_key)
    if auto_attempted and auto_hint:
        _mark_injected(bridge_auto_key)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # fail-open: never break the host prompt flow
        raise SystemExit(0)
