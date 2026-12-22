"""Exercise the shipped hook entry points with isolated, synthetic CLI receipts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
MUSE = ROOT / "nowledge-mem-muse-code-connector/hooks/prepare.py"
MINIMAX = ROOT / "shared/hooks/adapters/minimax-code"


@pytest.fixture
def window(tmp_path):
    if os.name == "nt":
        pytest.skip("POSIX executable fixture")
    cli = tmp_path / "nmem"
    cli.write_text("""#!/usr/bin/env python3
import json, os, sys
with open(os.environ['RECEIPT'], 'a') as f:
    print(json.dumps(sys.argv[1:]), file=f)
if '--help' in sys.argv:
    print('usage')
    sys.exit(int(os.environ.get('OLD', '0')))
print(json.dumps({'notices':[{'hint':'Synthetic','args':['show']}]}))
""")
    cli.chmod(0o700)
    receipt = tmp_path / "receipt"
    receipt.touch()
    sid = str(uuid.uuid4())

    def run(script, event="UserPromptSubmit", extra=None, **flags):
        payload = {"session_id": sid, "hook_event_name": event, **(extra or {})}
        out = subprocess.check_output(
            [sys.executable if script == MUSE else "node", str(script)],
            input=json.dumps(payload), text=True, timeout=15,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path),
                 "NMEM_CLI_PATH": str(cli), "NMEM_CLI_CONFIG_DIR": str(tmp_path),
                 "RECEIPT": str(receipt), **flags},
        )
        return json.loads(out or "{}")

    return sid, run, lambda: [json.loads(x) for x in receipt.read_text().splitlines()]


@pytest.mark.parametrize("old", ["0", "1"])
def test_muse_once_per_real_window(window, old, tmp_path):
    sid, run, calls = window
    assert not run(MUSE)
    consent = tmp_path / ".nowledge-mem" / "bridge-hooks"
    consent.mkdir(parents=True)
    (consent / "muse-code-prepare").touch()
    assert not run(MUSE, extra={"agent_id": "child"})
    assert not run(MUSE, extra={"session_id": "missing"})
    assert not run(MUSE, NMEM_BRIDGE_SESSION_MAILBOX="off")
    assert calls() == []
    run(MUSE, OLD=old)
    run(MUSE, OLD="0")
    args = ["--json", "bridge", "session", "--host=muse-code", "--session-id=" + sid, "prepare"]
    expected = [args + ["--help"]]
    if old == "1":
        expected.append(args + ["--help"])
    expected.append(args + ["--cloud-only"])
    assert not run(MUSE)
    assert calls() == expected


def test_minimax_scoped_notice_and_end(window, tmp_path):
    sid, run, calls = window
    hook = MINIMAX / "window.mjs"
    startup = run(MINIMAX / "session-start.mjs", "SessionStart")
    assert sid in startup["hookSpecificOutput"]["additionalContext"]
    assert "--agent-context=<approved-context> bridge session --host=minimax" in startup["hookSpecificOutput"]["additionalContext"]
    assert "minimax-notices" in startup["hookSpecificOutput"]["additionalContext"]
    assert not run(hook)
    cache = tmp_path / "bridge-notices-v1"
    cache.mkdir()
    (cache / "enabled").touch()
    assert not run(hook)
    assert not run(hook, "SessionEnd")
    consent = tmp_path / ".nowledge-mem" / "bridge-hooks"
    consent.mkdir(parents=True)
    (consent / "minimax-notices").touch()
    assert not run(hook, extra={"agent_type": "child"})
    assert not run(hook, "SessionEnd", {"session_id": ""})
    assert calls() == []
    assert "Synthetic" in run(hook)["hookSpecificOutput"]["additionalContext"]
    assert not run(hook, "SessionEnd")
    target = ["--host=minimax", "--session-id=" + sid]
    assert calls() == [
        ["--json", "bridge", "notices", "check", *target],
        ["--json", "bridge", "notices", "unsubscribe", *target, "--ended"],
    ]
