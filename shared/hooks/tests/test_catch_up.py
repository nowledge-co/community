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


def test_hung_sweep_times_out_then_other_host_can_retry(tmp_path):
    env = dict(os.environ, NMEM_CLI_CONFIG_DIR=str(tmp_path))
    # Shorten only the test deadline, without a runtime environment override.
    launch = (
        "import runpy, sys\n"
        "run = runpy.run_path(sys.argv[1])['run']\n"
        "run.__globals__['SWEEP_TIMEOUT_SECONDS'] = 1\n"
        "run([sys.executable, '-c', sys.argv[2]])\n"
    )
    stuck = "import time; open('started', 'w').close(); time.sleep(6); open('late', 'w').close()"
    subprocess.run([sys.executable, "-c", launch, str(CODEX), stuck],
                   cwd=tmp_path, env=env, check=True, timeout=9)
    assert (tmp_path / "started").exists()
    assert not (tmp_path / "late").exists()
    marker = tmp_path / "capture-catch-up.lock"
    assert marker.read_bytes() == b"1"
    retry = [sys.executable, str(CLAUDE), sys.executable, "-c", "open('retried', 'w').close()"]
    subprocess.run(retry, cwd=tmp_path, env=env, check=True, timeout=3)
    assert not (tmp_path / "retried").exists()
    os.utime(marker, (1, 1))
    subprocess.run(retry, cwd=tmp_path, env=env, check=True, timeout=3)
    assert (tmp_path / "retried").exists()
