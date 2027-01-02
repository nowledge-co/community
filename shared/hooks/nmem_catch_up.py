"""Detached SessionStart recovery guard shared by Codex, Claude Code and Grok."""
import os
from pathlib import Path
import subprocess
import sys
import time

COOLDOWN_SECONDS = 600
SWEEP_TIMEOUT_SECONDS = 30 * 60


def run(command):
    # A session start has no reliable queue key. Coalesce these opportunistic
    # sweeps per CLI profile. Explicit retries bypass the hook cooldown.
    root = Path(os.environ.get("NMEM_CLI_CONFIG_DIR") or Path.home() / ".nowledge-mem")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "capture-catch-up.lock"
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as guard:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = os.fstat(guard.fileno())
        if state.st_size and 0 <= time.time() - state.st_mtime < COOLDOWN_SECONDS:
            return
        # Keep the descriptor open until the worker exits, even on older CLIs.
        # Never persist worker output, credentials, or transcript paths.
        try:
            subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=False, timeout=SWEEP_TIMEOUT_SECONDS,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            # run() has killed and reaped its child. Cool down even on timeout
            # so a stuck destination cannot cause a restart storm.
            pass
        guard.write(b"1")


if __name__ == "__main__":
    try:
        args = sys.argv[1:]
        if os.name == "nt" and len(args) == 2 and args[0] == "--windows-command":
            run(args[1])
        else:
            run(args)
    except (OSError, RuntimeError, ValueError):
        # Busy or inaccessible: skip this optional sweep without delaying startup.
        pass
