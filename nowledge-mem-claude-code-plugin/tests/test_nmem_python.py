import json
import os
import shutil
import subprocess
import sys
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


def _interpreter(name: str, version: str = "3, 12") -> str:
    # Run the actual probe against a simulated version, without installing old Pythons.
    return f"""#!/bin/sh
args="$*"
[ "$1" != -3 ] || shift
if [ "$1" = -c ]; then
  exec "$TEST_PYTHON" -I -c "import sys; sys.version_info = ({version}); $2"
fi
IFS= read -r payload
echo "ran:{name} $payload $args"
"""


def _shell() -> str:
    shell = shutil.which("sh")
    assert shell is not None, "sh is required to exercise the packaged hook"
    return shell


def _fake_bin(tmp_path: Path, working: str | None) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("python3", "python", "py"):
        body = _interpreter(name) if name == working else STUB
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
    env["TEST_PYTHON"] = Path(sys.executable).as_posix()
    return subprocess.run(
        [_shell(), str(HELPER), *args[:-1], str(script), args[-1]],
        env=env,
        # Avoid text-mode CRLF translation in Windows Git Bash.
        input="fixture-stdin",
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
        _interpreter("python3"), encoding="utf-8", newline="\n"
    )

    result = _run(tmp_path, bin_dir, "--event")

    assert result.stdout.startswith("ran:python "), result.stdout + result.stderr


@pytest.mark.parametrize(
    ("versions", "selected"),
    [
        ({"python": "3, 7", "python3": "3, 12"}, "python3"),
        ({"python": "3, 8", "py": "3, 9"}, "py"),
        ({"python": "3, 8", "python3": "3, 8"}, "python"),
        ({"py": "3, 8", "python3": "3, 7"}, "py"),
        ({"python": "2, 7", "python3": "3, 7"}, None),
    ],
)
def test_version_selection_preserves_hook_input(tmp_path, versions, selected):
    bin_dir = _fake_bin(tmp_path, None)
    for name, version in versions.items():
        (bin_dir / name).write_text(
            _interpreter(name, version), encoding="utf-8", newline="\n"
        )

    result = _run(tmp_path, bin_dir, "--notify-missing", "--detach")

    if selected is None:
        assert result.returncode == 1
        assert "not saved" in result.stderr
        assert not result.stdout
        return
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"ran:{selected} fixture-stdin ")
    assert result.stdout.count("ran:") == 1
    assert (" -3 " in result.stdout) == (selected == "py")
    assert result.stdout.rstrip().endswith("--detach")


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
