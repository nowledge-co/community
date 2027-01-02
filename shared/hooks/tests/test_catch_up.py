"""Standalone packages must coordinate even when launched by different hosts."""
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
CODEX = ROOT / "nowledge-mem-codex-plugin/hooks/nmem_catch_up.py"
CLAUDE = ROOT / "nowledge-mem-claude-code-plugin/scripts/nmem_catch_up.py"


def test_cross_host_lock_cooldown_and_release(tmp_path):
    env = dict(os.environ, NMEM_CLI_CONFIG_DIR=str(tmp_path))
    script = tmp_path / "fake.py"
    script.write_text(
        "from pathlib import Path\nimport time\n"
        "with open('runs', 'a') as f: f.write('x')\n"
        "for _ in range(200):\n"
        "    if Path('release').exists(): break\n"
        "    time.sleep(.05)\n"
    )

    def start(helper):
        return subprocess.Popen(
            [sys.executable, str(helper), sys.executable, str(script)],
            cwd=tmp_path, env=env,
        )

    owner = start(CODEX)
    runs = tmp_path / "runs"
    marker = tmp_path / "capture-catch-up.lock"
    try:
        for _ in range(100):
            if runs.exists() or owner.poll() is not None:
                break
            time.sleep(.05)
        assert runs.read_text() == "x"
        os.utime(marker, (1, 1))  # Even a long pass keeps exclusive ownership.
        assert start(CLAUDE).wait(timeout=3) == 0
        assert runs.read_text() == "x"
    finally:
        (tmp_path / "release").touch()
        owner.wait(timeout=5)
    assert owner.returncode == 0
    assert start(CLAUDE).wait(timeout=3) == 0
    assert runs.read_text() == "x"
    os.utime(marker, (1, 1))
    assert start(CLAUDE).wait(timeout=3) == 0
    assert runs.read_text() == "xx"
