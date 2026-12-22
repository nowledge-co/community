"""Optional, once per exact main Muse window. Never inspect or open mail."""
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from agent_bridge_startup import automatic_bridge_enabled, bridge_startup_hint, _default_run_nmem, _find_nmem
from nmem_bridge_notice import read_event


def prepare(event):
    if (event.get("hook_event_name") != "UserPromptSubmit" or event.get("agent_id")
            or event.get("agent_type") or not automatic_bridge_enabled()):
        return {}
    sid = event.get("session_id")
    if not isinstance(sid, str) or str(uuid.UUID(sid)) != sid:
        return {}
    env = dict(os.environ)
    executable = _find_nmem(env)
    if not executable:
        return {}
    folder = Path(env.get("NMEM_CLI_CONFIG_DIR") or Path.home() / ".nowledge-mem") / "bridge-startup" / "muse-code"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = folder / hashlib.sha256(sid.encode()).hexdigest()
    with marker.open("x"):
        pass
    # Reclaim only our own old markers, never unrelated config files.
    cutoff = time.time() - 30 * 86400
    for old in folder.iterdir():
        if len(old.name) == 64 and all(c in "0123456789abcdef" for c in old.name):
            try:
                if old.lstat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    # Help parses the real host before any attempt to register. Older nmem
    # versions reject Muse and must not produce a misleading startup hint.
    code, _, _ = _default_run_nmem(executable, ["bridge", "session", "--host=muse-code",
        "--session-id=" + sid, "prepare", "--help"], timeout_seconds=1, env=env)
    if code != 0:
        return {}
    env["NMEM_CLI_PATH"] = executable
    hint = bridge_startup_hint(env, "muse-code", sid)
    if not hint:
        return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": hint}}


if __name__ == "__main__":
    try:
        print(json.dumps(prepare(read_event())))
    except (OSError, ValueError, RuntimeError):
        print("{}")
