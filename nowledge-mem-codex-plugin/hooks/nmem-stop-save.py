#!/usr/bin/env python3
"""Best-effort Codex transcript capture for Nowledge Mem Stop hooks."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


CAPTURE_DEADLINE_SECONDS = 105.0
CAPTURE_ATTEMPT_TIMEOUT_SECONDS = 25.0
MIN_CAPTURE_ATTEMPT_SECONDS = 1.0
SAVE_RETRY_DELAYS_SECONDS = (0.0, 1.0, 3.0, 6.0)
CAPTURE_LOCK_STALE_SECONDS = 90
SKILL_OUTCOME_TIMEOUT_SECONDS = 8.0
CAPTURE_ENQUEUE_TIMEOUT_SECONDS = 5.0
# Codex stops SessionEnd hooks after three seconds.
SESSION_END_ENQUEUE_TIMEOUT_SECONDS = 2.5
# Host conversation boundaries (#13281). Only the capture subprocess of an
# event that ends the conversation carries one, so a pending automatic review
# can run soon instead of after the quiet window. Stop runs after every turn
# and never reports a boundary.
CAPTURE_BOUNDARY_ENV = "NMEM_CAPTURE_BOUNDARY"
CAPTURE_BOUNDARY_BY_EVENT = {"session-end": "session_end"}
SESSION_NOT_FOUND_MARKERS = (
    "No codex sessions found",
    "Codex sessions directory not found",
    "Make sure Codex has created sessions",
)
CODEX_HOOK_SUCCESS_RESPONSE = {"continue": True, "suppressOutput": True}
DELEGATED_CONVERSATION_ORIGINATORS = frozenset({"raft-daemon", "slock-daemon"})
MAX_SESSION_META_BYTES = 256 * 1024
MAX_HOOK_INPUT_BYTES = 256 * 1024
_LAST_HOOK_PAYLOAD: dict[str, Any] = {}

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

try:
    from skill_outcome import build_outcome_args, extract_skill_outcomes_from_file
except Exception:  # pragma: no cover - defensive for partial installs
    build_outcome_args = None
    extract_skill_outcomes_from_file = None

from nmem_runtime import build_nmem_command as _build_nmem_command
from nmem_runtime import cmd_exe_path as _cmd_exe_path
from nmem_runtime import find_nmem_command as _find_nmem_command
from nmem_runtime import windows_no_window_kwargs as _windows_no_window_kwargs

try:
    from nmem_stop_maintenance import build_stop_response as _build_stop_response
except Exception:  # pragma: no cover - fail open for partial legacy installs
    _build_stop_response = None


def _write_hook_response(response: dict[str, Any] | None = None) -> None:
    json.dump(response or CODEX_HOOK_SUCCESS_RESPONSE, sys.stdout)
    sys.stdout.write("\n")


def _run_entrypoint() -> object:
    exit_code: object = 0
    try:
        exit_code = main()
    except SystemExit as exc:
        exit_code = exc.code
    finally:
        response = CODEX_HOOK_SUCCESS_RESPONSE
        if _build_stop_response is not None:
            try:
                response = _build_stop_response(_LAST_HOOK_PAYLOAD)
            except Exception:
                response = CODEX_HOOK_SUCCESS_RESPONSE
        _write_hook_response(response)
    return exit_code


def _read_hook_input() -> dict[str, Any]:
    global _LAST_HOOK_PAYLOAD
    # Codex sends UTF-8 over a pipe even when isolated Python on Windows
    # selects a legacy code page. Bound the original bytes before decoding.
    _LAST_HOOK_PAYLOAD = {}
    raw = b""
    try:
        if isinstance(sys.stdin, io.TextIOWrapper):
            raw = sys.stdin.buffer.read(MAX_HOOK_INPUT_BYTES + 1)
        else:  # Text-only streams supplied by embedded callers.
            raw = sys.stdin.read(MAX_HOOK_INPUT_BYTES + 1).encode("utf-8")
        if len(raw) > MAX_HOOK_INPUT_BYTES:
            _log(f"hook input rejected: oversized bytes_read={len(raw)}")
            return {}
        if not raw.strip():
            _log(f"hook input rejected: empty bytes_read={len(raw)}")
            return {}
        payload = json.loads(raw.decode("utf-8"))
    except UnicodeError:
        _log(f"hook input rejected: invalid_utf8 bytes_read={len(raw)}")
        return {}
    except json.JSONDecodeError:
        _log(f"hook input rejected: invalid_json bytes_read={len(raw)}")
        return {}
    if not isinstance(payload, dict):
        _log(f"hook input rejected: not_object bytes_read={len(raw)}")
        return {}
    _LAST_HOOK_PAYLOAD = payload
    return _LAST_HOOK_PAYLOAD


def _payload_value(payload: dict[str, Any], *keys: str) -> str | None:
    containers: list[dict[str, Any]] = [payload]
    for outer_key in ("input", "data", "payload"):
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


def _transcript_originator(transcript_path: str | None) -> str | None:
    """Read Codex's authoritative session originator without parsing the rollout."""
    if not transcript_path:
        return None

    try:
        with Path(transcript_path).expanduser().open("r", encoding="utf-8") as handle:
            for _ in range(8):
                line = handle.readline(MAX_SESSION_META_BYTES + 1)
                if not line:
                    return None
                if len(line) > MAX_SESSION_META_BYTES:
                    return None
                if not line.strip():
                    continue
                record = json.loads(line)
                if not isinstance(record, dict) or record.get("type") != "session_meta":
                    return None
                session = record.get("payload")
                if not isinstance(session, dict):
                    return None
                originator = session.get("originator")
                if isinstance(originator, str) and originator.strip():
                    return originator.strip().lower()
                return None
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return None


