#!/usr/bin/env python3
"""Best-effort Claude Code / Grok Build transcript capture for Nowledge Mem hooks."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


# The host-facing hook detaches this process, but its own queue handoff remains
# bounded so a missing or unhealthy CLI cannot leave background work hanging.
TOTAL_BUDGET_SECONDS = 12.0
PER_ATTEMPT_TIMEOUT_SECONDS = 5
SKILL_OUTCOME_TIMEOUT_SECONDS = 8
SAVE_RETRY_DELAYS_SECONDS = (0.0, 0.5, 1.5)
BACKGROUND_LEASE_STALE_SECONDS = 90.0
# `nmem t capture` only proves the observation was queued. A Thread is saved
# only once `nmem t capture-status` reports the CLI worker's acknowledgement.
# The detached worker has no host deadline; a foreground capture (PreCompact)
# runs inside the host's 35s hook timeout together with the enqueue budget.
BACKGROUND_CONFIRM_SECONDS = 60.0
FOREGROUND_CONFIRM_SECONDS = 15.0
CAPTURE_STATUS_POLL_SECONDS = 1.0
CAPTURE_STATUS_TIMEOUT_SECONDS = 5.0
CAPTURE_STATUS_TERMINAL = frozenset(
    {"acknowledged", "failed", "skipped", "disabled", "stalled"}
)
# Host conversation boundaries (#13281). The capture subprocess carries one in
# NMEM_CAPTURE_BOUNDARY so a pending automatic review can run soon after the
# conversation ends instead of waiting out the quiet window. Only events that
# end or compact a conversation set one; per-turn events (Stop) never do.
CAPTURE_BOUNDARY_ENV = "NMEM_CAPTURE_BOUNDARY"
CAPTURE_BOUNDARY_BY_EVENT = {
    "pre-compact": "pre_compact",
    "session-end": "session_end",
}
# A detached worker drains payloads queued by several events, so each queued
# payload records its own boundary under this private key.
PAYLOAD_BOUNDARY_KEY = "_nmem_capture_boundary"
DESKTOP_RECEIPT_KEY = "_nmem_desktop_receipt"
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

try:
    from skill_outcome import build_outcome_args, extract_skill_outcomes_from_file
except Exception:  # pragma: no cover - defensive for partial installs
    build_outcome_args = None
    extract_skill_outcomes_from_file = None


def _windows_no_window_kwargs() -> dict[str, int]:
    if sys.platform != "win32":
        return {}
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}


def _read_hook_input() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _background_state_root() -> Path:
    return Path(tempfile.gettempdir()) / "nowledge-mem" / "hook-save"


def _project_dir(payload: dict[str, Any]) -> str | None:
    """Return the directory the host keys this session's transcript under.

    Claude Code keys transcripts by its project directory, while the hook
    payload ``cwd`` follows a mid-session ``cd``, so ``CLAUDE_PROJECT_DIR``
    wins there. Grok Build keys a session by its session cwd
    (``summary.json`` ``info.cwd``) and sends that value as the payload
    ``cwd``, but sets ``GROK_WORKSPACE_ROOT`` and its ``CLAUDE_PROJECT_DIR``
    alias to the git root of that cwd. Discovery from the git root misses
    every session started in a repository subdirectory.
    """
    workspace = (
        os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
        or os.environ.get("GROK_WORKSPACE_ROOT", "").strip()
    )
    payload_cwd = _payload_value(payload, "cwd")
    if _host_runtime() == "grok":
        return payload_cwd or workspace or None
    return workspace or payload_cwd


def _background_session_key(payload: dict[str, Any]) -> str:
    session_id = _payload_value(payload, "session_id", "sessionId") or ""
    transcript_path = (
        _payload_value(payload, "transcript_path", "transcriptPath") or ""
    )
    cwd = _project_dir(payload)
    if session_id:
        identity = {"session_id": session_id}
    elif transcript_path:
        identity = {"transcript_path": transcript_path}
    else:
        identity = {"cwd": cwd}
    basis = {"runtime": _host_runtime(), **identity}
    if DESKTOP_RECEIPT_KEY in payload:
        # Confirmation jobs must not supersede a capture for the same session.
        basis["receipt_only"] = True
    encoded = json.dumps(basis, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _background_queue_dir(key: str) -> Path:
    return _background_state_root() / key


def _background_lease_path(key: str) -> Path:
    return _background_state_root() / f"{key}.worker"


def _enqueue_background_payload(key: str, payload: dict[str, Any]) -> None:
    queue_dir = _background_queue_dir(key)
    queue_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{time.time_ns()}-{os.getpid()}-{secrets.token_hex(4)}"
    pending = queue_dir / f".{stem}.tmp"
    ready = queue_dir / f"{stem}.json"
    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        pending.replace(ready)
    except Exception:
        try:
            pending.unlink()
        except OSError:
            pass
        raise


def _claim_background_worker(key: str) -> str | None:
    root = _background_state_root()
    root.mkdir(parents=True, exist_ok=True)
    lease = _background_lease_path(key)
    for _ in range(2):
        token = secrets.token_hex(16)
        try:
            fd = os.open(lease, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            try:
                stale = time.time() - lease.stat().st_mtime > BACKGROUND_LEASE_STALE_SECONDS
            except OSError:
                continue
            if not stale:
                return None
            try:
                lease.unlink()
            except OSError:
                return None
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{token} {os.getpid()} {time.time()}\n")
        return token
    return None


@contextmanager
def _background_execution_lock(key: str):
    """OS custody survives lease expiry and is released even on worker death.

    Never unlink this file: all workers must lock the same inode. Lease tokens
    only schedule launch; this lock owns actual queue consumption and capture.
    """
    lock_path = _background_state_root() / f"{key}.execution"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        if sys.platform == "win32":
            import msvcrt
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _background_lease_owned(key: str, token: str) -> bool:
    try:
        current = _background_lease_path(key).read_text(encoding="utf-8").split()
    except OSError:
        return False
    return bool(current) and current[0] == token


def _touch_background_worker(key: str, token: str) -> None:
    if not _background_lease_owned(key, token):
        return
    try:
        _background_lease_path(key).touch()
    except OSError:
        pass


def _release_background_worker(key: str, token: str) -> None:
    if not _background_lease_owned(key, token):
        return
    try:
        _background_lease_path(key).unlink()
    except OSError:
        pass


def _background_spawn_kwargs(log_handle: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": log_handle,
        "stderr": subprocess.STDOUT,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        kwargs["start_new_session"] = True
    return kwargs


def _spawn_background_worker(key: str, event: str, lease_token: str) -> bool:
    log_path = _background_state_root() / "background.log"
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--event",
        event,
        "--background-worker",
        key,
        "--lease-token",
        lease_token,
    ]
    try:
        with log_path.open("a", encoding="utf-8") as log_handle:
            subprocess.Popen(command, **_background_spawn_kwargs(log_handle))
        return True
    except Exception as exc:
        print(
            f"nowledge-mem: could not hand off {event} capture: {exc}",
            file=sys.stderr,
        )
        return False


def _dispatch_background_capture(payload: dict[str, Any], event: str) -> None:
    key = _background_session_key(payload)
    _enqueue_background_payload(key, payload)
    lease_token = _claim_background_worker(key)
    if lease_token is None:
        return
    if not _spawn_background_worker(key, event, lease_token):
        _release_background_worker(key, lease_token)


def _take_latest_background_payload(key: str) -> dict[str, Any] | None:
    queue_dir = _background_queue_dir(key)
    try:
        jobs = sorted(queue_dir.glob("*.json"))
    except OSError:
        return None
    if not jobs:
        return None

    payload: dict[str, Any] | None = None
    boundary: str | None = None
    for job in reversed(jobs):
        try:
            candidate = json.loads(job.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(candidate, dict):
            continue
        if payload is None:
            payload = candidate
        if boundary is None:
            boundary = _payload_capture_boundary(candidate)
        if payload is not None and boundary is not None:
            break
    # A later Stop must not discard a SessionEnd or PreCompact boundary that
    # an older queued payload reported.
    if payload is not None and boundary is not None:
        payload[PAYLOAD_BOUNDARY_KEY] = boundary

    # Every queued Stop points at the same session transcript. Processing the
    # newest payload subsumes older ones because `nmem t save` reads the latest
    # durable transcript and is idempotent.
    for job in jobs:
        try:
            job.unlink()
        except OSError:
            pass
    return payload


def _background_payload_pending(key: str) -> bool:
    try:
        return next(_background_queue_dir(key).glob("*.json"), None) is not None
    except OSError:
        return False


def _payload_value(payload: dict[str, Any], *keys: str) -> str | None:
    containers: list[dict[str, Any]] = [payload]
    for outer_key in ("input", "data"):
        nested = payload.get(outer_key)
        if isinstance(nested, dict):
            containers.append(nested)
            nested_input = nested.get("input")
            if isinstance(nested_input, dict):
                containers.append(nested_input)

    for container in containers:
        for key in keys:
            value = container.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _nmem_command() -> str | None:
    # Windows shims are wrapped by _build_nmem_command before execution.
    configured = os.environ.get("NMEM_CLI_PATH", "").strip()
    if configured:
        return shutil.which(os.path.expandvars(os.path.expanduser(configured)))
    return shutil.which("nmem") or shutil.which("nmem.cmd")


def _looks_like_grok_path(value: str | None) -> bool:
    if not value:
        return False
    normalized = value.replace("\\", "/")
    return "/.grok/" in normalized or normalized.endswith("/.grok")


def _host_runtime() -> str:
    if (
        os.environ.get("GROK_SESSION_ID")
        or os.environ.get("GROK_HOOK_EVENT")
        or os.environ.get("GROK_WORKSPACE_ROOT")
        or os.environ.get("GROK_PLUGIN_ROOT")
        or os.environ.get("GROK_PLUGIN_DATA")
        or _looks_like_grok_path(os.environ.get("CLAUDE_PLUGIN_ROOT"))
    ):
        return "grok"
    return "claude-code"


def _runtime_label(runtime: str) -> str:
    return "Grok Build" if runtime == "grok" else "Claude Code"


def _cmd_exe_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    parts = normalized.split("/")
    if (
        len(parts) > 3
        and parts[0] == ""
        and parts[1] == "mnt"
        and len(parts[2]) == 1
    ):
        return f"{parts[2].upper()}:\\" + "\\".join(parts[3:])
    if len(path) >= 3 and path[1] == ":" and path[2] in ("\\", "/"):
        return path.replace("/", "\\")
    if normalized.startswith("/"):
        wslpath = shutil.which("wslpath")
        if wslpath:
            try:
                proc = subprocess.run(
                    [wslpath, "-w", path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=2,
                    check=False,
                )
                converted = proc.stdout.strip()
                if proc.returncode == 0 and converted:
                    return converted
            except Exception:
                pass
        distro = os.environ.get("WSL_DISTRO_NAME")
        if distro:
            return "\\\\wsl.localhost\\" + distro + normalized.replace("/", "\\")
    return "nmem.cmd" if Path(path).name.lower() == "nmem.cmd" else path


def _escape_cmd_meta(value: str) -> str:
    return re.sub(r'([()%!^"<>&|;, *?])', r"^\1", value)


def _batch_argument(value: str) -> str:
    value = re.sub(r'(\\*)"', lambda match: match[1] * 2 + '\\"', value)
    value = re.sub(r"(\\+)$", lambda match: match[1] * 2, value)
    # Batch shims parse arguments in cmd /c and again when forwarding %*.
    return _escape_cmd_meta(_escape_cmd_meta(f'"{value}"'))


def _build_nmem_command(nmem: str, *args: str) -> list[str] | str:
    if sys.platform == "win32" and nmem.lower().endswith(".cmd"):
        # Native Windows: same verbatim command as nmem-hook-context.py. A list
        # would make Python CRT-quote the cmd text (\"), which cmd.exe rejects.
        command = _escape_cmd_meta(nmem.replace("/", "\\"))
        command += "".join(" " + _batch_argument(arg) for arg in args)
        shell = subprocess.list2cmdline([os.environ.get("COMSPEC", "cmd.exe")])
        return f'{shell} /d /v:off /s /c "{command}"'
    if nmem.lower().endswith(".cmd"):
        command_line = subprocess.list2cmdline([_cmd_exe_path(nmem), *args])
        return [
            "cmd.exe",
            "/s",
            "/c",
            # /s /c strips the first and last quote pair. Wrap the complete
            # command so a quoted .cmd path keeps its executable boundary.
            f'"{command_line}"',
        ]
    return [nmem, *args]


def _resolve_space_from_cwd(project_path: Path) -> str | None:
    """Resolve the Nowledge Mem space ONLY from an explicit ``$NMEM_SPACE``.

    Space is a user-owned concept: the plugin must never infer or invent one.
    We deliberately do NOT derive a space from the repo / cwd. The old
    git-basename derivation tagged every captured thread with a repo-named space
    the user never created, which then surfaced as an auto-created space in the
    app (e.g. just reading an open-source project spawned a "space"). When
    ``$NMEM_SPACE`` is unset, no ``--space`` is passed and the thread lands in
    the user's default space, exactly as if the user had not opted into spaces.

    ``project_path`` is retained for call-site compatibility but is intentionally
    unused now that no cwd-based inference happens.
    """
    del project_path  # no cwd/git inference — space must be explicit
    env_space = (os.environ.get("NMEM_SPACE") or "").strip().lower()
    return env_space or None


def _session_id(payload: dict[str, Any]) -> str:
    return _payload_value(payload, "session_id", "sessionId") or os.environ.get(
        "GROK_SESSION_ID", ""
    ).strip()


def _build_command(
    nmem: str,
    payload: dict[str, Any],
) -> list[str] | str:
    runtime = _host_runtime()
    session_id = _session_id(payload)
    if not session_id:
        return []
    args = [
        "--json",
        "t",
        "capture",
        "--from",
        runtime,
        "--session-id",
        session_id,
    ]

    cwd = _project_dir(payload)
    if cwd:
        project_path = Path(cwd).expanduser()
        project = str(project_path if nmem.lower().endswith(".cmd") else project_path.resolve())
        if nmem.lower().endswith(".cmd"):
            project = _cmd_exe_path(project)
        args.extend(["--project", project])

        space = _resolve_space_from_cwd(project_path)
        if space:
            args.extend(["--space", space])

    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    if transcript_path:
        transcript = str(Path(transcript_path).expanduser())
        if nmem.lower().endswith(".cmd"):
            transcript = _cmd_exe_path(transcript)
        args.extend(["--transcript-path", transcript])

    return _build_nmem_command(nmem, *args)


def _parse_json_object(stdout: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


_DESKTOP_GROK_EVENTS = {"stop": "stop", "session-end": "session_end"}
_DESKTOP_ROUTING_OVERRIDES = (
    "NMEM_CLI_PATH", "NMEM_API_URL", "NMEM_API_KEY", "NMEM_CLI_CONFIG_DIR",
    "NMEM_SESSION_CAPTURE_QUEUE_DIR", "NMEM_SPACE", "NMEM_SPACE_ID",
)
_DESKTOP_HANDOFF_TIMEOUT_SECONDS = 1.15


def _windows_desktop_nmem() -> Path | None:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None

    # Read the generated App shim as data. Launch its binary directly without
    # another shell, and never pick a standalone nmem from PATH for this queue.
    wrapper = Path(local_app_data) / "Nowledge Mem CLI" / "bin" / "nmem.cmd"
    try:
        with wrapper.open(encoding="utf-8") as handle:
            content = handle.read(4097)
        if len(content) > 4096:
            return None
        header = content.splitlines()
        if len(header) != 3 or header[:2] != [
            "@echo off", "REM nmem - Nowledge Mem CLI (Rust backend)",
        ]:
            return None
        launch = header[2]
        if not launch.startswith('"') or not launch.endswith('" %*'):
            return None
        binary = Path(launch[1:-4])
        if (
            binary.is_absolute()
            and binary.name.casefold() == "nmem.exe"
            and binary.is_file()
            and binary.with_name("nmem-server.exe").is_file()
        ):
            return binary
    except (OSError, UnicodeError, ValueError):
        pass
    return None


def _try_grok_desktop_capture(payload: dict[str, Any], event: str) -> bool:
    canonical_event = _DESKTOP_GROK_EVENTS.get(event)
    if (
        sys.platform != "win32"
        or canonical_event is None
        or _host_runtime() != "grok"
        or any(key in os.environ for key in _DESKTOP_ROUTING_OVERRIDES)
    ):
        return False
    session = _session_id(payload)
    binary = _windows_desktop_nmem()
    if not session or binary is None:
        return False

    observation = {
        "version": 1, "event": canonical_event, "source_app": "grok",
        "session_id": session,
    }
    if cwd := _project_dir(payload):
        try:
            observation["project"] = str(Path(cwd).expanduser().resolve())
        except (OSError, RuntimeError, ValueError):
            return False
    transcript = _payload_value(payload, "transcript_path", "transcriptPath")
    if transcript:
        try:
            observation["transcript_path"] = str(Path(transcript).expanduser())
        except (OSError, RuntimeError, ValueError):
            return False
    try:
        child = subprocess.Popen(
            [str(binary), "--json", "hook", "capture", "--defer-to-desktop"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", env=_capture_env(None),
            **_windows_no_window_kwargs(),
        )
    except OSError:
        # The start failed before the CLI could enqueue.
        return False
    try:
        stdout, _ = child.communicate(json.dumps(observation), timeout=_DESKTOP_HANDOFF_TIMEOUT_SECONDS)
    except (subprocess.TimeoutExpired, OSError, UnicodeError):
        try:
            child.kill()
            child.wait(timeout=.05)
        except (OSError, subprocess.TimeoutExpired):
            pass
        _record_capture_outcome(event, session, "unconfirmed", detail="Desktop capture was not confirmed")
        return True

    receipt = _parse_json_object(stdout) or {}
    status, reason = receipt.get("status"), receipt.get("reason")
    if (
        child.returncode == 0
        and status == "skipped"
        and reason == "desktop_capture_consumer_unavailable"
    ) or (
        child.returncode == 2
        and status == "rejected"
        and reason == "error: unexpected argument '--defer-to-desktop' found"
    ) or (
        child.returncode == 2
        and receipt.get("error") == "bad_arguments"
        and (
            receipt.get("invalid_arg") in ("hook", "--defer-to-desktop")
            or (
                isinstance(receipt.get("message"), str)
                and "unrecognized subcommand 'hook'" in receipt["message"]
            )
        )
    ):
        return False
    if child.returncode == 0 and status == "skipped" and reason == "automatic_capture_disabled":
        _record_capture_outcome(event, session, "disabled", detail="automatic capture is disabled")
    elif (
        child.returncode == 0
        and status == "enqueued"
        and isinstance(queue_key := receipt.get("queue_key"), str)
        and queue_key.startswith("desktop-")
    ):
        _record_capture_outcome(
            event, session, "unconfirmed", queue_key=queue_key,
            detail="Desktop accepted the pending capture",
        )
        if transcript and extract_skill_outcomes_from_file is not None and build_outcome_args is not None:
            pending = {**payload, DESKTOP_RECEIPT_KEY: {"queue_key": queue_key, "binary": str(binary)}}
            try:
                _dispatch_background_capture(pending, event)
            except OSError:
                # Capture is already durable. The optional receipt reader can fail independently.
                pass
    else:
        # A launch can fail after enqueue. Keep one owner for uncertain results.
        _record_capture_outcome(event, session, "unconfirmed", detail="Desktop capture was not confirmed")
    return True


def _capture_has_result(stdout: str) -> bool:
    payload = _parse_json_object(stdout)
    return payload is not None and payload.get("status") == "enqueued"


def _capture_disabled(stdout: str) -> bool:
    payload = _parse_json_object(stdout)
    return (
        payload is not None
        and payload.get("status") == "skipped"
        and payload.get("reason") == "automatic_capture_disabled"
    )


def _payload_capture_boundary(payload: dict[str, Any]) -> str | None:
    boundary = payload.get(PAYLOAD_BOUNDARY_KEY)
    if boundary in CAPTURE_BOUNDARY_BY_EVENT.values():
        return boundary
    return None


def _with_capture_boundary(payload: dict[str, Any], event: str) -> dict[str, Any]:
    """Record the boundary this hook event reports, and only that one."""
    marked = dict(payload)
    marked.pop(PAYLOAD_BOUNDARY_KEY, None)
    marked.pop(DESKTOP_RECEIPT_KEY, None)
    boundary = CAPTURE_BOUNDARY_BY_EVENT.get(event)
    if boundary:
        marked[PAYLOAD_BOUNDARY_KEY] = boundary
    return marked


def _capture_env(boundary: str | None) -> dict[str, str]:
    # Never inherit a boundary: a per-turn capture must not claim one.
    env = os.environ.copy()
    env.pop(CAPTURE_BOUNDARY_ENV, None)
    if boundary:
        env[CAPTURE_BOUNDARY_ENV] = boundary
    return env


def _run_command(
    command: list[str] | str,
    timeout: float,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        **_windows_no_window_kwargs(),
    )


def _transcript_fingerprint(transcript_path: str | None) -> dict[str, Any]:
    if not transcript_path:
        return {"path": "", "exists": False}
    path = Path(transcript_path).expanduser()
    try:
        stat_result = path.stat()
    except OSError:
        return {"path": str(path), "exists": False}
    return {
        "path": str(path),
        "exists": True,
        "size": stat_result.st_size,
        "mtime_ns": stat_result.st_mtime_ns,
    }


def _skill_outcome_state_root() -> Path:
    plugin_data = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("GROK_PLUGIN_DATA")
    if plugin_data:
        return Path(plugin_data).expanduser() / "skill-outcomes"
    cache_home = os.environ.get("XDG_CACHE_HOME")
    cache_root = Path(cache_home).expanduser() if cache_home else Path.home() / ".cache"
    return cache_root / "nowledge-mem" / "hook-skill-outcomes"


def _skill_outcome_lock_path(
    payload: dict[str, Any],
    skill_id: str,
    version: str,
) -> Path:
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    basis = {
        "host": _host_runtime(),
        "session_id": _payload_value(payload, "session_id", "sessionId")
        or os.environ.get("GROK_SESSION_ID", "").strip(),
        "transcript": _transcript_fingerprint(transcript_path),
        "skill_id": skill_id,
        "version": version,
    }
    encoded = json.dumps(basis, sort_keys=True, separators=(",", ":"))
    key = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return _skill_outcome_state_root() / f"{key}.reported"


def _claim_skill_outcome_report(
    payload: dict[str, Any],
    skill_id: str,
    version: str,
) -> Path | None:
    lock_path = _skill_outcome_lock_path(payload, skill_id, version)
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return None
    except OSError:
        return lock_path
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(str(time.time()))
        handle.write("\n")
    return lock_path


def _release_skill_outcome_claim(lock_path: Path | None) -> None:
    if lock_path is None:
        return
    try:
        lock_path.unlink()
    except OSError:
        pass


def _report_skill_outcomes(nmem: str, payload: dict[str, Any], heartbeat=None) -> None:
    if extract_skill_outcomes_from_file is None or build_outcome_args is None:
        return
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    deadline = time.monotonic() + SKILL_OUTCOME_TIMEOUT_SECONDS
    outcomes = extract_skill_outcomes_from_file(transcript_path, heartbeat=heartbeat)
    for skill_id, version in outcomes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print("nowledge-mem: optional skill outcomes skipped: reporting time limit", file=sys.stderr)
            break
        if heartbeat is not None:
            heartbeat()
        lock_path = _claim_skill_outcome_report(payload, skill_id, version)
        if lock_path is None:
            continue
        command = _build_nmem_command(nmem, *build_outcome_args(skill_id, version))
        try:
            proc = _run_command(command, remaining)
        except subprocess.TimeoutExpired:
            _release_skill_outcome_claim(lock_path)
            print(
                f"nowledge-mem: skill outcome report timed out for {skill_id}@{version}",
                file=sys.stderr,
            )
            continue
        except Exception as exc:
            _release_skill_outcome_claim(lock_path)
            print(
                f"nowledge-mem: skill outcome report failed for {skill_id}@{version}: {exc}",
                file=sys.stderr,
            )
            continue
        if proc.returncode == 0:
            continue
        _release_skill_outcome_claim(lock_path)
        message = (proc.stderr or proc.stdout or "").strip()
        if message:
            print(
                f"nowledge-mem: skill outcome report skipped for {skill_id}@{version}: {message}",
                file=sys.stderr,
            )


def _run_capture_with_retries(
    command: list[str] | str,
    env: dict[str, str] | None = None,
) -> tuple[dict[str, Any] | None, int, str]:
    """Run ``nmem t capture`` until it acknowledges the enqueue.

    Returns the enqueue response (``status`` is ``enqueued`` or a
    ``skipped`` automatic-capture-disabled answer), or ``None``.
    """
    last_returncode = 0
    last_stderr = ""
    start = time.monotonic()

    for delay in SAVE_RETRY_DELAYS_SECONDS:
        if delay:
            time.sleep(delay)

        # Bound the whole loop under the hooks.json 35s kill: give this attempt
        # what is left of the budget, capped at PER_ATTEMPT_TIMEOUT. Stop once
        # there is no meaningful time left rather than starting a doomed attempt.
        remaining = TOTAL_BUDGET_SECONDS - (time.monotonic() - start)
        if remaining <= 1.0:
            break
        attempt_timeout = min(PER_ATTEMPT_TIMEOUT_SECONDS, remaining)

        try:
            proc = _run_command(command, attempt_timeout, env)
        except subprocess.TimeoutExpired:
            last_returncode = 124
            last_stderr = (
                f"capture attempt timed out after {attempt_timeout:.0f}s"
            )
            continue

        last_returncode = proc.returncode
        last_stderr = (
            proc.stderr
            or (proc.stdout if proc.returncode != 0 else "")
            or ""
        )

        stdout = proc.stdout or ""
        if proc.returncode == 0 and (
            _capture_has_result(stdout) or _capture_disabled(stdout)
        ):
            return _parse_json_object(stdout), last_returncode, last_stderr

    return None, last_returncode, last_stderr


def _capture_state_root() -> Path:
    plugin_data = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("GROK_PLUGIN_DATA")
    if plugin_data:
        return Path(plugin_data).expanduser()
    return _background_state_root()


def _record_capture_outcome(
    event: str,
    session_id: str,
    status: str,
    *,
    queue_key: str | None = None,
    thread_ids: list[str] | None = None,
    detail: str | None = None,
) -> None:
    """Persist the latest capture outcome where `/status` checks can read it."""
    record = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "runtime": _host_runtime(),
        "event": event,
        "session_id": session_id,
        "status": status,
        "queue_key": queue_key,
        "thread_ids": thread_ids or [],
        "detail": detail,
    }
    path = _capture_state_root() / "last-capture.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        pending.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        pending.replace(path)
    except OSError:
        pass


def _shell_command(args: list[str]) -> str:
    """Render a command the user can paste, quoted for the host platform."""
    if sys.platform == "win32":
        return subprocess.list2cmdline(args)
    return " ".join(shlex.quote(arg) for arg in args)


def _capture_status_command(nmem: str, queue_key: str) -> str:
    return _shell_command([nmem, "--json", "t", "capture-status", "--queue-key", queue_key])


def _diagnostic_save_command(payload: dict[str, Any], session_id: str, nmem: str) -> str:
    """Foreground command that reproduces the queued save and prints its error.

    ``nmem`` is the executable the capture itself ran, so the suggestion
    reproduces the same client even when it is not the first ``nmem`` on PATH.
    """
    args = [nmem, "--json", "t", "save", "--from", _host_runtime(), "--session-id", session_id]
    cwd = _project_dir(payload)
    if cwd:
        args.extend(["--project", cwd])
    space = _resolve_space_from_cwd(Path(cwd or "."))
    if space:
        args.extend(["--space", space])
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    if transcript_path:
        args.extend(["--session-file", transcript_path])
    return _shell_command(args)


def _wait_for_capture(
    nmem: str,
    queue_key: str,
    budget_seconds: float,
    heartbeat: Any = None,
) -> tuple[str, dict[str, Any] | None, str]:
    """Poll the CLI capture queue until the observation reaches a terminal state.

    Returns ``(status, state, detail)`` where status is a terminal queue state
    or ``unconfirmed`` when the CLI cannot report one within the budget.
    """
    command = _build_nmem_command(nmem, "--json", "t", "capture-status", "--queue-key", queue_key)
    deadline = time.monotonic() + budget_seconds
    state: dict[str, Any] | None = None
    detail = "capture status did not settle in time"
    while True:
        if heartbeat is not None:
            heartbeat()
        remaining = deadline - time.monotonic()
        try:
            proc = _run_command(command, max(1.0, min(CAPTURE_STATUS_TIMEOUT_SECONDS, remaining)))
        except subprocess.TimeoutExpired:
            proc = None
            detail = "capture status timed out"
        except Exception as exc:
            return "unconfirmed", state, f"capture status unavailable: {exc}"
        if proc is not None:
            if proc.returncode != 0:
                message = (proc.stderr or proc.stdout or "").strip().splitlines()
                return (
                    "unconfirmed",
                    state,
                    "this nmem cannot report capture status"
                    + (f" ({message[-1]})" if message else ""),
                )
            state = _parse_json_object(proc.stdout or "")
            status = str((state or {}).get("status") or "")
            if status in CAPTURE_STATUS_TERMINAL:
                return status, state, ""
            if status == "unavailable":
                detail = "capture queue is unavailable for this connection"
            elif status:
                detail = f"capture still {status}"
        if time.monotonic() + CAPTURE_STATUS_POLL_SECONDS >= deadline:
            return "unconfirmed", state, detail
        time.sleep(CAPTURE_STATUS_POLL_SECONDS)


def _acknowledged_thread_ids(state: dict[str, Any] | None) -> list[str]:
    rows = (state or {}).get("acknowledgments")
    if not isinstance(rows, list):
        return []
    return [
        str(row["thread_id"])
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("thread_id"), str) and row["thread_id"]
    ]


def _capture_payload(
    event: str,
    payload: dict[str, Any],
    heartbeat: Any = None,
    confirm_seconds: float | None = None,
) -> int:
    session_id = _session_id(payload)
    if DESKTOP_RECEIPT_KEY in payload:
        receipt = payload[DESKTOP_RECEIPT_KEY]
        binary = _windows_desktop_nmem()
        if (
            isinstance(receipt, dict)
            and binary is not None
            and receipt.get("binary") == str(binary)
            and isinstance(queue_key := receipt.get("queue_key"), str)
            and queue_key.startswith("desktop-")
        ):
            _complete_capture(event, payload, str(binary), queue_key, heartbeat, confirm_seconds)
        return 0
    nmem = _nmem_command()
    if not nmem:
        detail = "nmem was not found on PATH (set NMEM_CLI_PATH to the nmem executable)"
        print(f"nowledge-mem: {event} capture failed: {detail}", file=sys.stderr)
        _record_capture_outcome(event, session_id, "failed", detail=detail)
        return 0

    command = _build_command(nmem, payload)
    if not command:
        print(f"nowledge-mem: {event} capture skipped without session identity", file=sys.stderr)
        _record_capture_outcome(
            event, session_id, "skipped", detail="hook input had no session identity"
        )
        return 0

    try:
        enqueued, returncode, stderr = _run_capture_with_retries(
            command, _capture_env(_payload_capture_boundary(payload))
        )
    except Exception as exc:
        print(f"nowledge-mem: {event} capture failed: {exc}", file=sys.stderr)
        _record_capture_outcome(event, session_id, "failed", detail=str(exc))
        return 0

    if returncode != 0:
        message = stderr.strip()
        if message:
            print(f"nowledge-mem: {event} capture skipped: {message}", file=sys.stderr)
        _record_capture_outcome(event, session_id, "failed", detail=message or None)
        return 0

    if not enqueued:
        print(
            f"nowledge-mem: {event} capture skipped: no flushed transcript found",
            file=sys.stderr,
        )
        _record_capture_outcome(
            event, session_id, "skipped", detail="nmem did not queue the capture"
        )
        return 0

    if enqueued.get("status") == "skipped":
        print(
            f"nowledge-mem: {event} capture skipped: automatic capture is disabled "
            "for this Mem connection",
            file=sys.stderr,
        )
        _record_capture_outcome(
            event, session_id, "disabled", detail="automatic capture is disabled"
        )
        return 0

    queue_key = enqueued.get("queue_key")
    return _complete_capture(event, payload, nmem, queue_key, heartbeat, confirm_seconds)


def _complete_capture(
    event: str,
    payload: dict[str, Any],
    nmem: str,
    queue_key: str | None,
    heartbeat: Any,
    confirm_seconds: float | None,
) -> int:
    label = _runtime_label(_host_runtime())
    session_id = _session_id(payload)
    if isinstance(queue_key, str) and queue_key:
        budget = FOREGROUND_CONFIRM_SECONDS if confirm_seconds is None else confirm_seconds
        status, state, detail = _wait_for_capture(nmem, queue_key, budget, heartbeat)
    else:
        queue_key = None
        status, state, detail = "unconfirmed", None, "nmem returned no capture queue key"

    thread_ids = _acknowledged_thread_ids(state)
    if status == "acknowledged":
        _record_capture_outcome(
            event, session_id, "saved", queue_key=queue_key, thread_ids=thread_ids
        )
        _report_skill_outcomes(nmem, payload, heartbeat=heartbeat)
        if event == "pre-compact":
            print(f"Nowledge Mem saved the current {label} thread before compaction.")
        return 0

    if status == "skipped":
        # The CLI admitted the observation but found no conversation to save yet.
        _record_capture_outcome(
            event,
            session_id,
            "skipped",
            queue_key=queue_key,
            detail="no conversation to save yet",
        )
        return 0

    status_hint = _capture_status_command(nmem, queue_key) if queue_key else ""
    diagnose = _diagnostic_save_command(payload, session_id, nmem)
    if status == "unconfirmed":
        message = (
            f"nowledge-mem: {event} capture not confirmed for {label} session {session_id}: "
            f"{detail}. Check: {status_hint or diagnose}"
        )
    else:
        # A queue that stalls or fails can follow a successful Thread save whose
        # acknowledgement was lost, so this state proves neither that a Thread
        # exists nor that none does. Report what was observed and point at the
        # places that can settle it.
        detail = (
            f"capture status: {status}; the save was queued but no saved-Thread "
            "confirmation arrived"
        )
        message = (
            f"nowledge-mem: {event} capture {status} for {label} session {session_id} "
            f"({detail}). It is not known whether a Thread was saved. "
            f"Inspect with: {_shell_command([nmem, 't', 'list'])}"
            + (f" ; queue: {status_hint}" if status_hint else "")
            + f" ; reproduce and see the error with: {diagnose}"
        )
    print(message, file=sys.stderr)
    _record_capture_outcome(
        event,
        session_id,
        "unconfirmed" if status == "unconfirmed" else "failed",
        queue_key=queue_key,
        detail=detail or f"capture status: {status}",
    )
    return 0


def _drain_background_capture(key: str, event: str, lease_token: str) -> int:
    # A rejected contender must settle its lease before its last lock probe.
    # Otherwise the owner may see that fresh lease, decline successor launch,
    # and exit just before the contender deletes it (stranding queued work).
    for attempt in range(2):
        with _background_execution_lock(key) as acquired:
            if acquired:
                _drain_background_capture_owned(key, event, lease_token)
                break
        if attempt == 0:
            _release_background_worker(key, lease_token)
    else:
        # An owner still holds custody after our lease settlement; its final
        # post-unlock pending check is responsible for any queued work.
        return 0
    # Check after releasing execution custody. A launched successor can now
    # consume the queue; if none was launched, reclaim the scheduling lease.
    if _background_payload_pending(key):
        successor_token = _claim_background_worker(key)
        if successor_token is not None:
            return _drain_background_capture(key, event, successor_token)
    return 0


def _drain_background_capture_owned(key: str, event: str, lease_token: str) -> None:
    try:
        while True:
            _touch_background_worker(key, lease_token)
            payload = _take_latest_background_payload(key)
            if payload is None:
                break
            _capture_payload(
                event,
                payload,
                heartbeat=lambda: _touch_background_worker(key, lease_token),
                confirm_seconds=BACKGROUND_CONFIRM_SECONDS,
            )
    finally:
        _release_background_worker(key, lease_token)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--event",
        default="hook",
        choices=["pre-compact", "stop", "session-end", "subagent-stop", "hook"],
        help="Hook event label used only for diagnostics.",
    )
    parser.add_argument(
        "--detach",
        action="store_true",
        help="Queue this hook capture outside the host's Stop critical path.",
    )
    parser.add_argument("--background-worker", help=argparse.SUPPRESS)
    parser.add_argument("--lease-token", help=argparse.SUPPRESS)
    args = parser.parse_args()
    # A boundary reaches nmem only through _capture_env for the event that
    # reported it, never from the host's environment.
    os.environ.pop(CAPTURE_BOUNDARY_ENV, None)

    if args.background_worker:
        if not args.lease_token:
            return 0
        return _drain_background_capture(
            args.background_worker, args.event, args.lease_token
        )

    payload = _with_capture_boundary(_read_hook_input(), args.event)
    if args.detach:
        if _try_grok_desktop_capture(payload, args.event):
            return 0
        try:
            _dispatch_background_capture(payload, args.event)
        except Exception as exc:
            print(
                f"nowledge-mem: could not queue {args.event} capture: {exc}",
                file=sys.stderr,
            )
        return 0
    return _capture_payload(args.event, payload)


if __name__ == "__main__":
    raise SystemExit(main())
