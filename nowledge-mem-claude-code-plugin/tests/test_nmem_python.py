import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).parent.parent
HELPER = PLUGIN_ROOT / "scripts" / "nmem-python.sh"
HOOKS_PATH = PLUGIN_ROOT / "hooks" / "hooks.json"

# Same output and exit status as the WindowsApps App Execution Alias stub
# (9009 truncated to 49 by the shell).
STUB = (
    "#!/bin/sh\n"
    "echo 'Python was not found; run without arguments to install from the "
    "Microsoft Store' >&2\n"
    "exit 49\n"
)
WORKING = (
    "#!/bin/sh\n"
    "for arg in \"$@\"; do [ \"$arg\" = -c ] && exit 0; done\n"
    "echo \"ran:{name} $*\"\n"
)


def _shell() -> str:
    shell = shutil.which("sh")
    assert shell is not None, "sh is required to exercise the packaged hook"
    return shell


def _fake_bin(tmp_path: Path, working: str | None) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("python3", "python", "py"):
        body = WORKING.format(name=name) if name == working else STUB
        path = bin_dir / name
        path.write_text(body, encoding="utf-8", newline="\n")
        path.chmod(0o755)
    return bin_dir


def _run(tmp_path: Path, bin_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = tmp_path / "target.py"
    script.write_text("", encoding="utf-8")
    env = os.environ.copy()
    # Only the fake interpreters are reachable.
    env["PATH"] = str(bin_dir)
    return subprocess.run(
        [_shell(), str(HELPER), *args[:-1], str(script), args[-1]],
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )


@pytest.mark.parametrize("working", ["python3", "python", "py"])
def test_helper_skips_interpreters_that_do_not_start(tmp_path, working):
    bin_dir = _fake_bin(tmp_path, working)

    result = _run(tmp_path, bin_dir, "--event")

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"ran:{working} "), result.stdout + result.stderr
    if working == "py":
        assert " -3 " in result.stdout
    assert result.stdout.rstrip().endswith("--event")


def test_helper_reports_missing_python_when_asked(tmp_path):
    bin_dir = _fake_bin(tmp_path, None)

    quiet = _run(tmp_path, bin_dir, "--event")
    noisy = _run(tmp_path, bin_dir, "--notify-missing", "--event")

    assert quiet.returncode == 0 and quiet.stdout == quiet.stderr == ""
    assert noisy.returncode == 1
    assert "not saved" in noisy.stderr


def test_helper_prefers_python_over_python3(tmp_path):
    bin_dir = _fake_bin(tmp_path, "python")
    (bin_dir / "python3").write_text(
        WORKING.format(name="python3"), encoding="utf-8", newline="\n"
    )

    result = _run(tmp_path, bin_dir, "--event")

    assert result.stdout.startswith("ran:python "), result.stdout + result.stderr


def test_packaged_hooks_never_pick_python_by_name_lookup():
    text = HOOKS_PATH.read_text(encoding="utf-8")
    hooks = json.loads(text)["hooks"]
    assert "command -v python" not in text
    stop = [
        hook["command"]
        for group in hooks["Stop"]
        for hook in group["hooks"]
        if "nmem-hook-save.py" in hook["command"]
    ]
    assert stop and all("--notify-missing" in command for command in stop)
    assert not any("|| true" in command for command in stop)
    assert "command -v python" not in (
        PLUGIN_ROOT / "scripts" / "nmem-hook-read.sh"
    ).read_text(encoding="utf-8")