def _delegated_conversation_originator(payload: dict[str, Any]) -> str | None:
    originator = _transcript_originator(
        _payload_value(payload, "transcript_path", "transcriptPath")
    )
    if originator in DELEGATED_CONVERSATION_ORIGINATORS:
        return originator
    return None


def _log_path() -> Path:
    plugin_data = os.environ.get("PLUGIN_DATA") or os.environ.get("CLAUDE_PLUGIN_DATA")
    if plugin_data:
        return Path(plugin_data).expanduser() / "nowledge-mem-stop-hook.log"

    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home).expanduser() / "log" / "nowledge-mem-stop-hook.log"

    return Path.home() / ".codex" / "log" / "nowledge-mem-stop-hook.log"


def _log(message: str) -> None:
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass


def _deadline_after(seconds: float) -> float:
    return time.monotonic() + max(0.0, seconds)


def _remaining_seconds(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    return max(0.0, deadline - time.monotonic())


def _attempt_timeout_seconds(deadline: float | None) -> float | None:
    remaining = _remaining_seconds(deadline)
    if remaining is None:
        return CAPTURE_ATTEMPT_TIMEOUT_SECONDS
    if remaining < MIN_CAPTURE_ATTEMPT_SECONDS:
        return None
    return min(CAPTURE_ATTEMPT_TIMEOUT_SECONDS, remaining)


def _sleep_with_deadline(delay: float, deadline: float | None) -> bool:
    if delay <= 0:
        return _attempt_timeout_seconds(deadline) is not None
    remaining = _remaining_seconds(deadline)
    if remaining is None:
        time.sleep(delay)
        return True
    if remaining < MIN_CAPTURE_ATTEMPT_SECONDS:
        return False
    time.sleep(min(delay, max(0.0, remaining - MIN_CAPTURE_ATTEMPT_SECONDS)))
    return _attempt_timeout_seconds(deadline) is not None


def _timeout_message(prefix: str, timeout_seconds: float | None) -> str:
    if timeout_seconds is None:
        return f"{prefix} timed out"
    return f"{prefix} timed out after {timeout_seconds:.1f}s"


def _capture_lock_root(payload: dict[str, Any]) -> Path:
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home).expanduser() / "log" / "nowledge-mem-stop-hook-locks"

    derived = _derive_codex_home(_payload_value(payload, "transcript_path", "transcriptPath"))
    if derived:
        return derived / "log" / "nowledge-mem-stop-hook-locks"

    return Path.home() / ".codex" / "log" / "nowledge-mem-stop-hook-locks"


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


