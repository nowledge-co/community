"""Contract tests for the dedicated Grok capture hook launchers."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


PLUGIN = Path(__file__).resolve().parents[1]
GROK_MANIFEST = PLUGIN / ".grok-plugin/plugin.json"
HOOKS = {
    "PreCompact": ["--event", "pre-compact"],
    "Stop": ["--event", "stop", "--detach"],
    "SubagentStop": ["--event", "subagent-stop", "--detach"],
    "SessionEnd": ["--event", "session-end", "--detach"],
}


def grok_hooks():
    manifest = json.loads(GROK_MANIFEST.read_text(encoding="utf-8"))
    return PLUGIN / manifest["hooks"]


def test_grok_manifest_keeps_one_capture_handler_per_supported_event():
    path = grok_hooks()
    assert path != PLUGIN / "hooks/hooks.json"
    hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
    assert hooks.keys() == HOOKS.keys()
    for event, arguments in HOOKS.items():
        (rule,) = hooks[event]
        (handler,) = rule["hooks"]
        assert handler["type"] == "command"
        assert handler["command"] == "nmem-grok-hook"
        assert handler["args"] == arguments
        assert handler["timeout"] == (35 if event == "PreCompact" else 5)
        assert "statusMessage" not in handler


@pytest.mark.parametrize("event", HOOKS)
def test_grok_launchers_pass_original_stdin_args_and_exit(tmp_path, event):
    hooks_dir = tmp_path / "plugin with spaces" / "hooks"
    driver_dir = hooks_dir.parent / "scripts"
    hooks_dir.mkdir(parents=True)
    driver_dir.mkdir()
    suffix = ".cmd" if os.name == "nt" else ""
    launcher = hooks_dir / f"nmem-grok-hook{suffix}"
    shutil.copy2(grok_hooks().parent / launcher.name, launcher)
    (driver_dir / "nmem-hook-save.py").write_text(
        "import json, os, sys\n"
        "print(json.dumps([sys.argv[1:], sys.stdin.read(), os.environ['NMEM_CLI_PATH']]))\n"
        "sys.exit(23)\n",
        encoding="utf-8",
    )
    payload = '{"sessionId":"synthetic","cwd":"project with spaces"}\n'
    result = subprocess.run(
        [str(launcher), *HOOKS[event]],
        cwd=tmp_path,
        env={**os.environ, "NMEM_CLI_PATH": "existing native CLI override"},
        input=payload,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 23, result.stderr
    assert json.loads(result.stdout) == [HOOKS[event], payload, "existing native CLI override"]
