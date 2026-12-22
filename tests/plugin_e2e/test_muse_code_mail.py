import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path


def test_only_addressed_main_session_sees_reply_once(tmp_path):
    hook = Path(__file__).resolve().parents[2] / "nowledge-mem-muse-code-connector/hooks/mail.py"
    receiver, sibling = str(uuid.uuid4()), str(uuid.uuid4())
    host, token = "muse-code", "c" * 64
    key = hashlib.sha256(json.dumps([host, receiver], separators=(",", ":")).encode()).hexdigest()
    expires = int(time.time() * 1000) + 44_000
    args = ["--return-host=muse-code", "bridge", "notices", "open-reply", token]
    cache = tmp_path / "bridge-notices-v1"
    cache.mkdir(mode=0o700)
    (cache / "enabled").touch()
    path = cache / f"replies-{key}.json"
    path.write_text(json.dumps(dict(schema_version=1, host=host, session_id=receiver,
        saved_ms=expires-45_000, expires_ms=expires, config_fence=hashlib.sha256(b"").hexdigest(),
        replies=[dict(token=token, open_args=args, expires_ms=expires)])))
    path.chmod(0o600)

    def prompt(sid, **extra):
        event = dict(hook_event_name="UserPromptSubmit", session_id=sid, **extra)
        proc = subprocess.run([sys.executable, str(hook)], input=json.dumps(event), text=True,
            env={**os.environ, "NMEM_CLI_CONFIG_DIR": str(tmp_path), "NMEM_NO_MAILBOX_NOTICE": "0"},
            check=True, capture_output=True, timeout=5)
        return json.loads(proc.stdout)

    assert prompt(sibling) == {}
    assert prompt(receiver, agent_id="child") == {}
    assert json.dumps(args) in prompt(receiver)["hookSpecificOutput"]["additionalContext"]
    assert prompt(receiver) == {}