def _capture_lock_key(payload: dict[str, Any]) -> str:
    basis = {
        "event": "Stop",
        "session_id": _payload_value(payload, "session_id", "sessionId") or "",
        "cwd": _payload_value(payload, "cwd") or "",
        "transcript": _transcript_fingerprint(
            _payload_value(payload, "transcript_path", "transcriptPath")
        ),
    }
    encoded = json.dumps(basis, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _cleanup_stale_capture_locks(lock_root: Path, now: float) -> None:
    try:
        for lock_path in lock_root.glob("*.lock"):
            try:
                age = now - lock_path.stat().st_mtime
                if age > CAPTURE_LOCK_STALE_SECONDS:
                    lock_path.unlink()
            except OSError:
                continue
    except OSError:
        pass


def _claim_capture_event(payload: dict[str, Any]) -> bool:
    """Claim this Stop event so plugin and fallback hooks do not both import it."""
    lock_root = _capture_lock_root(payload)
    try:
        lock_root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _log(f"lock: unavailable ({exc}); continuing without duplicate guard")
        return True

    now = time.time()
    _cleanup_stale_capture_locks(lock_root, now)
    lock_path = lock_root / f"{_capture_lock_key(payload)}.lock"

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(lock_path, flags, 0o600)
    except FileExistsError:
        try:
            age = now - lock_path.stat().st_mtime
            if age > CAPTURE_LOCK_STALE_SECONDS:
                lock_path.unlink()
                fd = os.open(lock_path, flags, 0o600)
            else:
                return False
        except FileExistsError:
            return False
        except OSError:
            return False
    except OSError as exc:
        _log(f"lock: failed to claim ({exc}); continuing without duplicate guard")
        return True

    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(str(now))
        handle.write("\n")
    return True


def _nmem_command() -> str | None:
    return _find_nmem_command()


def _derive_codex_home(transcript_path: str | None) -> Path | None:
    if not transcript_path:
        return None
    path = Path(transcript_path).expanduser()
    for parent in (path.parent, *path.parents):
        if parent.name == "sessions":
            return parent.parent
    return None


def _build_env(payload: dict[str, Any], boundary: str | None = None) -> dict[str, str]:
    env = os.environ.copy()
    # Never inherit a boundary from the host process.
    env.pop(CAPTURE_BOUNDARY_ENV, None)
    if boundary:
        env[CAPTURE_BOUNDARY_ENV] = boundary
    if not env.get("CODEX_HOME"):
        derived = _derive_codex_home(_payload_value(payload, "transcript_path", "transcriptPath"))
        if derived:
            env["CODEX_HOME"] = str(derived)
    return env


def _build_save_command(
    nmem: str,
    payload: dict[str, Any],
    *,
    include_session_id: bool,
    json_output: bool = True,
) -> list[str]:
    args = (["--json"] if json_output else []) + [
        "t",
        "save",
        "--from",
        "codex",
        "--truncate",
    ]

    cwd = _payload_value(payload, "cwd")
    if cwd:
        project = str(Path(cwd).expanduser())
        if nmem.lower().endswith(".cmd"):
            project = _cmd_exe_path(project)
        args.extend(["--project", project])

    session_id = _payload_value(payload, "session_id", "sessionId")
    if include_session_id and session_id:
        args.extend(["--session-id", session_id])

    return _build_nmem_command(nmem, *args)


def _has_capture_context(payload: dict[str, Any]) -> bool:
    if _payload_value(payload, "transcript_path", "transcriptPath"):
        return True
    cwd = _payload_value(payload, "cwd")
    if not cwd:
        return False
    # Do not resolve relative paths against the hook process's directory or
    # enqueue a filesystem root as a substitute for an unknown project.
    project = Path(os.path.normpath(os.path.expanduser(cwd)))
    return project.is_absolute() and project != Path(project.anchor)


def _build_enqueue_command(nmem: str, payload: dict[str, Any]) -> list[str]:
    args = ["--json", "t", "capture", "--from", "codex"]
    session_id = _payload_value(payload, "session_id", "sessionId")
    if session_id:
        args.extend(["--session-id", session_id])
    cwd = _payload_value(payload, "cwd")
    if cwd:
        project = str(Path(cwd).expanduser())
        if nmem.lower().endswith(".cmd"):
            project = _cmd_exe_path(project)
        args.extend(["--project", project])
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    if transcript_path:
        transcript = str(Path(transcript_path).expanduser())
        if nmem.lower().endswith(".cmd"):
            transcript = _cmd_exe_path(transcript)
        args.extend(["--transcript-path", transcript])
    return _build_nmem_command(nmem, *args)


def _run_enqueue(
    nmem: str,
    payload: dict[str, Any],
    event: str = "stop",
) -> subprocess.CompletedProcess[str]:
    command = _build_enqueue_command(nmem, payload)
    boundary = CAPTURE_BOUNDARY_BY_EVENT.get(event)
    _log(f"enqueue: {subprocess.list2cmdline(command)} boundary={boundary or 'none'}")
    return subprocess.run(
        command,
        env=_build_env(payload, boundary),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=(
            SESSION_END_ENQUEUE_TIMEOUT_SECONDS
            if event == "session-end"
            else CAPTURE_ENQUEUE_TIMEOUT_SECONDS
        ),
        check=False,
        **_windows_no_window_kwargs(),
    )


def _enqueue_outcome(proc: subprocess.CompletedProcess[str]) -> str | None:
    if proc.returncode != 0:
        return None
    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("status") == "enqueued":
        return "enqueued"
    if (
        payload.get("status") == "skipped"
        and payload.get("reason") == "automatic_capture_disabled"
    ):
        return "automatic_capture_disabled"
    return None


def _background_spawn_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )
    else:
        kwargs["start_new_session"] = True
    return kwargs


