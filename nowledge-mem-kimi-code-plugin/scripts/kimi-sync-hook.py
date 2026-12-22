#!/usr/bin/env python3
"""Kimi Code lifecycle hook that syncs the current session to Nowledge Mem.

Kimi passes hook payload JSON on stdin. This script is deliberately fail-open:
errors are logged locally and never block the user's Kimi Code turn.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SOURCE_APP = "kimi-code"
ENQUEUE_TIMEOUT_SECONDS = 5


def _windows_no_window_kwargs() -> dict[str, int]:
    if sys.platform != "win32":
        return {}
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}


def _kimi_home() -> Path:
    raw = os.environ.get("KIMI_CODE_HOME")
    if raw and raw.strip():
        return Path(raw).expanduser()
    return Path.home() / ".kimi-code"


def _log(message: str) -> None:
    log_dir = _kimi_home() / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).isoformat()
        with (log_dir / "nowledge-mem-hook.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{timestamp} {message}\n")
    except Exception:
        return


def _read_payload() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _log(f"invalid hook payload JSON: {exc}")
        return {}
    return payload if isinstance(payload, dict) else {}


def _build_enqueue_command(session_id: str) -> list[str]:
    return [
        "nmem",
        "--json",
        "t",
        "capture",
        "--from",
        SOURCE_APP,
        "--session-id",
        session_id,
        "--sync",
        "--all-projects",
    ]


def _run_enqueue(session_id: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _build_enqueue_command(session_id),
        text=True,
        capture_output=True,
        timeout=ENQUEUE_TIMEOUT_SECONDS,
        check=False,
        **_windows_no_window_kwargs(),
    )


def _capture_acknowledged(stdout: str) -> bool:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("status") == "enqueued"


def main() -> int:
    payload = _read_payload()
    session_id = str(payload.get("session_id") or "").strip()
    event = str(payload.get("hook_event_name") or "unknown").strip() or "unknown"
    if not session_id:
        _log(f"skip {event}: missing session_id")
        return 0

    if event == "SessionEnd" and not (payload.get("agent_id") or payload.get("agent_type")):
        from agent_bridge_notices import close_bridge_session
        close_bridge_session(SOURCE_APP, payload.get("session_id"))

    try:
        enqueued = _run_enqueue(session_id)
    except FileNotFoundError:
        _log(f"skip {event} {session_id}: nmem not found on PATH")
        return 0
    except (subprocess.TimeoutExpired, OSError) as exc:
        _log(f"enqueue unavailable {event} {session_id}: {exc}")
    else:
        if enqueued.returncode == 0 and _capture_acknowledged(enqueued.stdout or ""):
            _log(f"queued {event} {session_id}")
            return 0
        detail = (enqueued.stderr or enqueued.stdout or "").strip().replace("\n", " ")[:600]
        _log(f"enqueue rejected {event} {session_id}: {detail!r}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