def _dispatch_skill_outcomes(payload: dict[str, Any]) -> None:
    safe_payload = {
        "session_id": _payload_value(payload, "session_id", "sessionId"),
        "cwd": _payload_value(payload, "cwd"),
        "transcript_path": _payload_value(
            payload,
            "transcript_path",
            "transcriptPath",
        ),
    }
    safe_payload = {key: value for key, value in safe_payload.items() if value}
    if not safe_payload:
        return
    encoded = base64.urlsafe_b64encode(
        json.dumps(safe_payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--skill-outcome-payload",
        encoded,
    ]
    try:
        subprocess.Popen(command, **_background_spawn_kwargs())
    except Exception as exc:
        _log(f"skill-outcome: background dispatch failed: {exc}")


def _run_save(
    nmem: str,
    payload: dict[str, Any],
    *,
    include_session_id: bool,
    json_output: bool = True,
    timeout_seconds: float = CAPTURE_ATTEMPT_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    command = _build_save_command(
        nmem,
        payload,
        include_session_id=include_session_id,
        json_output=json_output,
    )
    _log(f"run: {subprocess.list2cmdline(command)}")
    return subprocess.run(
        command,
        env=_build_env(payload),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        check=False,
        **_windows_no_window_kwargs(),
    )


def _skill_outcome_lock_root(payload: dict[str, Any]) -> Path:
    return _capture_lock_root(payload) / "skill-outcomes"


def _skill_outcome_lock_path(
    payload: dict[str, Any],
    skill_id: str,
    version: str,
) -> Path:
    basis = {
        "host": "codex",
        "session_id": _payload_value(payload, "session_id", "sessionId") or "",
        "transcript": _transcript_fingerprint(
            _payload_value(payload, "transcript_path", "transcriptPath")
        ),
        "skill_id": skill_id,
        "version": version,
    }
    encoded = json.dumps(basis, sort_keys=True, separators=(",", ":"))
    key = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return _skill_outcome_lock_root(payload) / f"{key}.reported"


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
    except OSError as exc:
        _log(f"skill-outcome: lock unavailable ({exc}); reporting without guard")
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


def _report_skill_outcomes(
    nmem: str,
    payload: dict[str, Any],
    *,
    deadline: float | None = None,
) -> None:
    if extract_skill_outcomes_from_file is None or build_outcome_args is None:
        _log("skill-outcome: extractor unavailable")
        return
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    outcomes = extract_skill_outcomes_from_file(transcript_path)
    if not outcomes:
        return

    env = _build_env(payload)
    for skill_id, version in outcomes:
        remaining = _remaining_seconds(deadline)
        if remaining is not None and remaining < MIN_CAPTURE_ATTEMPT_SECONDS:
            _log("skill-outcome: skipped because Stop hook budget is exhausted")
            return
        timeout_seconds = (
            SKILL_OUTCOME_TIMEOUT_SECONDS
            if remaining is None
            else min(SKILL_OUTCOME_TIMEOUT_SECONDS, remaining)
        )
        lock_path = _claim_skill_outcome_report(payload, skill_id, version)
        if lock_path is None:
            continue
        command = _build_nmem_command(nmem, *build_outcome_args(skill_id, version))
        try:
            proc = subprocess.run(
                command,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
                **_windows_no_window_kwargs(),
            )
        except subprocess.TimeoutExpired:
            _release_skill_outcome_claim(lock_path)
            _log(f"skill-outcome: timed out reporting {skill_id}@{version}")
            continue
        except Exception as exc:
            _release_skill_outcome_claim(lock_path)
            _log(f"skill-outcome: failed reporting {skill_id}@{version}: {exc}")
            continue

        if proc.returncode == 0:
            _log(f"skill-outcome: reported {skill_id}@{version}")
        else:
            _release_skill_outcome_claim(lock_path)
            detail = (proc.stderr or proc.stdout or "").strip()
            _log(
                f"skill-outcome: nmem exited {proc.returncode} for "
                f"{skill_id}@{version}: {detail[:300]}"
            )


def _capture_has_result(stdout: str) -> bool:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return bool(stdout.strip())
    if not isinstance(payload, dict):
        return False
    results = payload.get("results")
    return isinstance(results, list) and len(results) > 0


def _run_save_with_retries(
    nmem: str,
    payload: dict[str, Any],
    *,
    include_session_id: bool,
    deadline: float | None = None,
) -> tuple[bool, subprocess.CompletedProcess[str]]:
    last_proc = subprocess.CompletedProcess([], 0, stdout="", stderr="")
    for delay in SAVE_RETRY_DELAYS_SECONDS:
        if not _sleep_with_deadline(delay, deadline):
            last_proc = subprocess.CompletedProcess(
                [],
                124,
                stdout="",
                stderr="capture deadline exhausted before next attempt",
            )
            break
        timeout_seconds = _attempt_timeout_seconds(deadline)
        if timeout_seconds is None:
            last_proc = subprocess.CompletedProcess(
                [],
                124,
                stdout="",
                stderr="capture deadline exhausted before next attempt",
            )
            break
        try:
            last_proc = _run_save(
                nmem,
                payload,
                include_session_id=include_session_id,
                json_output=True,
                timeout_seconds=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            last_proc = subprocess.CompletedProcess(
                [],
                124,
                stdout=exc.stdout or "",
                stderr=_timeout_message("capture attempt", timeout_seconds),
            )
            continue
        if last_proc.returncode == 0 and _capture_has_result(last_proc.stdout or ""):
            return True, last_proc
    return False, last_proc


def _looks_like_session_lookup_miss(proc: subprocess.CompletedProcess[str]) -> bool:
    text = f"{proc.stdout}\n{proc.stderr}"
    return any(marker in text for marker in SESSION_NOT_FOUND_MARKERS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", default="stop", help="Diagnostic event label.")
    parser.add_argument("--skill-outcome-payload", help=argparse.SUPPRESS)
    args, _ = parser.parse_known_args()

    if args.skill_outcome_payload:
        try:
            payload = json.loads(
                base64.urlsafe_b64decode(args.skill_outcome_payload.encode("ascii"))
            )
        except (ValueError, UnicodeError, json.JSONDecodeError):
            return 0
        nmem = _nmem_command()
        if nmem and isinstance(payload, dict):
            _report_skill_outcomes(
                nmem,
                payload,
                deadline=_deadline_after(CAPTURE_DEADLINE_SECONDS),
            )
        return 0

    payload = _read_hook_input()
    session_id = _payload_value(payload, "session_id", "sessionId")
    cwd = _payload_value(payload, "cwd")
    transcript_path = _payload_value(payload, "transcript_path", "transcriptPath")
    _log(
        f"start event={args.event} session={session_id or 'missing'} "
        f"cwd={cwd or 'missing'} transcript={transcript_path or 'missing'}"
    )

    nmem = _nmem_command()
    if not nmem:
        _log("skip: nmem not found")
        return 0

    delegated_originator = _delegated_conversation_originator(payload)
    if delegated_originator:
        # Raft owns the real channel/thread boundary. Its long-lived Codex
        # rollout is an execution trace containing inbox control notices and
        # empty final answers, not a user conversation. Keep skill telemetry,
        # but never persist that rollout as a Codex Thread.
        _dispatch_skill_outcomes(payload)
        _log(
            "skip: delegated conversation host owns thread capture "
            f"originator={delegated_originator}"
        )
        return 0

    if not session_id:
        _log("skip: durable capture requires session identity")
        return 0
    if not _has_capture_context(payload):
        _log("skip: no transcript or resolved project context")
        return 0
    try:
        enqueue_proc = _run_enqueue(nmem, payload, args.event)
    except (subprocess.TimeoutExpired, OSError) as exc:
        _log(f"enqueue: unavailable; capture skipped: {exc}")
        return 0
    enqueue_outcome = _enqueue_outcome(enqueue_proc)
    if enqueue_outcome:
        _dispatch_skill_outcomes(payload)
        if enqueue_outcome == "enqueued":
            _log("enqueue: durable capture accepted")
        else:
            _log("enqueue: automatic capture disabled by user policy")
        return 0
    detail = (enqueue_proc.stderr or enqueue_proc.stdout or "").strip()
    _log(
        f"enqueue: nmem exited {enqueue_proc.returncode}; "
        f"capture skipped: {detail[:300]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_entrypoint())
