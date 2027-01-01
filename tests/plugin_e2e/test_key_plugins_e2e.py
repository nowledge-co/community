from __future__ import annotations

import json
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest


COMMUNITY_ROOT = Path(__file__).resolve().parents[2]
CLAUDE_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-claude-code-plugin"
CODEX_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-codex-plugin"
OPENCLAW_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-openclaw-plugin"
HERMES_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-hermes"
OPENCODE_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-opencode-plugin"
COPILOT_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-copilot-cli-plugin"
DROID_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-droid-plugin"
GEMINI_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-gemini-cli"
PROMA_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-proma-plugin"
CURSOR_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-cursor-plugin"
PI_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-pi-package"
STEP_CODE_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-step-code"
OMP_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-omp-plugin"
KIMI_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-kimi-code-plugin"
KIMI_WORK_CONNECTOR = COMMUNITY_ROOT / "nowledge-mem-kimi-work-connector"
AGENT_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-agent-plugin"
BUB_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-bub-plugin"
CODEBUDDY_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-codebuddy-plugin"
WORKBUDDY_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-workbuddy-plugin"
BENCH_PACKAGE = COMMUNITY_ROOT / "nowledge-mem-bench"
ALMA_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-alma-plugin"
AMP_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-amp-plugin"
DEEPSEEK_HARNESS_PLUGIN = COMMUNITY_ROOT / "nowledge-mem-deepseek-harness-plugin"
KEY_HOSTS = {"claude", "codex", "openclaw", "hermes", "opencode", "pi", "dim"}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_python_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"could not load module spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        raise AssertionError(
            "command failed\n"
            f"cmd: {' '.join(command)}\n"
            f"exit: {result.returncode}\n"
            f"stdout:\n{result.stdout[-4000:]}\n"
            f"stderr:\n{result.stderr[-4000:]}"
        )
    return result


def _nmem_json(args: list[str], *, env: dict[str, str], timeout: int = 30) -> Any:
    result = _run(["nmem", "--json", *args], env=env, timeout=timeout)
    stdout = result.stdout.strip()
    return json.loads(stdout) if stdout else {}


def _delete_marker_data(*, marker: str, space: str, env: dict[str, str]) -> None:
    # Host hooks can flush a thread a moment after a failed assertion. Cleanup
    # therefore does a short best-effort sweep before deleting the temporary
    # space, instead of assuming data is already visible on the first search.
    for attempt in range(5):
        deleted_any = False
        try:
            search = _nmem_json(["t", "search", marker, "--space", space, "-n", "50"], env=env)
            for thread in search.get("threads", []):
                thread_id = thread.get("id")
                if not thread_id:
                    continue
                try:
                    _run(["nmem", "t", "delete", thread_id, "--space", space, "-f"], env=env, timeout=30)
                    deleted_any = True
                except Exception:
                    pass
        except Exception:
            pass
        try:
            memories = _nmem_json(["m", "search", marker, "--space", space, "-n", "50"], env=env)
            memory_ids = [memory.get("id") for memory in memories.get("memories", []) if memory.get("id")]
            if memory_ids:
                try:
                    _run(["nmem", "m", "delete", *memory_ids, "--space", space, "-f"], env=env, timeout=30)
                    deleted_any = True
                except Exception:
                    pass
        except Exception:
            pass
        if not deleted_any and attempt >= 1:
            return
        time.sleep(2)


def _bool_env(name: str, *, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _requested_hosts() -> set[str]:
    raw = os.environ.get("NMEM_PLUGIN_E2E_HOSTS", "claude,codex,openclaw,hermes")
    requested = {item.strip().lower() for item in raw.split(",") if item.strip()}
    unknown = requested - KEY_HOSTS
    if unknown:
        raise AssertionError(f"unknown NMEM_PLUGIN_E2E_HOSTS values: {sorted(unknown)}")
    return requested


def _require_live_host(host: str) -> None:
    if not _bool_env("NMEM_PLUGIN_E2E"):
        pytest.skip("set NMEM_PLUGIN_E2E=1 to run live host integration tests")
    if host not in _requested_hosts():
        pytest.skip(f"{host} not requested by NMEM_PLUGIN_E2E_HOSTS")
    executable = "claude" if host == "claude" else host
    if shutil.which(executable) is None:
        raise AssertionError(f"requested host executable not found on PATH: {executable}")
    if shutil.which("nmem") is None:
        raise AssertionError("requested live plugin E2E requires nmem on PATH")


def _codex_requires_legacy_plugin_hooks(env: dict[str, str]) -> bool:
    result = subprocess.run(
        ["codex", "features", "list"],
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        return True
    for line in result.stdout.splitlines():
        fields = line.split()
        if fields and fields[0] == "plugin_hooks":
            return len(fields) < 2 or fields[1].lower() != "removed"
    return True


def _skip_live_host(host: str) -> bool:
    return (not _bool_env("NMEM_PLUGIN_E2E")) or host not in _requested_hosts()


@dataclass(frozen=True)
class E2EContext:
    run_id: str
    marker: str
    space: str
    owns_space: bool
    env: dict[str, str]


@pytest.fixture(scope="session")
def e2e_context() -> E2EContext:
    if not _bool_env("NMEM_PLUGIN_E2E"):
        pytest.skip("set NMEM_PLUGIN_E2E=1 to run live host integration tests")

    run_id = uuid.uuid4().hex[:10]
    prefix = os.environ.get("NMEM_E2E_SPACE_PREFIX", "nmem-plugin-e2e")
    explicit_space = os.environ.get("NMEM_E2E_SPACE")
    owns_space = not explicit_space
    space = explicit_space or f"{prefix}-{run_id}"
    marker = f"nmem-plugin-e2e-{run_id}"

    env = os.environ.copy()
    if os.environ.get("NMEM_E2E_API_URL"):
        env["NMEM_API_URL"] = os.environ["NMEM_E2E_API_URL"]
    if os.environ.get("NMEM_E2E_API_KEY"):
        env["NMEM_API_KEY"] = os.environ["NMEM_E2E_API_KEY"]
    env["NMEM_SPACE"] = space
    env["NMEM_SPACE_ID"] = space

    if owns_space:
        _run(
            [
                "nmem",
                "spaces",
                "create",
                space,
                "--description",
                f"Temporary plugin E2E space {marker}",
                "--icon",
                "flask",
            ],
            env=env,
            timeout=30,
        )

    ctx = E2EContext(run_id=run_id, marker=marker, space=space, owns_space=owns_space, env=env)
    yield ctx

    if _bool_env("NMEM_E2E_KEEP_DATA"):
        return
    try:
        _delete_marker_data(marker=marker, space=space, env=env)
    finally:
        if owns_space:
            _run(
                ["nmem", "spaces", "delete", space, "-f", "--purge-working-memory"],
                env=env,
                timeout=30,
            )


def _poll_thread(
    *,
    marker: str,
    source: str,
    space: str,
    env: dict[str, str],
    timeout_seconds: int | None = None,
) -> dict[str, Any]:
    deadline = time.time() + (timeout_seconds or int(os.environ.get("NMEM_E2E_POLL_SECONDS", "90")))
    last: Any = None
    while time.time() < deadline:
        last = _nmem_json(
            ["t", "search", marker, "--source", source, "--space", space, "-n", "10"],
            env=env,
            timeout=30,
        )
        threads = last.get("threads", [])
        if threads:
            thread_id = threads[0].get("id")
            if thread_id:
                thread = _nmem_json(
                    ["t", "show", thread_id, "--space", space, "-n", "50", "--content-limit", "2000"],
                    env=env,
                    timeout=30,
                )
                assert marker in json.dumps(thread, ensure_ascii=False)
                return thread
        time.sleep(3)
    raise AssertionError(f"no synced {source} thread found for marker {marker}; last={last}")


def _latest_codex_transcript(codex_home: Path) -> Path:
    sessions_dir = codex_home / "sessions"
    candidates = sorted(sessions_dir.glob("**/*.jsonl"), key=lambda path: path.stat().st_mtime)
    if not candidates:
        raise AssertionError(f"no Codex transcript files found under {sessions_dir}")
    return candidates[-1]


def _codex_transcript_meta(transcript: Path) -> dict[str, Any]:
    with transcript.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("type") == "session_meta":
                payload = event.get("payload")
                if isinstance(payload, dict):
                    return payload
    raise AssertionError(f"no session_meta event found in {transcript}")


def _executable(path: Path) -> bool:
    if os.name != "nt":
        return bool(path.stat().st_mode & 0o111)
    # NTFS does not expose the executable bit. Check what Git ships.
    return subprocess.check_output(
        ["git", "ls-files", "--stage", "--", path.relative_to(COMMUNITY_ROOT).as_posix()],
        cwd=COMMUNITY_ROOT,
    ).startswith(b"100755 ")


def test_key_plugin_static_contracts_are_declared():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    registry_by_id = {item["id"]: item for item in registry["integrations"] if item.get("id")}
    historical_commands = {
        item["id"]: item["threadSave"].get("historicalCommand")
        for item in registry["integrations"]
        if item.get("id")
    }
    assert historical_commands["claude-code"] == "nmem t sync --from claude-code --all-projects"
    assert historical_commands["codex-cli"] == "nmem t sync --from codex --all-projects"
    assert historical_commands["gemini-cli"] == "nmem t sync --from gemini-cli --all-projects"
    assert historical_commands["opencode"] == "nmem t sync --from opencode --all-projects"
    assert historical_commands["pi"] == "nmem t sync --from pi"
    assert historical_commands["hermes"] == "nmem t sync --from hermes"

    marketplace_files = [
        COMMUNITY_ROOT / ".agents" / "plugins" / "marketplace.json",
        COMMUNITY_ROOT / ".claude-plugin" / "marketplace.json",
        COMMUNITY_ROOT / ".cursor-plugin" / "marketplace.json",
        COMMUNITY_ROOT / ".factory-plugin" / "marketplace.json",
        COMMUNITY_ROOT / ".github" / "plugin" / "marketplace.json",
    ]
    for marketplace_file in marketplace_files:
        marketplace_text = marketplace_file.read_text(encoding="utf-8")
        assert "git@github.com" not in marketplace_text
        assert "ssh://git@github.com" not in marketplace_text
        assert "github.com:" not in marketplace_text

    claude_marketplace = _read_json(COMMUNITY_ROOT / ".claude-plugin" / "marketplace.json")
    claude_marketplace_plugin = next(
        plugin for plugin in claude_marketplace["plugins"] if plugin.get("name") == "nowledge-mem"
    )
    copilot_marketplace = _read_json(COMMUNITY_ROOT / ".github" / "plugin" / "marketplace.json")
    copilot_marketplace_plugin = next(
        plugin for plugin in copilot_marketplace["plugins"] if plugin.get("name") == "nowledge-mem"
    )
    claude_manifest = _read_json(CLAUDE_PLUGIN / ".claude-plugin" / "plugin.json")
    claude_hooks = _read_json(CLAUDE_PLUGIN / "hooks" / "hooks.json")["hooks"]
    claude_save_hook = (CLAUDE_PLUGIN / "scripts" / "nmem-hook-save.py").read_text(encoding="utf-8")
    claude_context_hook = (CLAUDE_PLUGIN / "scripts" / "nmem-hook-context.py").read_text(encoding="utf-8")
    claude_read_skill = (CLAUDE_PLUGIN / "skills" / "read-working-memory" / "SKILL.md").read_text(encoding="utf-8")
    claude_search_skill = (CLAUDE_PLUGIN / "skills" / "search-memory" / "SKILL.md").read_text(encoding="utf-8")
    assert claude_manifest["name"] == "nowledge-mem"
    assert claude_marketplace_plugin["version"] == claude_manifest["version"]
    assert registry_by_id["claude-code"]["version"] == claude_manifest["version"]
    assert registry_by_id["grok"]["version"] == claude_manifest["version"]
    assert registry_by_id["claude-code"]["capabilities"]["autoCapture"] is True
    assert {"SessionStart", "SubagentStart", "UserPromptSubmit", "PreCompact", "Stop"} <= set(claude_hooks)
    assert "nmem-hook-read.sh" in json.dumps(claude_hooks)
    assert "nmem-hook-subagent.py" in json.dumps(claude_hooks["SubagentStart"])
    assert "nmem-hook-save.py" in json.dumps(claude_hooks)
    assert "--event stop --detach" in json.dumps(claude_hooks)
    assert "find_skills" in claude_context_hook
    assert "CREATE_NO_WINDOW" in claude_save_hook
    assert "extract_skill_outcomes_from_file" in claude_save_hook
    assert "wm read" not in json.dumps(claude_hooks)
    assert (CLAUDE_PLUGIN / "scripts" / "nmem-hook-read.sh").exists()
    assert (CLAUDE_PLUGIN / "scripts" / "nmem-hook-subagent.py").exists()
    assert (CLAUDE_PLUGIN / "scripts" / "skill_outcome.py").exists()
    assert (CLAUDE_PLUGIN / "skills" / "save-thread" / "SKILL.md").exists()
    assert "Never infer a space from the current folder" in claude_read_skill
    assert "Never infer a Space from cwd" in claude_search_skill

    agent_plugin_manifest = _read_json(AGENT_PLUGIN / "plugin.json")
    agent_plugin_mcp = _read_json(AGENT_PLUGIN / "mcp.json")
    agent_plugin_readme = (AGENT_PLUGIN / "README.md").read_text(encoding="utf-8")
    allowed_agent_plugin_manifest_keys = {
        "$schema",
        "name",
        "version",
        "description",
        "author",
        "homepage",
        "repository",
        "license",
        "keywords",
    }
    assert set(agent_plugin_manifest) <= allowed_agent_plugin_manifest_keys
    assert agent_plugin_manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert agent_plugin_manifest["name"] == "nowledge-mem"
    assert agent_plugin_manifest["version"] == "0.1.6"
    assert registry_by_id["agent-plugins"]["version"] == agent_plugin_manifest["version"]
    assert registry_by_id["agent-plugins"]["directory"] == AGENT_PLUGIN.name
    assert registry_by_id["agent-plugins"]["autonomy"]["threads"] == "handoff-only"
    assert registry_by_id["agent-plugins"]["capabilities"]["autoCapture"] is False
    devin_manifest = _read_json(
        COMMUNITY_ROOT / "nowledge-mem-devin-plugin" / ".devin-plugin" / "plugin.json"
    )
    assert devin_manifest["version"] == registry_by_id["devin"]["version"]
    assert registry_by_id["devin"]["version"] == devin_manifest["version"]
    assert registry_by_id["npx-skills"]["version"] == "0.6.7"
    assert set(agent_plugin_mcp) == {"$schema", "mcpServers"}
    assert agent_plugin_mcp["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
    assert agent_plugin_mcp["mcpServers"]["nowledge-mem"] == {"type": "stdio", "command": "nmem", "args": ["mcp"]}
    assert "Authorization" not in json.dumps(agent_plugin_mcp)
    assert "Bearer" not in json.dumps(agent_plugin_mcp)
    assert "API_KEY" not in json.dumps(agent_plugin_mcp)
    assert (AGENT_PLUGIN / "skills" / "read-working-memory" / "SKILL.md").exists()
    assert (AGENT_PLUGIN / "skills" / "save-handoff" / "SKILL.md").exists()
    assert "generic npx skills" not in (
        AGENT_PLUGIN / "skills" / "save-thread" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "dedicated Nowledge Mem connector" in agent_plugin_readme
    assert "does not claim automatic full-thread capture" in agent_plugin_readme

    codex_manifest = _read_json(CODEX_PLUGIN / ".codex-plugin" / "plugin.json")
    codex_mcp = _read_json(CODEX_PLUGIN / ".mcp.json")
    codex_hooks = _read_json(CODEX_PLUGIN / "hooks" / "hooks.json")["hooks"]
    codex_save_hook = (CODEX_PLUGIN / "hooks" / "nmem-stop-save.py").read_text(encoding="utf-8")
    codex_runtime = (CODEX_PLUGIN / "hooks" / "nmem_runtime.py").read_text(encoding="utf-8")
    assert codex_manifest["name"] == "nowledge-mem"
    assert registry_by_id["codex-cli"]["version"] == "0.1.79"  # last compatible legacy offer
    assert registry_by_id["codex-cli"]["followWorkspaceRelease"]["version"] == codex_manifest["version"]
    assert codex_manifest["skills"] == "./skills/"
    assert codex_manifest["mcpServers"] == "./.mcp.json"
    assert codex_manifest["hooks"] == "./hooks/hooks.json"
    assert codex_mcp["mcpServers"]["nowledge-mem"] == {
        "command": "nmem",
        "args": ["mcp"],
        "env_vars": [
            "NMEM_AGENT_ID",
            "NMEM_HOST_AGENT_ID",
            "NMEM_SPACE_ID",
            "NMEM_CLI_CONFIG_DIR",
        ],
    }
    assert {"SessionStart", "SubagentStart", "UserPromptSubmit", "Stop"} <= set(codex_hooks)
    assert "nmem-context.py" in json.dumps(codex_hooks["SessionStart"])
    assert "nmem-context.py" in json.dumps(codex_hooks["SubagentStart"])
    assert "nmem-context.py" in json.dumps(codex_hooks["UserPromptSubmit"])
    assert (CODEX_PLUGIN / "hooks" / "nmem-context.py").exists()
    assert (CODEX_PLUGIN / "hooks" / "nmem_runtime.py").exists()
    assert "nmem-stop-launch.py" in json.dumps(codex_hooks)
    codex_launcher = (CODEX_PLUGIN / "hooks" / "nmem-stop-launch.py").read_text(encoding="utf-8")
    assert "nowledge-mem-stop-save.py" in codex_launcher
    assert "nmem-stop-save.py" in codex_launcher
    assert codex_launcher.index("hook = _packaged_hook()") < codex_launcher.index(
        "hook = _stable_host_hook()"
    )
    assert "extract_skill_outcomes_from_file" in codex_save_hook
    assert "DELEGATED_CONVERSATION_ORIGINATORS" in codex_save_hook
    assert (CODEX_PLUGIN / "hooks" / "skill_outcome.py").exists()
    codex_stop_commands = [
        hook.get("command", "")
        for entry in codex_hooks.get("Stop", [])
        if isinstance(entry, dict)
        for hook in entry.get("hooks", [])
        if isinstance(hook, dict)
    ]
    assert any("os.environ.get('PLUGIN_ROOT')" in command for command in codex_stop_commands)
    assert any("os.environ.get('CODEX_HOME')" in command for command in codex_stop_commands)
    assert any("nowledge-mem-stop-save.py" in command for command in codex_stop_commands)
    assert any("nmem-stop-launch.py" in command for command in codex_stop_commands)
    assert any('python3 -I -c "import os, runpy, sys' in command for command in codex_stop_commands)
    assert any('python -I -c "import os, runpy, sys' in command for command in codex_stop_commands)
    assert all("${PLUGIN_ROOT}" not in command for command in codex_stop_commands)
    assert all("%PLUGIN_ROOT%" not in command for command in codex_stop_commands)
    assert all("if [" not in command for command in codex_stop_commands)
    assert all("$HOME/.codex/hooks/nowledge-mem-stop-save.py" not in command for command in codex_stop_commands)
    codex_windows_commands = [
        hook.get("commandWindows", "")
        for entry in codex_hooks.get("Stop", [])
        if isinstance(entry, dict)
        for hook in entry.get("hooks", [])
        if isinstance(hook, dict)
    ]
    assert all("${PLUGIN_ROOT}" not in command for command in codex_windows_commands)
    assert all("%PLUGIN_ROOT%" not in command for command in codex_windows_commands)
    assert any("os.environ.get('PLUGIN_ROOT')" in command for command in codex_windows_commands)
    assert any("os.environ.get('CODEX_HOME')" in command for command in codex_windows_commands)
    assert any("nowledge-mem-stop-save.py" in command for command in codex_windows_commands)
    assert any('python -I -c "import os, runpy, sys' in command for command in codex_windows_commands)
    assert any('py -3 -I -c "import os, runpy, sys' in command for command in codex_windows_commands)
    assert any('python3 -I -c "import os, runpy, sys' in command for command in codex_windows_commands)
    assert (CODEX_PLUGIN / "scripts" / "install_hooks.py").exists()
    assert (CODEX_PLUGIN / "skills" / "working-memory" / "SKILL.md").exists()
    assert (CODEX_PLUGIN / "skills" / "explore-graph" / "SKILL.md").exists()
    assert (CODEX_PLUGIN / "skills" / "save-thread" / "SKILL.md").exists()
    assert "from nmem_runtime import" in codex_save_hook
    assert "CREATE_NO_WINDOW" in codex_runtime
    codex_save_skill = (
        CODEX_PLUGIN / "skills" / "save-thread" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert (CODEX_PLUGIN / "skills" / "save-thread" / "scripts" / "save_thread.sh").exists()
    assert (CODEX_PLUGIN / "skills" / "save-thread" / "scripts" / "save_thread.ps1").exists()
    assert "scripts/save_thread.sh" in codex_save_skill
    assert "scripts\\save_thread.ps1" in codex_save_skill

    openclaw_manifest = _read_json(OPENCLAW_PLUGIN / "openclaw.plugin.json")
    openclaw_pkg = _read_json(OPENCLAW_PLUGIN / "package.json")
    openclaw_client = (OPENCLAW_PLUGIN / "src" / "client.js").read_text(encoding="utf-8")
    openclaw_spawn_env = (OPENCLAW_PLUGIN / "src" / "spawn-env.js").read_text(encoding="utf-8")
    openclaw_context_tool = (OPENCLAW_PLUGIN / "src" / "tools" / "context.js").read_text(encoding="utf-8")
    schema = openclaw_manifest["configSchema"]["properties"]
    assert openclaw_manifest["version"] == openclaw_pkg["version"]
    assert openclaw_manifest["kind"] == ["memory", "context-engine"]
    assert openclaw_manifest["contracts"]["tools"] == [
        "memory_search",
        "memory_get",
        "nowledge_mem_save",
        "nowledge_mem_context",
        "nowledge_mem_connections",
        "nowledge_mem_timeline",
        "nowledge_mem_forget",
        "nowledge_mem_thread_search",
        "nowledge_mem_thread_fetch",
        "nowledge_mem_status",
    ]
    assert "skills/memory-guide" in openclaw_manifest["skills"]
    assert schema["sessionDigest"]["default"] is True
    assert schema["sessionContext"]["default"] is False
    assert "dreaming" in schema
    assert "readContextBundle" in openclaw_client
    assert "readStartupContext" in openclaw_client
    assert "--source-app\", \"openclaw" in openclaw_client
    assert "process.env" not in openclaw_client
    assert "NMEM_AGENT_ID" not in openclaw_client
    assert "NMEM_HOST_AGENT_ID" not in openclaw_client
    assert "process.env" in openclaw_spawn_env
    assert "rendered_markdown" in openclaw_client
    assert "readStartupContext" in openclaw_context_tool
    assert (OPENCLAW_PLUGIN / "src" / "index.js").exists()

    hermes_manifest = (HERMES_PLUGIN / "plugin.yaml").read_text(encoding="utf-8")
    hermes_version = next(
        line.removeprefix("version:").strip()
        for line in hermes_manifest.splitlines()
        if line.startswith("version:")
    )
    assert "name: nowledge-mem" in hermes_manifest
    assert f"version: {registry_by_id['hermes']['version']}" in hermes_manifest.splitlines()
    assert registry_by_id["hermes"]["version"] == hermes_version
    for hook in (
        "prefetch",
        "post_llm_call",
        "on_memory_write",
        "on_pre_compress",
        "on_session_end",
    ):
        assert f"  - {hook}" in hermes_manifest
    assert (HERMES_PLUGIN / "provider.py").exists()
    assert (HERMES_PLUGIN / "client.py").exists()
    assert (HERMES_PLUGIN / "skill_outcome.py").exists()

    opencode_pkg = _read_json(OPENCODE_PLUGIN / "package.json")
    opencode_source = (OPENCODE_PLUGIN / "src" / "index.ts").read_text(encoding="utf-8")
    assert opencode_pkg["name"] == "opencode-nowledge-mem"
    assert opencode_pkg["version"]
    assert registry_by_id["opencode"]["version"] == opencode_pkg["version"]
    assert registry_by_id["opencode"]["capabilities"]["autoCapture"] is True
    assert registry_by_id["opencode"]["autonomy"]["threads"] == "automatic-capture"
    assert 'from "@opencode/plugin"' in opencode_source
    assert "Plugin.define" in opencode_source
    assert "ctx.tool.transform" in opencode_source
    assert "fetchSessionMessages" in opencode_source
    assert "ctx.session.context({ sessionID }" in opencode_source
    assert "nowledge_mem_context_bundle" in opencode_source
    assert 'nmem(withExplicitSpaceArg(["context", "--source-app", "opencode"], args))' in opencode_source
    assert '"--source", "opencode"' in opencode_source
    assert "withAmbientSpaceArg(args)" in opencode_source
    assert "withExplicitSpaceArg" in opencode_source
    assert "spaceToolProperties" in opencode_source
    assert '!next.includes("--space-id")' in opencode_source
    assert "ambientAgentId" in opencode_source
    assert "ambientHostAgentId" in opencode_source
    assert "NMEM_AGENT_ID" in opencode_source
    assert "NMEM_HOST_AGENT_ID" in opencode_source
    assert '["context", "ctx", "wm", "m", "memories", "t", "threads"]' in opencode_source
    assert "nowledge_mem_save_thread" in opencode_source
    assert 'ctx.session.hook("context"' in opencode_source
    assert 'ctx.session.hook("compaction"' in opencode_source
    assert "ctx.event.subscribe" in opencode_source
    assert 'event.type === "session.status"' in opencode_source
    assert 'event.data?.status?.type === "idle"' in opencode_source
    assert 'event.type === "session.idle"' in opencode_source
    assert "syncSessionThread" in opencode_source
    assert "idempotency_key: `opencode:live:${session.sessionID}:${delta.start}-${delta.end}" in opencode_source

    copilot_manifest = _read_json(COPILOT_PLUGIN / ".claude-plugin" / "plugin.json")
    copilot_hooks = _read_json(COPILOT_PLUGIN / "hooks" / "hooks.json")
    copilot_hook = (COPILOT_PLUGIN / "hooks" / "copilot-hook.py").read_text(
        encoding="utf-8"
    )
    copilot_capture = (COPILOT_PLUGIN / "hooks" / "copilot-stop-save.py").read_text(encoding="utf-8")
    assert copilot_manifest["version"]
    assert copilot_marketplace_plugin["version"] == copilot_manifest["version"]
    assert registry_by_id["copilot-cli"]["version"] == copilot_manifest["version"]
    assert '"context", "--source-app", "copilot-cli"' in copilot_hook
    assert "NMEM_AGENT_ID" in copilot_hook
    assert "NMEM_HOST_AGENT_ID" in copilot_hook
    assert "rendered_markdown" in copilot_hook
    assert '"wm", "read"' in copilot_hook
    assert "CREATE_NO_WINDOW" in copilot_capture

    droid_manifest = _read_json(DROID_PLUGIN / ".factory-plugin" / "plugin.json")
    droid_hooks = _read_json(DROID_PLUGIN / "hooks" / "hooks.json")
    droid_hook = (DROID_PLUGIN / "hooks" / "context.mjs").read_text(encoding="utf-8")
    assert droid_manifest["version"] == registry_by_id["droid"]["version"]
    assert "context.mjs" in json.dumps(droid_hooks)
    assert "'--source-app', 'droid'" in droid_hook
    assert "NMEM_AGENT_ID" in droid_hook
    assert "NMEM_HOST_AGENT_ID" in droid_hook
    assert "rendered_markdown" in droid_hook
    assert "'wm', 'read'" in droid_hook

    gemini_pkg = _read_json(GEMINI_PLUGIN / "package.json")
    gemini_hook = (GEMINI_PLUGIN / "hooks" / "session-start.mjs").read_text(encoding="utf-8")
    assert gemini_pkg["version"] == registry_by_id["gemini-cli"]["version"]
    assert "context', '--source-app', 'gemini-cli'" in gemini_hook
    assert "NMEM_AGENT_ID" in gemini_hook
    assert "NMEM_HOST_AGENT_ID" in gemini_hook
    assert "rendered_markdown" in gemini_hook
    assert "wm', 'read'" in gemini_hook

    proma_manifest = _read_json(PROMA_PLUGIN / ".claude-plugin" / "plugin.json")
    proma_hook = (PROMA_PLUGIN / "hooks" / "read-working-memory.py").read_text(encoding="utf-8")
    proma_save_hook = (PROMA_PLUGIN / "hooks" / "save-to-nmem.py").read_text(encoding="utf-8")
    proma_hooks = _read_json(PROMA_PLUGIN / "hooks" / "hooks.json")
    assert proma_manifest["version"] == registry_by_id["proma"]["version"]
    assert proma_hooks["installPath"] == "~/.proma/sdk-config/.claude/settings.json"
    assert proma_hooks["scriptInstallPath"] == "~/.proma/scripts/"
    assert "UserPromptSubmit" in proma_hooks["hooks"]
    assert "asyncRewake" in json.dumps(proma_hooks)
    assert "PROMA_NOWLEDGE_MEM_ENABLED" in json.dumps(proma_hooks)
    assert "${PROMA_HOME}" not in json.dumps(proma_hooks)
    assert "$HOME/.proma/scripts/" in json.dumps(proma_hooks)
    assert '"context", "--source-app", "proma"' in proma_hook
    assert "NMEM_AGENT_ID" in proma_hook
    assert "NMEM_HOST_AGENT_ID" in proma_hook
    assert '"wm", "read"' in proma_hook
    assert "CREATE_NO_WINDOW" in proma_hook
    assert "nowledge-mem:start" in proma_hook
    assert "CLAUDE.md" in proma_hook
    assert "sdk-config" in proma_save_hook
    assert "source\": \"proma\"" in proma_save_hook

    cursor_manifest = _read_json(CURSOR_PLUGIN / ".cursor-plugin" / "plugin.json")
    cursor_hooks = _read_json(CURSOR_PLUGIN / "hooks" / "hooks.json")
    cursor_runtime = (CURSOR_PLUGIN / "hooks" / "nmem-runtime.mjs").read_text(
        encoding="utf-8"
    )
    cursor_hook = (CURSOR_PLUGIN / "hooks" / "session-start.mjs").read_text(encoding="utf-8")
    cursor_stop_hook = (CURSOR_PLUGIN / "hooks" / "stop-save.mjs").read_text(
        encoding="utf-8"
    )
    cursor_readme = (CURSOR_PLUGIN / "README.md").read_text(encoding="utf-8")
    cursor_rule = (CURSOR_PLUGIN / "rules" / "nowledge-mem.mdc").read_text(
        encoding="utf-8"
    )
    cursor_working_memory_skill = (
        CURSOR_PLUGIN / "skills" / "read-working-memory" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert cursor_manifest["version"] == registry_by_id["cursor"]["version"]
    assert cursor_hooks["hooks"]["sessionStart"][0] == {
        "command": 'node "${CURSOR_PLUGIN_ROOT}/hooks/session-start.mjs"',
        "timeout": 15,
    }
    assert cursor_hooks["hooks"]["stop"][0] == {
        "command": 'node "${CURSOR_PLUGIN_ROOT}/hooks/stop-save.mjs"',
        "timeout": 40,
    }
    assert "'context', '--source-app', 'cursor'" in cursor_hook
    assert "'wm', 'read'" in cursor_hook
    assert "additional_context" in cursor_hook
    assert "hookSpecificOutput" not in cursor_hook
    assert "NMEM_CLI_PATH" in cursor_runtime
    assert "NMEM_AGENT_ID" in cursor_runtime
    assert "NMEM_HOST_AGENT_ID" in cursor_runtime
    assert "rendered_markdown" in cursor_runtime
    assert "'t'," in cursor_stop_hook
    assert "'capture'," in cursor_stop_hook
    assert "'--session-id'," in cursor_stop_hook
    assert "result.data?.status === 'enqueued'" in cursor_stop_hook
    assert "ATTEMPT_DELAYS_MS" in cursor_stop_hook
    assert "latest" not in cursor_stop_hook.lower()
    for cursor_guidance in (cursor_readme, cursor_rule, cursor_working_memory_skill):
        assert "read_context_bundle" in cursor_guidance
        assert "read_working_memory" not in cursor_guidance

    workbuddy_marketplace = _read_json(
        COMMUNITY_ROOT / ".workbuddy-plugin" / "marketplace.json"
    )
    workbuddy_marketplace_plugin = next(
        plugin
        for plugin in workbuddy_marketplace["plugins"]
        if plugin.get("name") == "nowledge-mem"
    )
    codebuddy_marketplace = _read_json(
        COMMUNITY_ROOT / ".codebuddy-plugin" / "marketplace.json"
    )
    codebuddy_marketplace_plugin = next(
        plugin
        for plugin in codebuddy_marketplace["plugins"]
        if plugin.get("name") == "nowledge-mem"
    )
    codebuddy_manifest = _read_json(
        CODEBUDDY_PLUGIN / ".codebuddy-plugin" / "plugin.json"
    )
    workbuddy_manifest = _read_json(
        WORKBUDDY_PLUGIN / ".workbuddy-plugin" / "plugin.json"
    )
    workbuddy_mcp = _read_json(WORKBUDDY_PLUGIN / ".mcp.json")
    workbuddy_hooks = _read_json(WORKBUDDY_PLUGIN / "hooks" / "hooks.json")["hooks"]
    workbuddy_hook_source = (
        WORKBUDDY_PLUGIN / "scripts" / "nowledge-mem-hook.mjs"
    ).read_text(encoding="utf-8")
    assert workbuddy_manifest["version"] == registry_by_id["workbuddy"]["version"]
    assert registry_by_id["workbuddy"]["version"] == workbuddy_manifest["version"]
    assert registry_by_id["workbuddy"]["directory"] == WORKBUDDY_PLUGIN.name
    assert workbuddy_marketplace_plugin["version"] == workbuddy_manifest["version"]
    assert workbuddy_marketplace_plugin["source"] == {
        "source": "git-subdir",
        "url": "https://github.com/nowledge-co/community.git",
        "subdir": WORKBUDDY_PLUGIN.name,
    }
    assert (
        ".workbuddy-plugin/marketplace.json"
        in registry_by_id["workbuddy"]["install"]["command"]
    )
    assert (
        "marketplace remove"
        not in registry_by_id["workbuddy"]["install"]["updateCommand"]
    )
    assert codebuddy_manifest["version"] == registry_by_id["codebuddy"]["version"]
    assert registry_by_id["codebuddy"]["version"] == codebuddy_manifest["version"]
    assert codebuddy_marketplace_plugin["version"] == codebuddy_manifest["version"]
    assert codebuddy_marketplace_plugin["source"] == f"./{CODEBUDDY_PLUGIN.name}"
    assert not (CODEBUDDY_PLUGIN / ".workbuddy-plugin" / "plugin.json").exists()
    assert workbuddy_mcp["mcpServers"]["nowledge-mem"] == {"command": "nmem", "args": ["mcp"], "env": {"NMEM_MCP_APP": "WorkBuddy"}}
    assert {"SessionStart", "UserPromptSubmit", "PreCompact", "Stop", "SubagentStop", "SessionEnd"} <= set(
        workbuddy_hooks
    )
    assert "python" not in json.dumps(workbuddy_hooks).lower()
    assert "${CODEBUDDY_PLUGIN_ROOT}/bin/run-node" in json.dumps(workbuddy_hooks)
    assert "agent_transcript_path" in workbuddy_hook_source
    assert '"--from",' in workbuddy_hook_source
    assert "SOURCE_APP" in workbuddy_hook_source
    assert "NMEM_CLI_PATH" in workbuddy_hook_source
    assert "Nowledge Mem CLI" in workbuddy_hook_source
    assert "Nowledge Mem\", \"cli\", \"nmem.cmd" in workbuddy_hook_source
    assert "windowsHide: true" in workbuddy_hook_source
    assert "suppressOutput: true" in workbuddy_hook_source
    assert "hookSpecificOutput" in workbuddy_hook_source
    assert "DEFAULT_COMMAND_TIMEOUT_MS = 25_000" in workbuddy_hook_source
    assert "Math.min(configuredTimeout, 18_000)" in workbuddy_hook_source
    assert "Math.min(configuredTimeout, 7_000)" in workbuddy_hook_source
    assert _executable(WORKBUDDY_PLUGIN / "bin" / "run-node")
    assert (WORKBUDDY_PLUGIN / "CHANGELOG.md").exists()

    pi_pkg = _read_json(PI_PLUGIN / "package.json")
    pi_extension = (PI_PLUGIN / "extensions" / "nowledge-mem.ts").read_text(encoding="utf-8")
    pi_history_sync = (PI_PLUGIN / "scripts" / "sync-history.mjs").read_text(encoding="utf-8")
    assert pi_pkg["version"] == registry_by_id["pi"]["version"]
    assert "./extensions/nowledge-mem.ts" in pi_pkg["pi"]["extensions"]
    assert "./skills" in pi_pkg["pi"]["skills"]
    assert pi_pkg["bin"]["nowledge-mem-pi-sync"] == "scripts/sync-history.mjs"
    assert "NMEM_PLUGIN_SOURCE_APP" in pi_extension
    assert "NMEM_PLUGIN_HOST_LABEL" in pi_extension
    assert 'captureLifecycleEvent(): "agent_end" | "agent_settled"' in pi_extension
    assert ').on(captureEvent' in pi_extension
    assert 'pi.on("session_shutdown"' in pi_extension
    assert 'pi.on("session_before_switch"' in pi_extension
    assert 'pi.on("session_before_compact"' in pi_extension
    assert 'source: sourceApp()' in pi_extension
    assert 'metadata: {' in pi_extension
    assert "external_id" in pi_extension
    assert "deduplicate: true" in pi_extension
    assert "NMEM_SYNC_TIMEOUT_MS" in pi_extension
    assert 'from "./generated/plugin-core/index.js"' in pi_extension
    assert "NMEM_AGENT_ID" in pi_extension
    assert "NMEM_HOST_AGENT_ID" in pi_extension
    assert "custom_message" in pi_extension
    assert "custom" in pi_extension
    assert 'import { execFile } from "node:child_process";' in pi_extension
    assert "LOCAL_WORKING_MEMORY_PATH" in pi_extension
    assert "startupGuidance()" in pi_extension
    assert '["context", "--source-app", sourceApp()]' in pi_extension
    assert '["wm", "read"]' in pi_extension
    assert "rendered_markdown" in pi_extension
    assert "shouldUseLocalWorkingMemoryFallback" in pi_extension
    assert "truncateStartupContext" in pi_extension
    assert 'normalizedId.toLowerCase() !== "unknown"' in pi_extension
    assert "sawReadFailure = true;" in pi_extension
    assert "readFileSync(LOCAL_WORKING_MEMORY_PATH" in pi_extension
    assert "withAmbientNmemArgs" in pi_extension
    assert '!next.includes("--space-id")' in pi_extension
    assert 'pi.on("session_start"' in pi_extension
    assert 'pi.on("before_agent_start"' in pi_extension
    assert 'pi.on("session_compact"' in pi_extension
    assert "const context = resumeStates.get(sessionId(ctx))?.reply?.context.context_text;" in pi_extension
    assert "const prompt = context ? `${event.systemPrompt}\\n\\n${context}` : event.systemPrompt;" in pi_extension
    assert "await appendMemoryContext(prompt, ctx)" in pi_extension
    assert "startupContextCacheKey" in pi_extension
    assert "evictStartupContext" in pi_extension
    assert "degradedReason" in pi_extension
    pi_windows_command = (PI_PLUGIN / "extensions" / "bridge-windows-command.mjs").read_text(encoding="utf-8")
    assert 'import { windowsComspec, windowsCommandLine } from "./bridge-windows-command.mjs";' in pi_extension
    assert "quoteWindowsBatchArg" in pi_windows_command
    assert "rejectWindowsCmdEnvExpansion" in pi_windows_command
    assert '["/d", "/s", "/c", line]' in pi_extension
    assert "windowsVerbatimArguments: true" in pi_extension
    assert 'process.env.NMEM_CLI_PATH || (process.platform === "win32" ? "nmem.cmd" : "nmem")' in pi_extension
    assert 'const line = `"${windowsCommandLine([executable, ...baseArgs])}"`' in pi_extension
    assert "source_app=${source}" in pi_extension
    before_agent_start_block = pi_extension.split('pi.on("before_agent_start"', 1)[1].split(
        "const captureEvent = captureLifecycleEvent()", 1
    )[0]
    assert "message:" not in before_agent_start_block

    step_pkg = _read_json(STEP_CODE_PLUGIN / "package.json")
    step_extension = (STEP_CODE_PLUGIN / "extensions" / "nowledge-mem.ts").read_text(
        encoding="utf-8"
    )
    assert step_pkg["version"] == registry_by_id["step-code"]["version"]
    assert step_pkg["dependencies"]["nowledge-mem-pi"] == "^0.8.27"
    assert step_pkg["pi"]["extensions"] == ["./extensions/nowledge-mem.ts"]
    assert step_pkg["pi"]["skills"] == ["./skills"]
    assert 'process.env.NMEM_PLUGIN_SOURCE_APP = "step-code"' in step_extension
    assert 'process.env.NMEM_PLUGIN_HOST_LABEL = "Step Code"' in step_extension
    assert 'process.env.NMEM_PLUGIN_CAPTURE_EVENT = "agent_settled"' in step_extension
    assert 'import("nowledge-mem-pi/extensions/nowledge-mem.ts")' in step_extension

    omp_pkg = _read_json(OMP_PLUGIN / "package.json")
    omp_extension = (OMP_PLUGIN / "extensions" / "nowledge-mem.ts").read_text(encoding="utf-8")
    omp_agent = (OMP_PLUGIN / "AGENTS.md").read_text(encoding="utf-8")
    assert omp_pkg["version"] == registry_by_id["omp"]["version"]
    assert omp_pkg["dependencies"]["nowledge-mem-pi"] == "^0.8.27"
    assert "./extensions/nowledge-mem.ts" in omp_pkg["omp"]["extensions"]
    assert "./skills" in omp_pkg["omp"]["skills"]
    assert "pi" not in omp_pkg
    assert 'process.env.NMEM_PLUGIN_SOURCE_APP = "omp"' in omp_extension
    assert 'process.env.NMEM_PLUGIN_HOST_LABEL = "OMP"' in omp_extension
    assert f'process.env.NMEM_PLUGIN_VERSION = "{omp_pkg["version"]}"' in omp_extension
    assert 'import("nowledge-mem-pi/extensions/nowledge-mem.ts")' in omp_extension
    assert "nmem --json context --source-app omp" in omp_agent
    assert "source_app=omp" in omp_agent

    assert "PI_CODING_AGENT_SESSION_DIR" in pi_history_sync
    assert "--apply" in pi_history_sync
    assert "historical_import: true" in pi_history_sync
    assert "deduplicate: true" in pi_history_sync
    assert "branchEntries" in pi_history_sync
    assert "warnFilesystem" in pi_history_sync
    assert "isFilesystemError" in pi_history_sync
    assert ".filter(Boolean)" in pi_history_sync
    assert "fileMtimes" in pi_history_sync
    assert "stablePathSuffix" in pi_history_sync
    assert "custom_message" in pi_history_sync

    kimi_root_manifest = _read_json(COMMUNITY_ROOT / "kimi.plugin.json")
    kimi_manifest = _read_json(KIMI_PLUGIN / "kimi.plugin.json")
    kimi_readme = (KIMI_PLUGIN / "README.md").read_text(encoding="utf-8")
    kimi_skill = (KIMI_PLUGIN / "skills" / "nowledge-mem" / "SKILL.md").read_text(encoding="utf-8")
    kimi_installer = (KIMI_PLUGIN / "scripts" / "install_hooks.py").read_text(encoding="utf-8")
    kimi_hook = (KIMI_PLUGIN / "scripts" / "kimi-sync-hook.py").read_text(encoding="utf-8")
    assert kimi_root_manifest["name"] == "nowledge-mem"
    assert kimi_root_manifest["version"] == kimi_manifest["version"]
    assert kimi_root_manifest["skills"] == "./nowledge-mem-kimi-code-plugin/skills/"
    assert kimi_root_manifest["commands"] == "./nowledge-mem-kimi-code-plugin/commands/"
    assert kimi_root_manifest["sessionStart"] == kimi_manifest["sessionStart"]
    assert kimi_root_manifest["skillInstructions"] == kimi_manifest["skillInstructions"]
    assert kimi_root_manifest["interface"] == kimi_manifest["interface"]
    assert set(hook["event"] for hook in kimi_root_manifest["hooks"]) == {
        "UserPromptSubmit",
        "Stop",
        "SessionEnd",
        "PreCompact",
        "SubagentStop",
        "Interrupt",
    }
    for hook in kimi_root_manifest["hooks"]:
        script = "kimi-bridge-startup.py" if hook["event"] == "UserPromptSubmit" else "kimi-sync-hook.py"
        assert f"nowledge-mem-kimi-code-plugin/scripts/{script}" in hook["command"]
    assert kimi_manifest["name"] == "nowledge-mem"
    assert kimi_manifest["version"] == registry_by_id["kimi-code"]["version"]
    assert kimi_manifest["skills"] == "./skills/"
    assert kimi_manifest["sessionStart"]["skill"] == "nowledge-mem"
    assert "mcpServers" not in kimi_manifest
    assert "mcpServers" not in kimi_root_manifest
    assert kimi_manifest["commands"] == "./commands/"
    assert "local MCP server declaration" not in kimi_readme
    assert "nmem config mcp show --host kimi-code" in kimi_readme
    assert "does not declare mcpServers" in kimi_manifest["skillInstructions"]
    kimi_hook_events = {hook["event"] for hook in kimi_manifest["hooks"]}
    assert kimi_hook_events == {"UserPromptSubmit", "Stop", "SessionEnd", "PreCompact", "SubagentStop", "Interrupt"}
    for hook in kimi_manifest["hooks"]:
        if hook["event"] == "UserPromptSubmit":
            assert "./scripts/kimi-bridge-startup.py kimi-code" in hook["command"]
            assert hook["timeout"] == 5
            continue
        assert hook["command"].startswith("python3 ./scripts/kimi-sync-hook.py")
        assert "python ./scripts/kimi-sync-hook.py" in hook["command"]
        assert "py -3 ./scripts/kimi-sync-hook.py" in hook["command"]
        assert hook["timeout"] == 40
    for command_name in ["status", "sync-now", "import-history"]:
        command_path = KIMI_PLUGIN / "commands" / f"{command_name}.md"
        assert command_path.exists()
        command_text = command_path.read_text(encoding="utf-8")
        assert "description:" in command_text
        assert "outdated" in command_text
        assert "CLI" in command_text
    assert "nmem --json context --source-app kimi-code" in kimi_skill
    assert "authorship.agent_id" in kimi_skill
    assert "active_space.primary_space_id" in kimi_skill
    assert "cannot map arbitrary process environment variables into headers" in kimi_skill
    assert "Never derive an identity from `source_app`" in kimi_skill
    assert "nmem --json t sync --from kimi-code --session-id <session-id> --apply" in kimi_skill
    assert "outdated CLI" in kimi_skill
    assert "source_app=kimi-code" in kimi_skill
    assert "Stop" in kimi_installer
    assert "SessionEnd" in kimi_installer
    assert "PreCompact" in kimi_installer
    assert "SubagentStop" in kimi_installer
    assert "Interrupt" in kimi_installer
    assert "BEGIN Nowledge Mem Kimi Code hooks" in kimi_installer
    assert "--from" in kimi_hook
    assert "kimi-code" in kimi_hook
    assert "--session-id" in kimi_hook
    assert '"capture"' in kimi_hook
    assert '"--sync"' in kimi_hook
    assert '"--all-projects"' in kimi_hook
    assert "ENQUEUE_TIMEOUT_SECONDS = 5" in kimi_hook
    assert 'payload.get("status") == "enqueued"' in kimi_hook
    assert "CREATE_NO_WINDOW" in kimi_hook

    kimi_work_manifest = _read_json(KIMI_WORK_CONNECTOR / "kimi.plugin.json")
    kimi_work_skill = (
        KIMI_WORK_CONNECTOR / "skills" / "nowledge-mem" / "SKILL.md"
    ).read_text(encoding="utf-8")
    kimi_work_installer = (
        KIMI_WORK_CONNECTOR / "scripts" / "install_kimi_work_plugin.py"
    ).read_text(encoding="utf-8")
    assert kimi_work_manifest["name"] == "nowledge-mem"
    assert kimi_work_manifest["version"] == registry_by_id["kimi-work"]["version"]
    assert kimi_work_manifest["skills"] == "./skills/"
    assert kimi_work_manifest["sessionStart"]["skill"] == "nowledge-mem"
    assert kimi_work_manifest["mcpServers"]["nowledge-mem"] == {"command": "nmem", "args": ["mcp"], "enabled": True}
    assert [hook["event"] for hook in kimi_work_manifest["hooks"]] == ["UserPromptSubmit"]
    assert "./scripts/kimi-bridge-startup.py kimi-work" in kimi_work_manifest["hooks"][0]["command"]
    assert "nmem --json context --source-app kimi-work" in kimi_work_skill
    assert "nmem t sync --from kimi-work --apply" in kimi_work_skill
    assert "source_app=kimi-work" in kimi_work_skill
    assert "KIMI_WORK_HOME" in kimi_work_installer
    assert "installed.json" in kimi_work_installer

    alma_manifest = _read_json(ALMA_PLUGIN / "manifest.json")
    alma_pkg = _read_json(ALMA_PLUGIN / "package.json")
    alma_skill = ALMA_PLUGIN / "skills" / "nowledge-mem" / "SKILL.md"
    alma_source = (ALMA_PLUGIN / "main.js").read_text(encoding="utf-8")
    assert alma_manifest["version"] == alma_pkg["version"]
    assert alma_skill.exists()
    assert "nowledge_mem_context_bundle" in alma_skill.read_text(encoding="utf-8")
    assert "nowledge_mem_context_bundle" in alma_source
    assert "windowsHide: true" in alma_source


def _run_workbuddy_hook(
    mode: str,
    payload: dict[str, Any],
    *,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "node",
            str(WORKBUDDY_PLUGIN / "scripts" / "nowledge-mem-hook.mjs"),
            mode,
        ],
        input=json.dumps(payload),
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )


def _write_fake_nmem(path: Path) -> None:
    path.write_text(
        dedent(
            f"""\
            #!{sys.executable}
            import json
            import os
            import sys

            capture = os.environ.get("NMEM_TEST_CAPTURE")
            if capture:
                with open(capture, "w", encoding="utf-8") as handle:
                    json.dump(sys.argv[1:], handle)
            if "context" in sys.argv:
                print(json.dumps({{"rendered_markdown": "Current WorkBuddy context"}}))
            else:
                print(json.dumps({{"ok": True}}))
            """
        ),
        encoding="utf-8",
    )
    path.chmod(0o755)


@pytest.mark.skipif(os.name == "nt", reason="fixture requires a POSIX shebang executable")
def test_workbuddy_session_start_injects_rendered_context(tmp_path: Path):
    fake_nmem = tmp_path / "nmem path with spaces"
    _write_fake_nmem(fake_nmem)
    env = os.environ.copy()
    env["NMEM_CLI_PATH"] = str(fake_nmem)
    env["CODEBUDDY_PLUGIN_DATA"] = str(tmp_path / "plugin data")

    result = _run_workbuddy_hook(
        "context",
        {"hook_event_name": "SessionStart", "session_id": "wb-start"},
        env=env,
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["continue"] is True
    assert output["suppressOutput"] is True
    assert (
        output["hookSpecificOutput"]["additionalContext"]
        == "Current WorkBuddy context"
    )


@pytest.mark.skipif(os.name == "nt", reason="fixture requires a POSIX shebang executable")
def test_workbuddy_subagent_stop_syncs_exact_agent_transcript(tmp_path: Path):
    fake_nmem = tmp_path / "nmem"
    _write_fake_nmem(fake_nmem)
    main_transcript = tmp_path / "main session.jsonl"
    agent_transcript = tmp_path / "agent session.jsonl"
    main_transcript.write_text("{}\n", encoding="utf-8")
    agent_transcript.write_text("{}\n", encoding="utf-8")
    capture = tmp_path / "args.json"
    env = os.environ.copy()
    env["NMEM_CLI_PATH"] = str(fake_nmem)
    env["NMEM_TEST_CAPTURE"] = str(capture)
    env["CODEBUDDY_PLUGIN_DATA"] = str(tmp_path / "plugin data")

    result = _run_workbuddy_hook(
        "sync",
        {
            "hook_event_name": "SubagentStop",
            "session_id": "wb-parent-1",
            "agent_id": "wb-agent-1",
            "transcript_path": str(main_transcript),
            "agent_transcript_path": str(agent_transcript),
        },
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"continue": True, "suppressOutput": True}
    args = json.loads(capture.read_text(encoding="utf-8"))
    assert args == [
        "--json",
        "t",
        "capture",
        "--from",
        "workbuddy",
        "--session-id",
        "wb-agent-1",
        "--transcript-path",
        str(agent_transcript),
        "--sync",
        "--all-projects",
    ]


def test_workbuddy_hook_fails_open_when_nmem_is_unavailable(tmp_path: Path):
    env = os.environ.copy()
    env["NMEM_CLI_PATH"] = str(tmp_path / "missing-nmem")
    env["PATH"] = str(tmp_path / "empty-path")
    env["HOME"] = str(tmp_path / "home")
    env["CODEBUDDY_PLUGIN_DATA"] = str(tmp_path / "plugin data")

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, os, subprocess; "
                f"p=subprocess.run([{json.dumps(shutil.which('node') or 'node')}, "
                f"{json.dumps(str(WORKBUDDY_PLUGIN / 'scripts' / 'nowledge-mem-hook.mjs'))}, "
                "'context'], input=json.dumps({'hook_event_name':'SessionStart'}), "
                "text=True, capture_output=True, env=os.environ); "
                "print(json.dumps({'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr}))"
            ),
        ],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    nested = json.loads(result.stdout)
    assert nested["returncode"] == 0
    output = json.loads(nested["stdout"])
    assert output["continue"] is True
    assert output["suppressOutput"] is True


def test_kimi_code_hook_installer_uses_isolated_kimi_home(tmp_path: Path):
    kimi_home = tmp_path / ".kimi-code"
    config = kimi_home / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(
        "\n".join(
            [
                '[model]',
                'default = "kimi-k2"',
                "",
                "[[hooks]]",
                'event = "Notification"',
                "matcher = 'task\\.completed'",
                'command = "echo done"',
                "timeout = 5",
                "",
            ]
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["KIMI_CODE_HOME"] = str(kimi_home)
    installer = KIMI_PLUGIN / "scripts" / "install_hooks.py"
    _run([sys.executable, str(installer)], env=env, timeout=30)
    _run([sys.executable, str(installer)], env=env, timeout=30)

    hook_path = kimi_home / "hooks" / "nowledge-mem-sync-hook.py"
    assert hook_path.exists()
    assert os.access(hook_path, os.X_OK)

    text = config.read_text(encoding="utf-8")
    assert text.count("BEGIN Nowledge Mem Kimi Code hooks") == 1
    assert 'event = "Notification"' in text
    assert "nowledge-mem-sync-hook.py" in text
    assert "python3" in text or "py -3" in text
    assert str(sys.executable) not in text
    parsed = tomllib.loads(text)
    events = [hook["event"] for hook in parsed["hooks"]]
    assert events == ["Notification", "Stop", "SessionEnd", "PreCompact", "SubagentStop", "Interrupt"]
    assert any(path.name.startswith("config.toml.") and path.name.endswith(".bak") for path in kimi_home.iterdir())


def test_kimi_code_hook_installer_preserves_config_on_broken_managed_block(tmp_path: Path):
    kimi_home = tmp_path / ".kimi-code"
    config = kimi_home / "config.toml"
    config.parent.mkdir(parents=True)
    original = "\n".join(
        [
            '[model]',
            'default = "kimi-k2"',
            "",
            "# BEGIN Nowledge Mem Kimi Code hooks (managed by nowledge-mem-kimi-code-plugin)",
            "[[hooks]]",
            'event = "Stop"',
            'command = "python3 old-hook.py"',
            "",
            "[ui]",
            'theme = "dark"',
            "",
        ]
    )
    config.write_text(original, encoding="utf-8")

    env = os.environ.copy()
    env["KIMI_CODE_HOME"] = str(kimi_home)
    installer = KIMI_PLUGIN / "scripts" / "install_hooks.py"
    result = subprocess.run(
        [sys.executable, str(installer)],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert result.returncode != 0
    assert "missing its END marker" in result.stderr
    assert config.read_text(encoding="utf-8") == original
    assert not any(path.name.endswith(".bak") for path in kimi_home.iterdir())


@pytest.mark.skipif(os.name == "nt", reason="fixture requires a POSIX shebang executable")
def test_kimi_code_sync_hook_invokes_nmem_for_session_id(tmp_path: Path):
    kimi_home = tmp_path / ".kimi-code"
    bin_dir = tmp_path / "bin"
    calls_file = tmp_path / "nmem-calls.jsonl"
    bin_dir.mkdir()
    fake_nmem = bin_dir / "nmem"
    fake_nmem.write_text(
        "\n".join(
            [
                "#!/usr/bin/env python3",
                "import json, os, sys",
                "with open(os.environ['NMEM_FAKE_CALLS'], 'a', encoding='utf-8') as handle:",
                "    handle.write(json.dumps(sys.argv[1:]) + '\\n')",
                "print('{\"status\":\"enqueued\"}')",
            ]
        ),
        encoding="utf-8",
    )
    fake_nmem.chmod(0o755)

    env = os.environ.copy()
    env["KIMI_CODE_HOME"] = str(kimi_home)
    env["NMEM_FAKE_CALLS"] = str(calls_file)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    hook = KIMI_PLUGIN / "scripts" / "kimi-sync-hook.py"
    payload = json.dumps({"hook_event_name": "Stop", "session_id": "kimi-session-123"})

    result = subprocess.run(
        [sys.executable, str(hook)],
        input=payload,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0
    calls = [json.loads(line) for line in calls_file.read_text(encoding="utf-8").splitlines()]
    assert calls == [
        [
            "--json",
            "t",
            "capture",
            "--from",
            "kimi-code",
            "--session-id",
            "kimi-session-123",
            "--sync",
            "--all-projects",
        ]
    ]
    log_text = (kimi_home / "logs" / "nowledge-mem-hook.log").read_text(encoding="utf-8")
    assert "queued Stop kimi-session-123" in log_text


def test_pi_registry_matches_discoverable_skills():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    pi = next(item for item in registry["integrations"] if item["id"] == "pi")
    skill_roots = _read_json(PI_PLUGIN / "package.json")["pi"]["skills"]
    exposed = {
        skill.parent.name
        for root in skill_roots
        for skill in (PI_PLUGIN / root).glob("*/SKILL.md")
    }
    assert "bridge" in exposed
    assert exposed == set(pi["skills"])


def test_pi_npm_bin_target_is_publishable():
    pi_pkg = _read_json(PI_PLUGIN / "package.json")
    bin_target = pi_pkg["bin"]["nowledge-mem-pi-sync"]
    bin_script = PI_PLUGIN / bin_target

    # npm 11 strips bin targets whose relative path starts with "./" during
    # publish normalization, even when the script itself is otherwise valid.
    assert bin_target == "scripts/sync-history.mjs"
    assert _executable(bin_script)
    assert bin_script.read_text(encoding="utf-8").startswith("#!/usr/bin/env node\n")


def test_kimi_work_installer_writes_managed_plugin_record(tmp_path: Path):
    kimi_home = tmp_path / "kimi-work-home"
    existing_root = kimi_home / "plugins" / "managed" / "nowledge-mem"
    existing_root.mkdir(parents=True)
    installed = kimi_home / "plugins" / "installed.json"
    installed.write_text(
        json.dumps(
            {
                "version": 1,
                "plugins": [
                    {
                        "id": "nowledge-mem",
                        "root": str(existing_root),
                        "source": "local-path",
                        "enabled": False,
                        "installedAt": "2026-01-01T00:00:00+00:00",
                        "capabilities": {
                            "mcpServers": {"nowledge-mem": {"enabled": False}}
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = _run(
        [
            sys.executable,
            str(KIMI_WORK_CONNECTOR / "scripts" / "install_kimi_work_plugin.py"),
        ],
        env={**os.environ, "KIMI_WORK_HOME": str(kimi_home)},
    )

    assert "Restart Kimi Work" in result.stdout
    assert (existing_root / "kimi.plugin.json").exists()
    assert (existing_root / "skills" / "nowledge-mem" / "SKILL.md").exists()
    data = _read_json(installed)
    record = next(item for item in data["plugins"] if item["id"] == "nowledge-mem")
    assert record["root"] == str(existing_root)
    assert record["enabled"] is False
    assert record["installedAt"] == "2026-01-01T00:00:00+00:00"
    assert record["capabilities"]["mcpServers"]["nowledge-mem"]["enabled"] is False
    assert record["originalSource"] == str(KIMI_WORK_CONNECTOR)


@pytest.mark.parametrize(("api_prefix", "roster_status"), [("", 200), ("/remote-api", 200), ("/remote-api", 405)])
def test_pi_history_sync_script_previews_and_appends_idempotently(tmp_path: Path, api_prefix: str, roster_status: int):
    if shutil.which("node") is None:
        pytest.skip("Pi history sync script smoke requires node on PATH")

    session_dir = tmp_path / "pi-sessions"
    session_dir.mkdir()
    session_file = session_dir / "session-one.jsonl"
    session_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "type": "session",
                        "version": 3,
                        "id": "History Session/One",
                        "timestamp": "2026-06-10T00:00:00Z",
                        "cwd": "/tmp/pi-history-project",
                    }
                ),
                json.dumps(
                    {
                        "type": "message",
                        "id": "u1",
                        "parentId": None,
                        "timestamp": "2026-06-10T00:00:01Z",
                        "message": {"role": "user", "content": "history user message"},
                    }
                ),
                json.dumps(
                    {
                        "type": "message",
                        "id": "old-assistant",
                        "parentId": "u1",
                        "timestamp": "2026-06-10T00:00:02Z",
                        "message": {"role": "assistant", "content": "abandoned branch should not import"},
                    }
                ),
                json.dumps(
                    {
                        "type": "custom_message",
                        "id": "ctx",
                        "parentId": "u1",
                        "timestamp": "2026-06-10T00:00:03Z",
                        "customType": "visible-extension",
                        "content": "visible extension context",
                        "display": True,
                    }
                ),
                json.dumps(
                    {
                        "type": "message",
                        "id": "hidden-context",
                        "parentId": "ctx",
                        "timestamp": "2026-06-10T00:00:03Z",
                        "message": {"role": "custom", "content": "Context Bundle should not sync"},
                    }
                ),
                json.dumps(
                    {
                        "type": "message",
                        "id": "a1",
                        "parentId": "hidden-context",
                        "timestamp": "2026-06-10T00:00:04Z",
                        "message": {"role": "assistant", "content": "history assistant message"},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    script = PI_PLUGIN / "scripts" / "sync-history.mjs"
    preview = _run(["node", str(script), "--session-dir", str(session_dir), "--json"], timeout=30)
    preview_json = json.loads(preview.stdout)
    assert preview_json["summary"]["apply"] is False
    assert preview_json["summary"]["found"] == 1
    assert preview_json["summary"]["importable"] == 1
    assert preview_json["sessions"][0]["threadId"] == "pi-history-session-one"
    assert preview_json["sessions"][0]["messageCount"] == 3
    preview_text = json.dumps(preview_json)
    assert "Context Bundle should not sync" not in preview_text
    assert "abandoned branch should not import" not in preview_text
    assert "visible extension context" in preview_text

    calls: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            assert self.headers.get("X-Nmem-Space-Protocol") == "exact-v1"
            if self.path.startswith("/remote-api/"):
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(roster_status)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"spaces":[{"id":"pi-history-space","name":"pi-history-space"}]}')

        def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            length = int(self.headers.get("content-length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            if self.path.startswith("/remote-api/"):
                self.send_response(404)
                self.end_headers()
                return
            calls.append(
                {
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": json.loads(body) if body else {},
                }
            )
            if self.path == "/threads":
                self.send_response(409)
                self.send_header("content-type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"detail":"thread already exists"}')
                return
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true,"messages_added":0}')

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        env = os.environ.copy()
        env["NMEM_API_URL"] = f"http://127.0.0.1:{server.server_address[1]}{api_prefix}"
        env["NMEM_API_KEY"] = "synthetic-only"
        env["NMEM_SPACE"] = "pi-history-space"
        env["NMEM_AGENT_ID"] = "PiHistoryAgent"
        env["NMEM_HOST_AGENT_ID"] = "raft:PiHistoryAgent"
        run = _run if roster_status == 200 else subprocess.run
        result = run(
            ["node", str(script), "--session-dir", str(session_dir), "--json", "--apply"],
            env=env,
            timeout=30,
            **({"capture_output": True, "text": True} if roster_status != 200 else {}),
        )
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()

    applied = json.loads(result.stdout)
    if roster_status != 200:
        assert result.returncode != 0
        assert applied["summary"]["failed"] == 1
        assert applied["sessions"][0]["status"] == roster_status
        assert calls == []
        return
    assert applied["summary"]["created"] == 0
    assert applied["summary"]["appended"] == 1
    assert applied["summary"]["failed"] == 0
    assert [call["path"] for call in calls] == ["/threads", "/threads/pi-history-session-one/append"]

    create_body = calls[0]["body"]
    append_body = calls[1]["body"]
    assert create_body["source"] == "pi"
    assert create_body["space_id"] == "pi-history-space"
    assert create_body["metadata"]["historical_import"] is True
    assert create_body["metadata"]["analysis"] == "searchable-now-distill-on-demand"
    assert create_body["metadata"]["sync_reason"] == "history_sync"
    assert create_body["metadata"]["agent_id"] == "PiHistoryAgent"
    assert create_body["metadata"]["host_agent_id"] == "raft:PiHistoryAgent"
    assert create_body["project"] == "/tmp/pi-history-project"
    assert create_body["workspace"] == "/tmp/pi-history-project"
    assert [message["content"] for message in create_body["messages"]] == [
        "history user message",
        "Pi custom context (visible-extension):\nvisible extension context",
        "history assistant message",
    ]
    assert all(message["metadata"]["source_app"] == "pi" for message in create_body["messages"])
    assert append_body["deduplicate"] is True
    assert append_body["space_id"] == "pi-history-space"
    assert append_body["historical_import"] is True
    assert append_body["analysis"] == "searchable-now-distill-on-demand"
    assert append_body["idempotency_key"] == "pi:history:History Session/One:3"


def test_pi_history_sync_script_avoids_ambiguous_session_identity(tmp_path: Path):
    if shutil.which("node") is None:
        pytest.skip("Pi history sync script smoke requires node on PATH")

    script = PI_PLUGIN / "scripts" / "sync-history.mjs"

    def write_session(path: Path, *, include_ids: bool = True) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        user_entry = {
            "type": "message",
            "timestamp": "2026-06-10T00:00:01Z",
            "message": {"role": "user", "content": f"user from {path.parent.name}"},
        }
        assistant_entry = {
            "type": "message",
            "timestamp": "2026-06-10T00:00:02Z",
            "message": {"role": "assistant", "content": f"assistant from {path.parent.name}"},
        }
        if include_ids:
            user_entry.update({"id": "u1", "parentId": None})
            assistant_entry.update({"id": "a1", "parentId": "u1"})
        path.write_text(
            "\n".join(
                [
                    json.dumps({"type": "session", "version": 3, "timestamp": "2026-06-10T00:00:00Z"}),
                    json.dumps(user_entry),
                    json.dumps(assistant_entry),
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    write_session(tmp_path / "one" / "session.jsonl")
    write_session(tmp_path / "two" / "session.jsonl")
    write_session(tmp_path / "broken" / "session.jsonl", include_ids=False)

    preview = _run(["node", str(script), "--session-dir", str(tmp_path), "--json"], timeout=30)
    preview_json = json.loads(preview.stdout)
    thread_ids = [session["threadId"] for session in preview_json["sessions"]]

    assert preview_json["summary"]["found"] == 3
    assert preview_json["summary"]["importable"] == 2
    assert len({thread_id for thread_id in thread_ids if thread_id.startswith("pi-session-")}) == 3
    assert len(set(thread_ids)) == 3
    skipped = [session for session in preview_json["sessions"] if not session["importable"]]
    assert len(skipped) == 1
    assert skipped[0]["messageCount"] == 0


def test_registry_updates_target_the_extension_without_replacing_local_copies():
    hosts = {row["id"]: row["install"] for row in _read_json(
        COMMUNITY_ROOT / "integrations.json"
    )["integrations"] if row.get("install")}
    assert hosts["pi"]["updateCommand"] == "pi update --extension npm:nowledge-mem-pi --no-approve"
    assert hosts["openclaw"]["updateCommand"] == "openclaw plugins update openclaw-nowledge-mem"
    assert "updateCommand" not in hosts["cursor"]
    assert "rm -rf" not in hosts["cursor"]["command"]
    # Guide-only prefix consumed by the desktop installer. Do not offer Bash
    # to a Windows user when automatic setup is unavailable.
    assert hosts["cursor"].get("windowsCommand", "").startswith("Manual setup:")
    for host, directory in (("pi", "nowledge-mem-pi-package"), ("openclaw", "nowledge-mem-openclaw-plugin")):
        readme = (COMMUNITY_ROOT / directory / "README.md").read_text(encoding="utf-8")
        assert f"\n{hosts[host]['updateCommand']}\n" in readme
    assert hosts["codex-cli"]["updateCommand"] == (
        "codex plugin marketplace upgrade nowledge-community && "
        "codex plugin add nowledge-mem@nowledge-community"
    )


def test_registry_connect_contract_points_agent_prompts_to_universal_skill():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    connect = registry["connect"]
    integrations = registry["integrations"]
    integration_ids = {entry["id"] for entry in integrations}

    assert connect["skillUrl"] == "https://mem.nowledge.co/SKILL.md"
    assert "https://mem.nowledge.co/SKILL.md" in connect["prompt"]
    assert "https://mem.nowledge.co/SKILL.md" in connect["promptZh"]
    assert set(connect["appliesTo"]) <= integration_ids
    assert set(connect["doesNotApplyTo"]) <= integration_ids

    agent_guide_entries = [
        entry for entry in integrations if entry.get("install", {}).get("agentGuide")
    ]
    assert agent_guide_entries
    for entry in agent_guide_entries:
        guide = entry["install"]["agentGuide"]
        assert "https://mem.nowledge.co/SKILL.md" in guide["prompt"], entry["id"]
        assert "https://mem.nowledge.co/SKILL.md" in guide["promptZh"], entry["id"]
        if entry["id"] == "chatgpt-cloud":
            # Hosted official setup verifies the exposed search/write tools;
            # it must not require access to a user's briefing as an install check.
            assert "Verify search" in guide["prompt"]
            assert "验证搜索" in guide["promptZh"]
        elif entry["id"] == "cherry-studio":
            # This foreground companion captures originals; it does not inject
            # a briefing or install model-facing recall skills.
            assert entry["capabilities"]["workingMemory"] is False
            assert entry["threadSave"]["method"] == "cli-native"
            assert "Preview the exact local database" in guide["prompt"]
            assert "先预览明确选择的本地数据库" in guide["promptZh"]
            assert "Never infer consent" in guide["prompt"]
            assert "MCP 接通不代表同意上传历史" in guide["promptZh"]
        elif entry["id"] == "microsoft-365-copilot":
            # Tenant setup must not require disclosing a personal briefing.
            assert entry["availability"] == "guided"
            assert not any(entry["capabilities"].values())
            assert "Copilot Studio" in guide["prompt"]
            assert "Copilot Studio" in guide["promptZh"]
            assert "per-user credentials" in guide["prompt"]
            assert "各用户自己的连接凭据" in guide["promptZh"]
        elif entry["id"] in {"muse", "dots", "grok-bot"}:
            # Hosted launchers delegate protocol and tool checks to the full skill.
            assert "/docs/integrations/" in guide["prompt"], entry["id"]
            assert "/docs/integrations/" in guide["promptZh"], entry["id"]
            assert "https://mem.nowledge.co/SKILL.md" in guide["prompt"], entry["id"]
            assert "shared/remote-mcp" not in guide["prompt"], entry["id"]
            assert "shared/remote-mcp" not in guide["promptZh"], entry["id"]
            bridge_skill = "shared/bridge/nowledge-bridge-mcp/SKILL.md"
            assert (COMMUNITY_ROOT / bridge_skill).is_file()
            bridge_url = f"https://raw.githubusercontent.com/nowledge-co/community/main/{bridge_skill}"
            for locale, save, reload in (
                ("prompt", "save the full Bridge skill", "new conversations"),
                ("promptZh", "完整 Bridge 指南", "新对话按需加载"),
            ):
                assert all(part in guide[locale] for part in (bridge_url, save, reload)), entry["id"]
        else:
            assert "Context Bundle or Working Memory check" in guide["prompt"], entry["id"]
            assert "Context Bundle 或 Working Memory 检查" in guide["promptZh"], entry["id"]
        if entry["id"] not in {"muse", "dots", "grok-bot"}:
            assert "/docs/integrations/" not in guide["prompt"], entry["id"]
            assert "/docs/integrations/" not in guide["promptZh"], entry["id"]

    by_id = {entry["id"]: entry for entry in integrations}
    assert "raft" in integration_ids
    assert "slock" not in integration_ids
    assert "slock" in by_id["raft"]["aliases"]
    assert by_id["copilot-cli"]["version"] == _read_json(COPILOT_PLUGIN / ".claude-plugin" / "plugin.json")["version"]
    gemini_version = by_id["gemini-cli"]["version"]
    for manifest in ("gemini-extension.json", "package.json"):
        assert gemini_version == _read_json(GEMINI_PLUGIN / manifest)["version"]
    assert by_id["grok"]["name"] == "Grok Build CLI"
    assert by_id["cursor"]["name"] == "Grok Build Desktop (Cursor)"
    assert by_id["grok-bot"]["name"] == "Grok Bot"
    for host in ("cursor", "grok"):
        row = by_id[host]
        assert row["directory"] in row["install"]["command"]
        assert row["name"] in row["install"]["agentGuide"]["prompt"]
        assert f"--from {host} " in row["threadSave"]["historicalCommand"]
    assert by_id["grok"]["autonomy"]["bootstrap"] == "guided"
    assert by_id["cursor"]["version"] == _read_json(CURSOR_PLUGIN / ".cursor-plugin" / "plugin.json")["version"]
    assert by_id["cursor"]["transport"] == "mcp+hook"
    assert by_id["cursor"]["capabilities"]["autoCapture"] is True
    assert by_id["cursor"]["threadSave"]["method"] == "hook+cli-native"
    assert by_id["cursor"]["threadSave"]["command"] == "nmem t save --from cursor"
    assert by_id["cursor"]["autonomy"]["threads"] == "automatic-capture"
    assert "save-thread" in by_id["cursor"]["skills"]
    assert "bridge" in by_id["cursor"]["skills"]
    # External release: this contract checks the delivery source, not today's version.
    assert by_id["google-antigravity"]["externalRepo"] == "https://github.com/nowledge-co/nowledge-mem-google-antigravity"
    assert "nmem-graph-explore" in by_id["google-antigravity"]["skills"]
    assert "/nmem-graph-explore" in by_id["google-antigravity"]["slashCommands"]
    assert "nmem-bridge-chat" in by_id["google-antigravity"]["skills"]
    assert "/nmem-bridge-chat" in by_id["google-antigravity"]["slashCommands"]
    assert by_id["droid"]["version"] == _read_json(
        COMMUNITY_ROOT / "nowledge-mem-droid-plugin/.factory-plugin/plugin.json"
    )["version"]
    assert by_id["openclaw"]["version"] == _read_json(OPENCLAW_PLUGIN / "package.json")["version"]
    assert by_id["proma"]["version"] == _read_json(PROMA_PLUGIN / ".claude-plugin" / "plugin.json")["version"]
    assert by_id["opencode"]["version"] == _read_json(OPENCODE_PLUGIN / "package.json")["version"]
    assert by_id["opencode"]["install"]["requiresHostVersionSelection"] is True
    assert by_id["pi"]["version"] == _read_json(PI_PLUGIN / "package.json")["version"]
    assert by_id["pi"]["capabilities"]["autoRecall"] is True
    assert by_id["pi"]["autonomy"]["recall"] == "startup-context-injection"
    assert by_id["grok-bot"]["version"] is None
    assert by_id["grok-bot"]["directory"] is None
    assert by_id["grok-bot"]["transport"] == "mcp"
    assert by_id["grok-bot"]["capabilities"]["autoCapture"] is False
    assert by_id["grok-bot"]["autonomy"]["threads"] == "none"
    assert "command" not in by_id["grok-bot"]["install"]
    assert "updateCommand" not in by_id["grok-bot"]["install"]
    grok_prompt = by_id["grok-bot"]["install"]["agentGuide"]["prompt"]
    grok_prompt_zh = by_id["grok-bot"]["install"]["agentGuide"]["promptZh"]
    for text in (grok_prompt, grok_prompt_zh):
        assert "Thread" in text
        assert "/docs/integrations/grok-bot" in text
    # Complete tool-use and sync rules live at the universal skill URL.
    for text in (grok_prompt, grok_prompt_zh):
        assert "https://mem.nowledge.co/SKILL.md" in text
        assert "shared/remote-mcp" not in text
    chatgpt_prompt = by_id["chatgpt-cloud"]["install"]["agentGuide"]["prompt"]
    chatgpt_prompt_zh = by_id["chatgpt-cloud"]["install"]["agentGuide"]["promptZh"]
    for text in (chatgpt_prompt, chatgpt_prompt_zh):
        assert "custom MCP connection" in text or "自定义 MCP 连接" in text
        assert "Nowledge Cloud" in text
        assert "Team" in text
        assert "Access Anywhere" in text
        assert "Nowledge Link" in text
        assert "https://nowled.ge/openai" in text
        assert "scoped write" in text or "范围明确的写入" in text
        assert "pending review" not in text
    assert "For Mem running on the user's computer" in chatgpt_prompt
    assert "Mem 在自己的电脑上" in chatgpt_prompt_zh
    assert by_id["chatgpt-cloud"]["install"]["publicDirectoryStatus"] == "published"
    claude_prompt = by_id["claude-cloud"]["install"]["agentGuide"]["prompt"]
    claude_prompt_zh = by_id["claude-cloud"]["install"]["agentGuide"]["promptZh"]
    for text in (claude_prompt, claude_prompt_zh):
        assert "Connect to Claude" in text
        assert "Access Anywhere" in text
        assert "scoped write" in text or "有范围的写入" in text
    claude_requirements = " ".join(
        by_id["claude-cloud"]["autonomy"]["bestResultRequires"]
    )
    for plan in ("Free", "Pro", "Max", "Team", "Enterprise"):
        assert plan in claude_requirements
    assert "beta" not in claude_requirements.lower()
    assert by_id["kimi-code"]["version"] == _read_json(KIMI_PLUGIN / "kimi.plugin.json")["version"]
    assert by_id["kimi-code"]["directory"] == "nowledge-mem-kimi-code-plugin"
    assert by_id["kimi-code"]["transport"] == "skills+hook+mcp-config"
    assert by_id["kimi-code"]["capabilities"]["autoCapture"] is True
    assert by_id["kimi-code"]["threadSave"]["method"] == "hook+cli-native"
    assert by_id["kimi-code"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["kimi-code"]["install"]["command"] == (
        "/plugins install https://github.com/nowledge-co/community/tree/main"
    )
    assert by_id["kimi-code"]["install"]["updateCommand"] == (
        "/plugins install https://github.com/nowledge-co/community/tree/main"
    )
    assert "latest GitHub Release" in by_id["kimi-code"]["install"]["configRequired"]
    assert by_id["kimi-code"]["skills"] == ["nowledge-mem"]
    assert by_id["kimi-code"]["slashCommands"] == [
        "nowledge-mem:status",
        "nowledge-mem:sync-now",
        "nowledge-mem:import-history",
    ]
    dim_log = (COMMUNITY_ROOT / by_id["dim"]["directory"] / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {by_id['dim']['version']} -" in dim_log
    assert by_id["dim"]["directory"] == "nowledge-mem-dim-plugin"
    assert by_id["dim"]["transport"] == "mcp+hook+cli"
    assert by_id["dim"]["capabilities"]["autoCapture"] is True
    assert by_id["dim"]["capabilities"]["autoRecall"] is True
    assert by_id["dim"]["threadSave"]["method"] == "hook+cli-import"
    assert by_id["dim"]["threadSave"]["runtime"] == "dim"
    assert by_id["dim"]["threadSave"]["command"].startswith("nmem t import")
    assert "--source dim" in by_id["dim"]["threadSave"]["command"]
    assert by_id["dim"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["dim"]["install"]["command"].startswith("dima plugin install")
    assert "dim" in connect["appliesTo"]
    assert by_id["dim"]["skills"] == [
        "read-working-memory",
        "search-memory",
        "distill-memory",
        "explore-graph",
        "status",
    ]
    assert by_id["kimi-work"]["version"] == _read_json(KIMI_WORK_CONNECTOR / "kimi.plugin.json")["version"]
    assert by_id["kimi-work"]["directory"] == "nowledge-mem-kimi-work-connector"
    assert by_id["kimi-work"]["transport"] == "mcp+skills+hook"
    assert by_id["kimi-work"]["capabilities"]["autoCapture"] is False
    assert by_id["kimi-work"]["threadSave"]["method"] == "cli-native"
    assert by_id["kimi-work"]["threadSave"]["historicalCommand"] == (
        "nmem t sync --from kimi-work"
    )
    assert by_id["kimi-work"]["autonomy"]["threads"] == "import-only"
    assert by_id["kimi-work"]["skills"] == ["nowledge-mem"]
    assert by_id["antigravity-extractor"]["threadSave"]["method"] == "cli-native"
    assert by_id["antigravity-extractor"]["autonomy"]["threads"] == "import-only"
    assert "nmem t sync --from antigravity" in by_id["antigravity-extractor"][
        "autonomy"
    ]["bestResultRequires"][0]
    zcode = by_id["zcode"]
    zcode_marketplace = _read_json(COMMUNITY_ROOT / ".zcode-plugin" / "marketplace.json")
    assert zcode["version"] == zcode_marketplace["plugins"][0]["version"]
    assert zcode["type"] == "plugin"
    assert zcode["directory"] is None
    assert zcode["externalRepo"] == "https://github.com/nowledge-co/zcode-plugin"
    assert zcode["transport"] == "plugin+mcp+skills+commands+hooks"
    assert zcode["capabilities"]["autoRecall"] is True
    assert zcode["capabilities"]["autoCapture"] is True
    assert zcode["threadSave"]["method"] == "hook+cli-native"
    assert zcode["threadSave"]["command"] == (
        "nmem t sync --from zcode --session-dir <transcript_path> --session-id <session-id> --all-projects --apply"
    )
    assert zcode["autonomy"]["bootstrap"] == "automatic"
    assert zcode["autonomy"]["threads"] == "automatic-capture"
    assert "nowledge-co/zcode-plugin" in zcode["install"]["command"]
    assert "Check for updates" in zcode["install"]["updateCommand"]
    assert "save-thread" not in zcode["skills"]
    assert zcode["slashCommands"] == [
        "nowledge-mem-status",
        "nowledge-mem-sync-now",
        "nowledge-mem-save-handoff",
    ]
    dsh = by_id["deepseek-harness"]
    assert dsh["version"] == _read_json(DEEPSEEK_HARNESS_PLUGIN / "package.json")["version"]
    assert dsh["type"] == "plugin"
    assert dsh["directory"] == "nowledge-mem-deepseek-harness-plugin"
    assert dsh["externalRepo"] == "https://github.com/nowledge-co/nowledge-mem-deepseek-harness"
    assert dsh["transport"] == "dsh-bundle+mcp+cli"
    assert dsh["capabilities"]["autoRecall"] is True
    assert dsh["capabilities"]["autoCapture"] is True
    assert dsh["threadSave"]["method"] == "cordis-session-event+cli-import"
    assert dsh["autonomy"]["bootstrap"] == "automatic"
    assert dsh["autonomy"]["threads"] == "automatic-capture"
    assert dsh["install"]["command"] == "dsh plugin --profile web add github:nowledge-co/nowledge-mem-deepseek-harness"
    assert "dsh-plugin" in dsh["install"]["configRequired"]
    assert "standalone repository" in dsh["threadSave"]["note"]
    assert "dsh-plugin" in dsh["threadSave"]["note"]
    assert "mcp__nowledge_mem__memory_search" in dsh["toolNaming"]["tools"]
    for connector_id in ["mimo-code"]:
        connector = by_id[connector_id]
        assert connector["version"] is None
        assert connector["transport"] == "mcp+skills"
        assert connector["capabilities"]["autoCapture"] is False
        assert connector["install"]["command"] == f"nmem config mcp show --host {connector_id}"
        assert "save-handoff" in connector["skills"]
        assert "save-thread" not in connector["skills"]
    for connector_id in ["mimo-code"]:
        connector = by_id[connector_id]
        assert connector["threadSave"]["method"] == "cli-native"
        assert connector["autonomy"]["threads"] == "import-only"
        assert connector["threadSave"]["historicalCommand"] == (
            f"nmem t sync --from {connector_id}"
        )
    assert by_id["alma"]["version"] == _read_json(ALMA_PLUGIN / "package.json")["version"]
    assert by_id["alma"]["skills"] == ["nowledge-mem"]
    assert "nowledge_mem_context_bundle" in by_id["alma"]["toolNaming"]["tools"]
    bub = tomllib.loads((BUB_PLUGIN / "pyproject.toml").read_text(encoding="utf-8"))
    assert by_id["bub"]["version"] == bub["project"]["version"]
    assert by_id["pi"]["threadSave"]["method"] == "plugin-capture"
    assert by_id["pi"]["capabilities"]["autoCapture"] is True
    assert by_id["pi"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["step-code"]["version"] == _read_json(STEP_CODE_PLUGIN / "package.json")["version"]
    assert by_id["step-code"]["directory"] == "nowledge-mem-step-code"
    assert by_id["step-code"]["transport"] == "plugin+cli"
    assert by_id["step-code"]["capabilities"]["autoRecall"] is True
    assert by_id["step-code"]["capabilities"]["autoCapture"] is True
    assert by_id["step-code"]["threadSave"]["method"] == "plugin-capture"
    assert by_id["step-code"]["threadSave"]["historicalCommand"] == (
        "nmem t sync --from step-code"
    )
    assert by_id["step-code"]["autonomy"]["recall"] == "startup-context-injection"
    assert by_id["step-code"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["step-code"]["install"]["command"] == (
        "step install npm:nowledge-mem-step-code"
    )
    assert by_id["step-code"]["install"]["updateCommand"] == (
        "step update npm:nowledge-mem-step-code"
    )
    assert "save-thread" in by_id["step-code"]["skills"]
    assert by_id["omp"]["version"] == _read_json(OMP_PLUGIN / "package.json")["version"]
    assert by_id["omp"]["directory"] == "nowledge-mem-omp-plugin"
    assert by_id["omp"]["transport"] == "plugin+cli"
    assert by_id["omp"]["capabilities"]["autoRecall"] is True
    assert by_id["omp"]["capabilities"]["autoCapture"] is True
    assert by_id["omp"]["threadSave"]["method"] == "plugin-capture"
    assert by_id["omp"]["threadSave"]["historicalCommand"] == "nmem t sync --from omp"
    assert by_id["omp"]["autonomy"]["recall"] == "startup-context-injection"
    assert by_id["omp"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["omp"]["install"]["command"] == "omp plugin install nowledge-mem-omp"
    assert "save-thread" in by_id["omp"]["skills"]
    assert "nowledge_mem_context_bundle" in by_id["opencode"]["toolNaming"]["tools"]


def test_claude_marketplace_commands_work_for_existing_registration(tmp_path: Path):
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    claude = next(item for item in registry["integrations"] if item["id"] == "claude-code")
    install_command = claude["install"]["command"]
    update_command = claude["install"]["updateCommand"]

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "claude-calls.jsonl"
    fake_claude_script = bin_dir / "claude_fake.py"
    fake_claude_script.write_text(
        "\n".join(
            [
                "import json, os, sys",
                "args = sys.argv[1:]",
                "with open(os.environ['CLAUDE_FAKE_CALLS'], 'a', encoding='utf-8') as f:",
                "    f.write(json.dumps(args) + '\\n')",
                "if args[:3] == ['plugin', 'marketplace', 'add'] and args[3:] == ['https://github.com/nowledge-co/community']:",
                "    print('marketplace already registered', file=sys.stderr)",
                "    raise SystemExit(1)",
                "if args[:3] == ['plugin', 'marketplace', 'update'] and os.environ.get('CLAUDE_FAIL_MARKETPLACE_UPDATE'):",
                "    print('marketplace update failed', file=sys.stderr)",
                "    raise SystemExit(1)",
            ]
        ),
        encoding="utf-8",
    )
    if os.name == "nt":
        fake_claude = bin_dir / "claude.cmd"
        fake_claude.write_text(
            '@echo off\r\n"%CLAUDE_FAKE_PYTHON%" "%CLAUDE_FAKE_SCRIPT%" %*\r\n',
            encoding="utf-8",
        )
    else:
        fake_claude = bin_dir / "claude"
        fake_claude.write_text(
            '#!/bin/sh\nexec "$CLAUDE_FAKE_PYTHON" "$CLAUDE_FAKE_SCRIPT" "$@"\n',
            encoding="utf-8",
        )
        fake_claude.chmod(0o755)
    env = os.environ.copy()
    env["CLAUDE_FAKE_CALLS"] = str(calls_file)
    env["CLAUDE_FAKE_PYTHON"] = sys.executable
    env["CLAUDE_FAKE_SCRIPT"] = str(fake_claude_script)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    def run_claude_command(command: str):
        shell_command = (
            ["cmd.exe", "/d", "/s", "/c", command]
            if os.name == "nt"
            else ["bash", "-c", command]
        )
        return subprocess.run(
            shell_command, env=env, text=True, capture_output=True, check=False, timeout=10
        )

    old_install = (
        "claude plugin marketplace add https://github.com/nowledge-co/community "
        "&& claude plugin install nowledge-mem@nowledge-community"
    )
    failed = run_claude_command(old_install)
    assert failed.returncode != 0
    assert "marketplace already registered" in failed.stderr
    assert [json.loads(line) for line in calls_file.read_text().splitlines()] == [
        ["plugin", "marketplace", "add", "https://github.com/nowledge-co/community"]
    ]

    installed = run_claude_command(install_command)
    assert installed.returncode == 0, installed.stderr
    updated = run_claude_command(update_command)
    assert updated.returncode == 0, updated.stderr

    calls = [json.loads(line) for line in calls_file.read_text().splitlines()]
    assert calls[1:] == [
        ["plugin", "marketplace", "add", "nowledge-co/community"],
        ["plugin", "install", "nowledge-mem@nowledge-community"],
        ["plugin", "marketplace", "update", "nowledge-community"],
        ["plugin", "update", "nowledge-mem@nowledge-community"],
    ]

    calls_file.unlink()
    env["CLAUDE_FAIL_MARKETPLACE_UPDATE"] = "1"
    failed_update = run_claude_command(update_command)
    assert failed_update.returncode != 0
    assert "marketplace update failed" in failed_update.stderr
    assert [json.loads(line) for line in calls_file.read_text().splitlines()] == [
        ["plugin", "marketplace", "update", "nowledge-community"]
    ]


def test_claude_command_guidance_package_versions_match_registry():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    by_id = {item["id"]: item for item in registry["integrations"]}
    claude_manifest = _read_json(
        COMMUNITY_ROOT / "nowledge-mem-claude-code-plugin" / ".claude-plugin" / "plugin.json"
    )
    claude_marketplace = _read_json(COMMUNITY_ROOT / ".claude-plugin" / "marketplace.json")
    claude_listing = next(
        item for item in claude_marketplace["plugins"] if item["name"] == "nowledge-mem"
    )
    assert claude_manifest["version"] == claude_listing["version"]
    assert (
        by_id["claude-code"]["version"]
        == by_id["grok"]["version"]
        == claude_manifest["version"]
    )

    agent_manifest = _read_json(COMMUNITY_ROOT / "nowledge-mem-agent-plugin" / "plugin.json")
    assert agent_manifest["version"] == by_id["agent-plugins"]["version"]
    devin_manifest = _read_json(
        COMMUNITY_ROOT / "nowledge-mem-devin-plugin" / ".devin-plugin" / "plugin.json"
    )
    assert devin_manifest["version"] == by_id["devin"]["version"]
    for integration_id, package_dir in (
        ("claude-code", "nowledge-mem-claude-code-plugin"),
        ("agent-plugins", "nowledge-mem-agent-plugin"),
        ("devin", "nowledge-mem-devin-plugin"),
        ("npx-skills", "nowledge-mem-npx-skills"),
    ):
        changelog = (COMMUNITY_ROOT / package_dir / "CHANGELOG.md").read_text()
        latest_release = next(
            line for line in changelog.splitlines() if line.startswith("## [")
        )
        assert latest_release.split("[", 1)[1].split("]", 1)[0] == by_id[integration_id]["version"]


def test_alma_plugin_static_contract_is_self_contained():
    package = _read_json(ALMA_PLUGIN / "package.json")
    manifest = _read_json(ALMA_PLUGIN / "manifest.json")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    integration = next(item for item in registry["integrations"] if item["id"] == "alma")
    assert package["version"] == manifest["version"] == integration["version"]
    assert package["main"] == manifest["main"] == "main.js"
    generated = ALMA_PLUGIN / "generated" / "plugin-core"
    core_manifest = _read_json(generated / "manifest.json")
    assert core_manifest["core"]["version"] == "0.2.1"
    assert _read_json(generated / "package.json")["type"] == "module"
    for name in core_manifest["files"]:
        assert (generated / name).is_file()
    for name in ["session-delta.js", "thread-sync-timeout.js"]:
        source = (ALMA_PLUGIN / name).read_text(encoding="utf-8")
        assert '"./generated/plugin-core/index.js"' in source
        assert "../../shared/" not in source
    guide = (ALMA_PLUGIN / "CLAUDE.md").read_text(encoding="utf-8")
    assert "cp -R skills generated " in guide


def test_deepseek_harness_plugin_static_contract_is_self_contained():
    pkg = _read_json(DEEPSEEK_HARNESS_PLUGIN / "package.json")
    patch = (DEEPSEEK_HARNESS_PLUGIN / "cordis.patch.yml").read_text(encoding="utf-8")
    source = (DEEPSEEK_HARNESS_PLUGIN / "src" / "index.js").read_text(encoding="utf-8")
    thread_import = (DEEPSEEK_HARNESS_PLUGIN / "src" / "thread-import.js").read_text(
        encoding="utf-8"
    )
    session_capture = (DEEPSEEK_HARNESS_PLUGIN / "src" / "session-capture.js").read_text(
        encoding="utf-8"
    )
    session_events = (DEEPSEEK_HARNESS_PLUGIN / "src" / "session-events.js").read_text(
        encoding="utf-8"
    )
    sandbox_retry = (DEEPSEEK_HARNESS_PLUGIN / "src" / "sandbox-retry.js").read_text(
        encoding="utf-8"
    )
    readme = (DEEPSEEK_HARNESS_PLUGIN / "README.md").read_text(encoding="utf-8")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    dsh_registry = next(
        item for item in registry["integrations"] if item.get("id") == "deepseek-harness"
    )

    assert pkg["name"] == "nowledge-mem-deepseek-harness"
    assert pkg["type"] == "module"
    assert pkg["main"] == "src/index.js"
    assert pkg["dsh"]["bundle"]["patch"] == "./cordis.patch.yml"
    assert "dsh-plugin" in pkg["keywords"]
    for peer_name in pkg["peerDependencies"]:
        assert pkg["peerDependenciesMeta"][peer_name]["optional"] is True
        if peer_name != "@deepseek-ai/cordis":
            assert "0.2.1-rc.2" in pkg["peerDependencies"][peer_name]
            assert "0.3.0-rc.3" in pkg["peerDependencies"][peer_name]
            assert "0.3.0-rc.4" in pkg["peerDependencies"][peer_name].split(" || ")
            assert "0.3.0-rc.5" in pkg["peerDependencies"][peer_name].split(" || ")
    assert dsh_registry["directory"] == "nowledge-mem-deepseek-harness-plugin"
    assert dsh_registry["externalRepo"] == "https://github.com/nowledge-co/nowledge-mem-deepseek-harness"
    assert dsh_registry["version"] == pkg["version"]
    assert dsh_registry["transport"] == "dsh-bundle+mcp+cli"
    assert dsh_registry["install"]["command"] == "dsh plugin --profile web add github:nowledge-co/nowledge-mem-deepseek-harness"
    assert pkg["repository"]["url"] == "https://github.com/nowledge-co/nowledge-mem-deepseek-harness.git"

    assert "id: nowledge-mem" in patch
    assert "name: nowledge-mem-deepseek-harness" in patch
    assert "id: nowledge-mem-mcp" in patch
    assert "name: '@deepseek-ai/dsh-mcp-client'" in patch
    assert "serverName: 'nowledge_mem'" in patch
    assert "command: 'nmem', args: ['mcp']" in patch
    assert "'X-Nowledge-Tool-Schema-Profile': 'slim'" in patch
    assert "Object.fromEntries(Object.entries" in patch
    assert "typeof value === 'string' && value.length > 0" in patch
    assert "'X-NMEM-Agent-ID': process.env.NMEM_AGENT_ID" in patch
    assert "sessionThreadTitle(" in session_capture
    assert "cursor?.title" in source
    assert source.count("buildThreadImportArgs({") == 2
    assert "snapshotEvents()" in session_events
    assert "Array.isArray(session?.events)" in session_events
    assert "payload.title" in thread_import
    assert "expectedMessageCount === undefined" in thread_import
    assert "isHumanInput(message)" in thread_import

    assert "export const inject = ['agents', 'sessions', 'shell']" in source
    assert "ctx.on('agent/pre-step'" in source
    assert "ctx.on('session/event'" in source
    assert "event?.type === 'turn/end'" in source
    assert "SANDBOX_UNAVAILABLE" in sandbox_retry
    assert "isSandboxUnavailableError" in source
    assert "runShellWithHostSandboxRetry(" in source
    assert "allowDangerFullAccessRetry: config.allowDangerFullAccessRetry ?? false" in source
    assert "host did not grant danger-full-access; skipping retry" in sandbox_retry
    assert "danger-full-access retry is not enabled; skipping retry" in sandbox_retry
    assert "memory context injection failed; keeping available context" in source
    assert "bridgeStartupHint(process.env, resolved.cliPath)" in source
    assert "turn-end transcript import failed" in source
    assert "'--json', 'context', '--source-app', config.sourceApp" in source
    assert "'--json', 'm', 'search', '-n', String(config.recallLimit), '--', query" in source
    assert "NMEM_IMPORT_ORIGIN" in source
    assert "--source" in source and "deepseek-harness" in source
    assert "transcriptMessage(event)" in session_capture
    transcript = (DEEPSEEK_HARNESS_PLUGIN / "src" / "transcript.js").read_text(encoding="utf-8")
    assert "message?.source?.kind === 'user'" in transcript
    assert "block?.type === 'tool-call'" in transcript
    assert "block?.type === 'text'" in transcript
    assert "dsh plugin --profile web add github:nowledge-co/nowledge-mem-deepseek-harness" in readme
    assert "nowledge-co/nowledge-mem-deepseek-harness" in readme
    assert "dsh-plugin" in readme


def test_opencode_plugin_static_contract_is_self_contained():
    pkg = _read_json(OPENCODE_PLUGIN / "package.json")
    source = (OPENCODE_PLUGIN / "src" / "index.ts").read_text(encoding="utf-8")
    readme = (OPENCODE_PLUGIN / "README.md").read_text(encoding="utf-8")
    changelog = (OPENCODE_PLUGIN / "CHANGELOG.md").read_text(encoding="utf-8")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    opencode_registry = next(
        item for item in registry["integrations"] if item.get("id") == "opencode"
    )

    expected_tools = [
        "nowledge_mem_context_bundle",
        "nowledge_mem_working_memory",
        "nowledge_mem_search",
        "nowledge_mem_save",
        "nowledge_mem_update",
        "nowledge_mem_thread_search",
        "nowledge_mem_save_thread",
        "nowledge_mem_save_handoff",
        "nowledge_mem_status",
    ]

    assert pkg["name"] == "opencode-nowledge-mem"
    assert pkg["type"] == "module"
    assert pkg["main"] == "dist/index.js"
    assert "@opencode/plugin" in pkg["dependencies"]
    assert opencode_registry["directory"] == "nowledge-mem-opencode-plugin"
    assert opencode_registry["version"] == pkg["version"]
    assert opencode_registry["transport"] == "cli+http"
    assert opencode_registry["threadSave"]["method"] == "sdk-extract+event-idle"
    assert opencode_registry["autonomy"]["threads"] == "automatic-capture"
    assert opencode_registry["toolNaming"]["tools"] == expected_tools

    assert 'from "@opencode/plugin"' in source
    assert "Plugin.define" in source
    assert 'id: "nowledge-mem"' in source
    assert "async setup(ctx)" in source
    assert "ctx.tool.transform((editor)" in source
    assert "ctx.event.subscribe" in source
    assert "return () => {" in source

    for tool_name in expected_tools:
        assert f'name: "{tool_name}"' in source
        assert f"`{tool_name}`" in readme or f"| `{tool_name}` |" in readme

    assert 'nmem(withExplicitSpaceArg(["context", "--source-app", "opencode"], args))' in source
    assert '"--source", "opencode"' in source
    assert "withAmbientSpaceArg(args)" in source
    assert "withExplicitSpaceArg" in source
    assert "spaceToolProperties" in source
    assert '!next.includes("--space-id")' in source
    assert "NMEM_AGENT_ID" in source
    assert "NMEM_HOST_AGENT_ID" in source
    assert "fetchSessionMessages" in source
    assert "ctx.session.context({ sessionID }" in source
    assert "syncSessionThread" in source
    assert "idempotency_key: `opencode:live:${session.sessionID}:${delta.start}-${delta.end}" in source
    assert 'ctx.session.hook("context"' in source
    assert 'ctx.session.hook("compaction"' in source
    assert 'event.type === "session.status"' in source
    assert 'event.data?.status?.type === "idle"' in source
    assert 'event.type === "session.idle"' in source
    assert 'event.system.push({ type: "text", text: BEHAVIORAL_GUIDANCE })' in source
    assert "directoryFromEvent(event)" in source

    assert '"plugins": ["opencode-nowledge-mem"]' in readme
    assert '"plugin": ["opencode-nowledge-mem@0.3.10"]' in readme
    assert "nmem t sync --from opencode --all-projects --apply" in readme
    assert "OpenCode integration guide" in readme
    assert "Explicit tool arguments override" in readme
    assert "compaction hook now injects" in changelog


def test_opencode_thread_sync_timeout_contract():
    pkg = _read_json(OPENCODE_PLUGIN / "package.json")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    opencode_registry = next(
        item for item in registry["integrations"] if item.get("id") == "opencode"
    )
    source = (OPENCODE_PLUGIN / "src" / "index.ts").read_text(encoding="utf-8")
    timeout_source = (OPENCODE_PLUGIN / "src" / "thread-sync-timeout.ts").read_text(
        encoding="utf-8"
    )
    readme = (OPENCODE_PLUGIN / "README.md").read_text(encoding="utf-8")
    changelog = (OPENCODE_PLUGIN / "CHANGELOG.md").read_text(encoding="utf-8")

    assert opencode_registry["version"] == pkg["version"]
    assert 'from "./generated/plugin-core/index.js"' in timeout_source
    assert "resolveThreadSyncTimeoutMs(process.env.NMEM_SYNC_TIMEOUT_MS)" in source
    assert source.count("timeoutMs: THREAD_SYNC_TIMEOUT_MS") == 2
    assert "timeoutMs: 10_000" not in source
    assert "NMEM_SYNC_TIMEOUT_MS" in readme
    assert "later lifecycle sync safely reconciles" in readme
    assert "## [0.3.9] - 2026-08-19" in changelog


def test_amp_plugin_static_contract_is_self_contained():
    pkg = _read_json(AMP_PLUGIN / "package.json")
    index_source = (AMP_PLUGIN / "src" / "index.ts").read_text(encoding="utf-8")
    tools_source = (AMP_PLUGIN / "src" / "tools.ts").read_text(encoding="utf-8")
    readme = (AMP_PLUGIN / "README.md").read_text(encoding="utf-8")
    skill = (AMP_PLUGIN / "skills" / "nowledge-mem" / "SKILL.md").read_text(encoding="utf-8")
    install_sh = (AMP_PLUGIN / "scripts" / "install.sh").read_text(encoding="utf-8")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    amp_registry = next(
        item for item in registry["integrations"] if item.get("id") == "amp"
    )

    expected_tools = [
        "nowledge_mem_context_bundle",
        "nowledge_mem_working_memory",
        "nowledge_mem_search",
        "nowledge_mem_save",
        "nowledge_mem_update",
        "nowledge_mem_thread_search",
        "nowledge_mem_save_thread",
        "nowledge_mem_save_handoff",
        "nowledge_mem_graph_expand",
        "nowledge_mem_status",
    ]
    expected_commands = [
        "nowledge-mem:status",
        "nowledge-mem:save-thread",
        "nowledge-mem:search",
    ]

    # Package manifest and registry entry agree on the basics.
    assert pkg["name"] == "amp-nowledge-mem"
    assert pkg["type"] == "module"
    assert pkg["main"] == "src/index.ts"
    assert "@ampcode/plugin" in pkg["peerDependencies"]
    assert amp_registry["directory"] == "nowledge-mem-amp-plugin"
    assert amp_registry["version"] == pkg["version"]
    assert amp_registry["transport"] == "cli+http"
    assert amp_registry["capabilities"]["graphExploration"] is True
    assert amp_registry["threadSave"]["method"] == "sdk-extract+agent-end"
    assert amp_registry["autonomy"]["threads"] == "automatic-capture"
    assert amp_registry["install"]["command"] == "bash nowledge-mem-amp-plugin/scripts/install.sh"
    assert amp_registry["install"]["updateCommand"] == "bash nowledge-mem-amp-plugin/scripts/install.sh"
    assert amp_registry["toolNaming"]["tools"] == expected_tools
    assert [c["name"] for c in amp_registry["slashCommands"]] == expected_commands

    # The connector uses Amp's agent.end event for capture and onDispose for cleanup.
    assert 'amp.on("agent.end"' in index_source
    assert 'amp.on("agent.start"' in index_source
    assert "amp.onDispose(" in index_source
    assert "syncManager.scheduleSync" in index_source
    assert "syncManager.dispose" in index_source
    assert "BootstrapManager" in index_source
    assert 'amp.on("session.start"' in index_source

    # Tools are declared as static descriptors and bound via a factory.
    assert "TOOL_DEFINITIONS" in tools_source
    assert "createToolExecutors" in tools_source
    assert "createCommandRegistrations" in index_source
    for tool_name in expected_tools:
        assert f'name: "{tool_name}"' in tools_source
        assert f"`{tool_name}`" in readme or f"| `{tool_name}` |" in readme

    # Idempotent capture uses the source-app prefixed key (lives in the sync module).
    sync_source = (AMP_PLUGIN / "src" / "sync.ts").read_text(encoding="utf-8")
    assert "idempotency_key" in sync_source
    assert ":live:${" in sync_source and "sourceApp" in sync_source

    # The CLI transport runs nmem with array argv and the HTTP transport targets Mem.
    assert '["context", "--source-app", SOURCE_APP]' in tools_source
    assert "node:child_process" in index_source
    assert "createNmemCli" in index_source
    assert "createNmemHttp" in index_source

    # Ambient identity is honored across the identity and config modules.
    identity_source = (AMP_PLUGIN / "src" / "identity.ts").read_text(encoding="utf-8")
    cli_source = (AMP_PLUGIN / "src" / "cli.ts").read_text(encoding="utf-8")
    config_source = (AMP_PLUGIN / "src" / "config.ts").read_text(encoding="utf-8")
    assert "withAmbientSpaceArg" in identity_source
    assert "withAmbientSpaceArg" in cli_source
    assert "NMEM_AGENT_ID" in config_source
    assert "NMEM_HOST_AGENT_ID" in config_source

    # The shipped Amp skill and install script exist and reference the connector.
    assert "name: nowledge-mem" in skill
    assert "nowledge_mem_context_bundle" in skill
    assert 'PLUGIN_NAME="nowledge-mem"' in install_sh
    assert "PLUGINS_DIR=" in install_sh
    assert "SKILLS_DIR=" in install_sh
    assert "cp -R" in install_sh
    assert "STAGED_PLUGIN=" in install_sh
    assert "install_staged" in install_sh
    assert 'skills/$PLUGIN_NAME/SKILL.md' in install_sh
    # The script installs an Amp-discoverable root plugin entry that re-exports
    # the bundle default, alongside the bundle dir and skill.
    assert "PLUGIN_ENTRY_DEST=" in install_sh
    assert "STAGED_ENTRY=" in install_sh
    assert "BACKUP_ENTRY=" in install_sh
    assert "ENTRY_INSTALLED=" in install_sh
    assert "BUNDLE_INSTALLED=" in install_sh
    assert "SKILL_INSTALLED=" in install_sh
    assert 'export { default } from "./nowledge-mem/src/index.ts"' in install_sh

    # No raw secrets are checked into the package.
    assert "NMEM_API_KEY" in readme
    assert '"placeholder-' not in index_source


def test_host_owned_official_integrations_keep_their_real_boundaries():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    by_id = {entry["id"]: entry for entry in registry["integrations"]}
    does_not_apply = set(registry["connect"]["doesNotApplyTo"])

    for integration_id in ("cradle", "arkloop", "opticlm"):
        entry = by_id[integration_id]
        assert entry["directory"] is None
        assert entry["externalRepo"].startswith("https://github.com/")
        assert entry["install"]["docsUrl"] == f"/docs/integrations/{integration_id}"
        assert "agentGuide" not in entry["install"]
        assert integration_id in does_not_apply

    assert by_id["cradle"]["autonomy"]["threads"] == "explicit-save"
    assert by_id["cradle"]["capabilities"]["autoCapture"] is False
    assert by_id["arkloop"]["autonomy"]["recall"] == "automatic"
    assert by_id["arkloop"]["autonomy"]["threads"] == "automatic-capture"
    assert by_id["opticlm"]["capabilities"]["workingMemory"] is False
    assert by_id["opticlm"]["capabilities"]["autoRecall"] is False


def test_claude_marketplace_lists_in_repo_plugins_by_relative_path():
    """Every Claude marketplace entry must be a relative-path string source.

    Claude Desktop's configured-marketplace sync marks any entry whose
    ``source`` is not a string (``github``, ``url``, ``git-subdir``, ...) as an
    external source and drops it from the Plugins view, so the marketplace
    clones fine but shows "No available plugins". Claude Code's own docs also
    say a plugin inside the marketplace repository should use a relative path,
    and only relative-path entries let Claude read ``plugin.json`` before
    install. Users who want a small cache can still add the marketplace with
    ``--sparse .claude-plugin nowledge-mem-claude-code-plugin``.
    """
    marketplace = _read_json(COMMUNITY_ROOT / ".claude-plugin" / "marketplace.json")
    assert marketplace["name"] == "nowledge-community"
    assert marketplace["owner"]["name"]
    assert marketplace["plugins"]

    for plugin in marketplace["plugins"]:
        source = plugin["source"]
        assert isinstance(source, str), (
            f"{plugin['name']}: Claude Desktop excludes non-string sources; "
            f"use a './<dir>' path, got {source!r}"
        )
        assert source.startswith("./"), source
        assert ".." not in Path(source).parts, source
        plugin_dir = (COMMUNITY_ROOT / source).resolve()
        assert plugin_dir.parent == COMMUNITY_ROOT.resolve(), source
        manifest = _read_json(plugin_dir / ".claude-plugin" / "plugin.json")
        assert manifest["name"] == plugin["name"]
        assert manifest["version"] == plugin["version"]

    claude_entry = next(
        plugin for plugin in marketplace["plugins"] if plugin["name"] == "nowledge-mem"
    )
    assert claude_entry["source"] == f"./{CLAUDE_PLUGIN.name}"


def test_zcode_external_marketplace_indexes_standalone_plugin():
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    by_id = {entry["id"]: entry for entry in registry["integrations"]}
    marketplace = _read_json(COMMUNITY_ROOT / ".zcode-plugin" / "marketplace.json")
    plugin = marketplace["plugins"][0]

    assert marketplace["name"] == "nowledge-community-zcode"
    assert plugin["name"] == "nowledge-mem-zcode"
    assert plugin["version"] == by_id["zcode"]["version"]
    assert plugin["repository"] == by_id["zcode"]["externalRepo"]
    assert plugin["source"] == {
        "source": "github",
        "repo": "nowledge-co/zcode-plugin",
        "ref": "main",
    }
    assert "hooks" in plugin["tags"]
    assert "commands" in plugin["tags"]


def test_save_surfaces_do_not_default_omitted_unit_type_to_fact():
    bub_pyproject = (BUB_PLUGIN / "pyproject.toml").read_text(encoding="utf-8")
    bub_client = (
        BUB_PLUGIN / "src" / "nowledge_mem_bub" / "client.py"
    ).read_text(encoding="utf-8")
    bub_tools = (
        BUB_PLUGIN / "src" / "nowledge_mem_bub" / "tools.py"
    ).read_text(encoding="utf-8")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    bub_version = next(item["version"] for item in registry["integrations"] if item["id"] == "bub")
    assert f'version = "{bub_version}"' in bub_pyproject
    assert "CREATE_NO_WINDOW" in bub_client
    assert "unit_type: str | None = Field(" in bub_tools
    assert "unit_type: str = Field(" not in bub_tools
    assert "Omit when unsure so Nowledge Mem can" in bub_tools
    assert "unit_type=param.unit_type" in bub_tools

    bench_client = (
        BENCH_PACKAGE / "src" / "nmem_bench" / "nmem" / "client.py"
    ).read_text(encoding="utf-8")
    assert "unit_type: str | None = None" in bench_client
    assert "if unit_type:\n            args.extend([\"--unit-type\", unit_type])" in bench_client


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_claude_read_hooks_keep_file_fallback_without_plugin_root(tmp_path):
    hooks = _read_json(CLAUDE_PLUGIN / "hooks" / "hooks.json")["hooks"]
    home = tmp_path / "home"
    memory_file = home / "ai-now" / "memory.md"
    memory_file.parent.mkdir(parents=True)
    memory_file.write_text("fallback briefing\n", encoding="utf-8")

    env = {
        "HOME": str(home),
        "PATH": "/bin:/usr/bin",
        "CLAUDE_PLUGIN_ROOT": "",
    }
    startup_command = hooks["SessionStart"][0]["hooks"][0]["command"]
    startup = subprocess.run(
        ["/bin/sh", "-c", startup_command],
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert startup.returncode == 0
    assert startup.stdout.strip() == "fallback briefing"

    compact_command = hooks["SessionStart"][1]["hooks"][0]["command"]
    compact = subprocess.run(
        ["/bin/sh", "-c", compact_command],
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert compact.returncode == 0
    assert "fallback briefing" in compact.stdout
    assert "Context was compacted" in compact.stdout


def test_key_plugin_credentials_stay_out_of_static_runtime_urls():
    hermes_client = (HERMES_PLUGIN / "client.py").read_text(encoding="utf-8").lower()
    openclaw_client = (OPENCLAW_PLUGIN / "src" / "client.js").read_text(encoding="utf-8").lower()
    assert "nmem_api_key=" not in hermes_client
    assert "nmem_api_key=" not in openclaw_client
    assert "Authorization" not in (CODEX_PLUGIN / ".mcp.json").read_text(encoding="utf-8")


def test_pi_sync_does_not_amplify_transport_failures_and_keeps_latest_payload(tmp_path: Path):
    if shutil.which("bun") is None:
        pytest.skip("Pi extension concurrency smoke requires bun on PATH")

    fake_script = tmp_path / "nmem_fake.py"
    fake_script.write_text(
        "import json, sys\n"
        "print(json.dumps({'binding': None} if 'resume-bootstrap' in sys.argv "
        "else {'rendered_markdown': 'Isolated Pi concurrency fixture'}))\n",
        encoding="utf-8",
    )
    fake_cli = tmp_path / ("nmem.cmd" if os.name == "nt" else "nmem")
    fake_cli.write_text(
        f'@"{sys.executable}" "{fake_script}" %*\r\n' if os.name == "nt"
        else f'#!/bin/sh\nexec "{sys.executable}" "{fake_script}" "$@"\n',
        encoding="utf-8",
    )
    fake_cli.chmod(0o755)

    script = dedent(
        """
        import http from "node:http";

        delete process.env.NMEM_PLUGIN_DEBUG;
        const warnings = [];
        console.warn = (...args) => warnings.push(args.map(String).join(" "));

        const { default: nowledgeMemPi } = await import(process.env.PI_EXTENSION_URL);
        const calls = [];
        const reportedBoundaries = [];
        let latestAppendCompleted = false;
        let resolveCreateSeen;
        const createSeen = new Promise((resolve) => { resolveCreateSeen = resolve; });
        const server = http.createServer((req, res) => {
          let raw = "";
          req.on("data", (chunk) => raw += chunk);
          req.on("end", () => {
            const body = raw ? JSON.parse(raw) : {};
            // #13281 boundary-only appends are counted apart from transcript writes.
            if (body.capture_boundary !== undefined && body.messages?.length === 0) {
              reportedBoundaries.push({ url: req.url, boundary: body.capture_boundary });
              res.setHeader("content-type", "application/json");
              res.end(JSON.stringify({ success: true, messages_added: 0, total_messages: 0 }));
              return;
            }
            calls.push({ url: req.url, body });
            if (body.thread_id === "pi-transport-failure") {
              req.socket.destroy();
              return;
            }
            res.setHeader("content-type", "application/json");
            if (body.thread_id === "pi-existing-thread") {
              res.statusCode = 409;
              res.end(JSON.stringify({ detail: "thread already exists" }));
              return;
            }
            if (req.url === "/threads") {
              if (body.thread_id === "pi-latest-payload") resolveCreateSeen();
              setTimeout(() => res.end(JSON.stringify({ thread: {
                thread_id: body.thread_id, message_count: body.messages.length,
              } })), 100);
              return;
            }
            if (req.url?.includes("pi-latest-payload")) {
              setTimeout(() => {
                latestAppendCompleted = true;
                res.end(JSON.stringify({ success: true, messages_added: body.messages.length,
                  total_messages: 4, append_mode: "checkpointed" }));
              }, 100);
              return;
            }
            res.end(JSON.stringify({ success: true, messages_added: body.messages.length,
              total_messages: body.messages.length }));
          });
        });
        await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
        const { port } = server.address();
        process.env.NMEM_API_URL = `http://127.0.0.1:${port}`;

        const handlers = new Map();
        nowledgeMemPi({ on(event, handler) { handlers.set(event, handler); } });
        const entriesFor = (prefix) => [
          {
            id: `${prefix}-u1`,
            type: "message",
            timestamp: "2026-07-22T10:00:00Z",
            message: { role: "user", content: `${prefix} user one` },
          },
          {
            id: `${prefix}-a1`,
            type: "message",
            timestamp: "2026-07-22T10:00:01Z",
            message: { role: "assistant", content: `${prefix} assistant one` },
          },
        ];
        const contextFor = (id, entries) => ({
          hasUI: true,
          sessionManager: {
            getEntries: () => entries,
            getBranch: () => entries,
            getSessionId: () => id,
            getSessionName: () => id,
            getCwd: () => "/tmp/pi-sync-contract",
            getSessionFile: () => `/tmp/pi-sync-contract/${id}.jsonl`,
          },
        });

        const failedEntries = entriesFor("failed");
        const failedContext = contextFor("transport-failure", failedEntries);
        await handlers.get("session_start")?.({}, failedContext);
        await handlers.get("session_before_compact")?.(
          { type: "session_before_compact" },
          failedContext,
        );

        const existingEntries = entriesFor("existing");
        const existingContext = contextFor("existing-thread", existingEntries);
        await handlers.get("session_start")?.({}, existingContext);
        await handlers.get("session_before_compact")?.(
          { type: "session_before_compact" },
          existingContext,
        );

        const latestEntries = entriesFor("latest");
        const latestContext = contextFor("latest-payload", latestEntries);
        await handlers.get("session_start")?.({}, latestContext);
        const first = handlers.get("session_before_compact")?.(
          { type: "session_before_compact" },
          latestContext,
        );
        await createSeen;
        latestEntries.push(
          {
            id: "latest-u2",
            type: "message",
            timestamp: "2026-07-22T10:00:02Z",
            message: { role: "user", content: "latest user two" },
          },
          {
            id: "latest-a2",
            type: "message",
            timestamp: "2026-07-22T10:00:03Z",
            message: { role: "assistant", content: "latest assistant two" },
          },
        );
        let secondResolvedAfterAppend = false;
        const second = handlers.get("session_before_compact")?.(
          { type: "session_before_compact" },
          latestContext,
        ).then(() => {
          secondResolvedAfterAppend = latestAppendCompleted;
        });
        await Promise.all([first, second]);

        const boundaryEntries = entriesFor("boundary");
        const boundaryContext = contextFor("boundary", boundaryEntries);
        await handlers.get("session_start")?.({}, boundaryContext);
        await handlers.get("agent_end")?.({ type: "agent_end" }, boundaryContext);
        await handlers.get("session_shutdown")?.(
          { type: "session_shutdown", reason: "quit" },
          boundaryContext,
        );
        await new Promise((resolve) => setTimeout(resolve, 850));
        await new Promise((resolve) => server.close(resolve));

        const failedCalls = calls.filter((call) =>
          call.body.thread_id === "pi-transport-failure" ||
          call.url?.includes("pi-transport-failure")
        );
        if (failedCalls.length !== 1 || failedCalls[0].url !== "/threads") {
          throw new Error(`transport failure was amplified: ${JSON.stringify(failedCalls)}`);
        }
        const existingCalls = calls.filter((call) =>
          call.body.thread_id === "pi-existing-thread" ||
          call.url?.includes("pi-existing-thread")
        );
        if (existingCalls.length !== 2 || existingCalls[1].body.messages.length !== 2) {
          throw new Error(`existing thread did not append: ${JSON.stringify(existingCalls)}`);
        }
        const latestCalls = calls.filter((call) =>
          call.body.thread_id === "pi-latest-payload" ||
          call.url?.includes("pi-latest-payload")
        );
        if (latestCalls.length !== 2) {
          throw new Error(`expected create plus latest append: ${JSON.stringify(latestCalls)}`);
        }
        if (latestCalls[0].body.messages.length !== 2) {
          throw new Error(`initial payload changed: ${JSON.stringify(latestCalls[0])}`);
        }
        if (latestCalls[1].body.messages.length !== 2 ||
            latestCalls[1].body.messages[0].content !== "latest user two" ||
            latestCalls[1].body.messages[1].content !== "latest assistant two" ||
            latestCalls[1].body.expected_message_count !== 2) {
          throw new Error(`latest payload was dropped: ${JSON.stringify(latestCalls[1])}`);
        }
        if (!secondResolvedAfterAppend) {
          throw new Error("concurrent lifecycle flush returned before the latest payload completed");
        }
        const boundaryCalls = calls.filter((call) =>
          call.body.thread_id === "pi-boundary" || call.url?.includes("pi-boundary")
        );
        if (boundaryCalls.length !== 1) {
          throw new Error(`session boundary duplicated sync: ${JSON.stringify(boundaryCalls)}`);
        }
        // A failed write reports no boundary; each lifecycle flush reports one
        // after its own write, coalesced flushes report it once.
        const expectedBoundaries = [
          { url: "/threads/pi-existing-thread/append", boundary: "pre_compact" },
          { url: "/threads/pi-latest-payload/append", boundary: "pre_compact" },
          { url: "/threads/pi-boundary/append", boundary: "session_end" },
        ];
        if (JSON.stringify(reportedBoundaries) !== JSON.stringify(expectedBoundaries)) {
          throw new Error(`unexpected boundaries: ${JSON.stringify(reportedBoundaries)}`);
        }
        if (warnings.length !== 0) {
          throw new Error(`interactive diagnostics leaked to stderr: ${JSON.stringify(warnings)}`);
        }
        console.log(JSON.stringify({ ok: true, calls: calls.length }));
        """
    )
    env = os.environ.copy()
    env["PI_EXTENSION_URL"] = (PI_PLUGIN / "extensions" / "nowledge-mem.ts").resolve().as_uri()
    env["NMEM_CLI_PATH"] = str(fake_cli)
    env["NMEM_CLI_CONFIG_DIR"] = str(tmp_path / "nmem-config")
    env["NMEM_API_KEY"] = "isolated-test-key"
    env["NMEM_PLUGIN_SOURCE_APP"] = "pi"
    result = _run(["bun", "--eval", script], env=env, timeout=30)
    assert '"ok":true' in result.stdout.replace(" ", "")


def test_pi_thread_sync_timeout_contract():
    pi_pkg = _read_json(PI_PLUGIN / "package.json")
    registry = _read_json(COMMUNITY_ROOT / "integrations.json")
    pi_registry = next(
        item for item in registry["integrations"] if item.get("id") == "pi"
    )
    extension = (PI_PLUGIN / "extensions" / "nowledge-mem.ts").read_text(encoding="utf-8")
    readme = (PI_PLUGIN / "README.md").read_text(encoding="utf-8")
    changelog = (PI_PLUGIN / "CHANGELOG.md").read_text(encoding="utf-8")

    assert f"## [{pi_pkg['version']}]" in changelog
    assert pi_registry["version"] == pi_pkg["version"]
    assert 'from "./generated/plugin-core/index.js"' in extension
    assert "resolveThreadSyncTimeoutMs(process.env.NMEM_SYNC_TIMEOUT_MS)" in extension
    assert "shouldTryRemoteApiFallback(response.status)" in extension
    assert "NMEM_SYNC_TIMEOUT_MS" in readme
    assert "next lifecycle sync safely reconciles" in readme
    assert "## [0.8.7] - 2026-08-18" in changelog


@pytest.mark.skipif(_skip_live_host("pi"), reason="Pi live E2E not requested")
def test_pi_live_package_install_and_extension_smoke(tmp_path: Path):
    _require_live_host("pi")
    if shutil.which("bun") is None:
        raise AssertionError("Pi extension smoke requires bun on PATH")

    agent_dir = tmp_path / "pi-agent"
    env = os.environ.copy()
    env["PI_CODING_AGENT_DIR"] = str(agent_dir)
    _run(["pi", "install", str(PI_PLUGIN), "--no-approve"], env=env, timeout=60)
    listing = _run(["pi", "list", "--no-approve"], env=env, timeout=30)
    assert str(PI_PLUGIN) in listing.stdout

    # Fake `nmem` CLI so the runtime smoke exercises startup Context Bundle
    # injection without depending on the real Nowledge Mem server. The fake
    # records every argv it receives to a JSONL file and returns a Context
    # Bundle payload for `context --source-app pi`.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    record_path = tmp_path / "nmem-calls.jsonl"
    python = sys.executable
    fake_script = bin_dir / "nmem_fake.py"
    fake_script.write_text(
        dedent(
            '''
            import json
            import os
            import sys

            args = sys.argv[1:]
            record_path = os.environ.get("NMEM_FAKE_RECORD")
            if record_path:
                with open(record_path, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(args) + "\\n")
            if "context" in args:
                payload = {
                    "rendered_markdown": "# Pi smoke Context Bundle\\n\\nInjected by fake nmem.",
                    "content": "# Pi smoke Context Bundle fallback",
                }
            elif "wm" in args:
                payload = {"exists": True, "content": "# Working Memory fallback"}
            else:
                payload = {}
            sys.stdout.write(json.dumps(payload))
            '''
        ),
        encoding="utf-8",
    )
    (bin_dir / "nmem").write_text(
        f'#!/bin/sh\nexec "{python}" "$(dirname "$0")/nmem_fake.py" "$@"\n',
        encoding="utf-8",
    )
    (bin_dir / "nmem.cmd").write_text(
        f'@echo off\r\n"{python}" "%~dp0nmem_fake.py" %*\r\n',
        encoding="utf-8",
    )
    (bin_dir / "nmem").chmod(0o755)

    script = dedent(
        """
        import http from "node:http";

        const { default: nowledgeMemPi } = await import(process.env.PI_EXTENSION_URL);
        const calls = [];
        const server = http.createServer((req, res) => {
          let raw = "";
          req.on("data", (chunk) => raw += chunk);
          req.on("end", () => {
            calls.push({
              method: req.method,
              url: req.url,
              body: raw ? JSON.parse(raw) : {},
            });
            res.setHeader("content-type", "application/json");
            res.end(JSON.stringify({ ok: true }));
          });
        });
        await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
        const { port } = server.address();
        process.env.NMEM_API_URL = `http://127.0.0.1:${port}`;
        process.env.NMEM_SPACE = "pi-smoke-space";
        process.env.NMEM_AGENT_ID = "PiSmokeAgent";
        process.env.NMEM_HOST_AGENT_ID = "raft:PiSmokeAgent";

        const handlers = new Map();
        nowledgeMemPi({ on(event, handler) { handlers.set(event, handler); } });
        const entries = [
          {
            id: "u1",
            type: "message",
            timestamp: "2026-06-10T00:00:00Z",
            message: { role: "user", content: "nmem-pi-smoke user" },
          },
          {
            id: "c1",
            type: "message",
            timestamp: "2026-06-10T00:00:01Z",
            message: { role: "custom", content: "context bundle should not sync" },
          },
          {
            id: "a1",
            type: "message",
            timestamp: "2026-06-10T00:00:02Z",
            message: { role: "assistant", content: "nmem-pi-smoke assistant" },
          },
        ];
        const manager = {
          getBranch: () => entries,
          getSessionId: () => "Smoke Session/One",
          getSessionName: () => "Pi Smoke Thread",
          getCwd: () => "/tmp/pi-smoke",
          getSessionFile: () => "/tmp/pi-smoke/session.jsonl",
        };
        let stale = false;
        const ctx = {
          get sessionManager() {
            if (stale) throw new Error("stale ctx accessed after scheduled agent_end");
            return manager;
          },
        };

        // Startup context injection: session_start loads the Context Bundle via
        // the fake nmem, then before_agent_start appends it to the system prompt.
        await handlers.get("session_start")?.({ type: "session_start" }, ctx);
        const injection = await handlers.get("before_agent_start")?.(
          { systemPrompt: "Original pi smoke system prompt." },
          ctx,
        );
        if (!injection || typeof injection !== "object") {
          throw new Error("before_agent_start returned no value");
        }
        if (typeof injection.systemPrompt !== "string") {
          throw new Error("before_agent_start missing systemPrompt");
        }
        if (!injection.systemPrompt.includes("Original pi smoke system prompt.")) {
          throw new Error("original system prompt not preserved");
        }
        if (!injection.systemPrompt.includes("Pi smoke Context Bundle")) {
          throw new Error("Context Bundle not injected into systemPrompt");
        }
        if (!injection.systemPrompt.includes("## Nowledge Mem")) {
          throw new Error("behavioral guidance not injected");
        }
        if ("message" in injection) {
          throw new Error("before_agent_start returned a message property");
        }
        const noKeyInjection = await handlers.get("before_agent_start")?.(
          { systemPrompt: "No key pi smoke system prompt." },
          { sessionManager: {} },
        );
        if (!noKeyInjection?.systemPrompt?.includes("Pi smoke Context Bundle")) {
          throw new Error("Context Bundle not injected when session key is unavailable");
        }

        await handlers.get("agent_end")?.({ type: "agent_end" }, ctx);
        stale = true;
        await new Promise((resolve) => setTimeout(resolve, 1100));
        await handlers.get("session_before_switch")?.(
          { type: "session_before_switch", reason: "new" },
          { sessionManager: manager },
        );
        await new Promise((resolve) => setTimeout(resolve, 100));
        server.close();

        if (calls.length !== 2) throw new Error(`expected 2 calls, got ${calls.length}`);
        const [create, append] = calls;
        if (create.url !== "/threads") throw new Error(`bad create url ${create.url}`);
        if (!append.url.includes("/threads/pi-smoke-session-one/append")) {
          throw new Error(`bad append url ${append.url}`);
        }
        if (create.body.source !== "pi") throw new Error("missing pi source");
        if (create.body.space_id !== "pi-smoke-space" || append.body.space_id !== "pi-smoke-space") {
          throw new Error("space not propagated");
        }
        if (create.body.metadata.agent_id !== "PiSmokeAgent") throw new Error("agent_id missing");
        if (create.body.metadata.host_agent_id !== "raft:PiSmokeAgent") {
          throw new Error("host_agent_id missing");
        }
        if (create.body.messages.length !== 2) {
          throw new Error(`custom message leaked or messages missing: ${create.body.messages.length}`);
        }
        if (!create.body.messages.every((msg) => msg.metadata?.source_app === "pi")) {
          throw new Error("message source_app missing");
        }
        if (append.body.deduplicate !== true) throw new Error("append deduplicate missing");
        console.log(JSON.stringify({ ok: true, calls: calls.length }));
        """
    )
    smoke_env = env.copy()
    smoke_env["PI_EXTENSION_URL"] = (PI_PLUGIN / "extensions" / "nowledge-mem.ts").resolve().as_uri()
    smoke_env["PATH"] = str(bin_dir) + os.pathsep + smoke_env.get("PATH", "")
    smoke_env["NMEM_FAKE_RECORD"] = str(record_path)
    result = _run(["bun", "--eval", script], env=smoke_env, timeout=30)
    assert '"ok":true' in result.stdout.replace(" ", "")

    # The fake nmem recorded every argv it received. Confirm the startup
    # context read used the Context Bundle command with the ambient flags.
    recorded = []
    if record_path.exists():
        for line in record_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                recorded.append(json.loads(line))
    context_calls = [c for c in recorded if "context" in c and "--source-app" in c]
    assert context_calls, f"no context call recorded: {recorded}"
    context_call = context_calls[0]
    assert "pi" in context_call, f"context call missing --source-app pi: {context_call}"
    assert "--space" in context_call, f"context call missing --space: {context_call}"
    assert "pi-smoke-space" in context_call, f"context call missing space value: {context_call}"
    assert "--agent-id" in context_call, f"context call missing --agent-id: {context_call}"
    assert "PiSmokeAgent" in context_call, f"context call missing agent id value: {context_call}"
    assert "--host-agent-id" in context_call, f"context call missing --host-agent-id: {context_call}"
    assert "raft:PiSmokeAgent" in context_call, f"context call missing host agent id value: {context_call}"


@pytest.mark.skipif(_skip_live_host("claude"), reason="Claude live E2E not requested")
def test_claude_code_live_thread_capture(e2e_context: E2EContext, tmp_path: Path):
    _require_live_host("claude")
    workspace = tmp_path / e2e_context.space
    workspace.mkdir()
    _run(["git", "init", "-q"], cwd=workspace, env=e2e_context.env, timeout=30)

    session_id = str(uuid.uuid4())
    prompt = f"Reply with exactly: done {e2e_context.marker}"
    command = [
        "claude",
        "-p",
        prompt,
        "--plugin-dir",
        str(CLAUDE_PLUGIN),
        "--session-id",
        session_id,
        "--output-format",
        "stream-json",
        "--include-hook-events",
        "--verbose",
        "--permission-mode",
        "dontAsk",
        "--max-budget-usd",
        os.environ.get("NMEM_E2E_CLAUDE_MAX_BUDGET_USD", "0.05"),
    ]
    if os.environ.get("NMEM_E2E_CLAUDE_MODEL"):
        command.extend(["--model", os.environ["NMEM_E2E_CLAUDE_MODEL"]])

    result = subprocess.run(
        command,
        cwd=str(workspace),
        env=e2e_context.env,
        text=True,
        capture_output=True,
        timeout=180,
    )
    combined = result.stdout + result.stderr
    if result.returncode != 0 and not (
        e2e_context.marker in combined and "error_max_budget_usd" in combined
    ):
        raise AssertionError(
            "command failed\n"
            f"cmd: {' '.join(command)}\n"
            f"exit: {result.returncode}\n"
            f"stdout:\n{result.stdout[-4000:]}\n"
            f"stderr:\n{result.stderr[-4000:]}"
        )
    assert e2e_context.marker in result.stdout

    # Claude --print gives us deterministic CI-friendly transcript generation,
    # but it does not reliably emit the interactive Stop lifecycle event. Invoke
    # the same save script with Claude's hook payload shape against the real
    # session transcript, with NMEM_SPACE removed so Git cwd resolution is tested.
    hook_env = e2e_context.env.copy()
    hook_env.pop("NMEM_SPACE", None)
    hook_env.pop("NMEM_SPACE_ID", None)
    hook_payload = json.dumps({"session_id": session_id, "cwd": str(workspace)})
    hook_result = subprocess.run(
        [
            "python3",
            str(CLAUDE_PLUGIN / "scripts" / "nmem-hook-save.py"),
            "--event",
            "stop",
        ],
        cwd=str(workspace),
        env=hook_env,
        input=hook_payload,
        text=True,
        capture_output=True,
        timeout=45,
    )
    if hook_result.returncode != 0:
        raise AssertionError(
            "Claude hook save command failed\n"
            f"exit: {hook_result.returncode}\n"
            f"stdout:\n{hook_result.stdout[-4000:]}\n"
            f"stderr:\n{hook_result.stderr[-4000:]}"
        )

    _poll_thread(
        marker=e2e_context.marker,
        source="claude-code",
        space=e2e_context.space,
        env=e2e_context.env,
    )


@pytest.mark.skipif(_skip_live_host("codex"), reason="Codex live E2E not requested")
def test_codex_live_stop_hook_thread_capture(e2e_context: E2EContext, tmp_path: Path):
    _require_live_host("codex")
    workspace = tmp_path / "codex-workspace"
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    source_codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
    for name in ("auth.json", "installation_id", "version.json"):
        source_file = source_codex_home / name
        if source_file.exists():
            shutil.copy2(source_file, codex_home / name)
    codex_env = e2e_context.env.copy()
    codex_env["CODEX_HOME"] = str(codex_home)
    legacy_plugin_hooks = _codex_requires_legacy_plugin_hooks(codex_env)

    (workspace / ".agents" / "plugins").mkdir(parents=True)
    shutil.copytree(
        CODEX_PLUGIN,
        workspace / ".agents" / "nowledge-mem",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (workspace / ".agents" / "plugins" / "marketplace.json").write_text(
        json.dumps(
            {
                "name": "local",
                "plugins": [
                    {
                        "name": "nowledge-mem",
                        "source": {"source": "local", "path": "./.agents/nowledge-mem"},
                        "policy": {
                            "installation": "AVAILABLE",
                            "authentication": "ON_INSTALL",
                        },
                        "category": "Productivity",
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (workspace / "AGENTS.md").write_text(
        "Use the Nowledge Mem plugin when the user asks to recall memory. Do not manually save this test thread.\n",
        encoding="utf-8",
    )
    _run(
        ["codex", "plugin", "marketplace", "add", str(workspace), "--json"],
        env=codex_env,
        timeout=30,
    )
    install_result = _run(
        ["codex", "plugin", "add", "nowledge-mem@local", "--json"],
        env=codex_env,
        timeout=30,
    )
    installed_plugin = Path(json.loads(install_result.stdout)["installedPath"])
    expected_version = _read_json(CODEX_PLUGIN / ".codex-plugin" / "plugin.json")["version"]
    assert installed_plugin.name == expected_version
    _run(
        ["python3", str(installed_plugin / "scripts" / "install_hooks.py")],
        env=codex_env,
        timeout=30,
    )
    codex_config = (codex_home / "config.toml").read_text(encoding="utf-8")
    assert "hooks = true" in codex_config
    if legacy_plugin_hooks:
        assert "plugin_hooks = true" in codex_config
    else:
        assert "plugin_hooks = true" not in codex_config
    assert "nowledge-mem@nowledge-community:hooks/hooks.json:stop:0:0" not in codex_config
    assert "nowledge-mem@local:hooks/hooks.json:stop:0:0" in codex_config

    prompt = (
        f"This is a Nowledge Mem integration test marker {e2e_context.marker}. "
        "Do not call any Nowledge Mem save-thread skill or nmem command. "
        f"Just reply exactly: done {e2e_context.marker}"
    )
    command = [
        "codex",
        "--dangerously-bypass-hook-trust",
        "exec",
        "-C",
        str(workspace),
        "--skip-git-repo-check",
        "--json",
        "--enable",
        "plugins",
        "--enable",
        "hooks",
        "-c",
        'plugins."nowledge-mem@local".enabled=true',
    ]
    if legacy_plugin_hooks:
        config_index = command.index("-c")
        command[config_index:config_index] = ["--enable", "plugin_hooks"]
    if os.environ.get("NMEM_E2E_CODEX_MODEL"):
        command.extend(["--model", os.environ["NMEM_E2E_CODEX_MODEL"]])
    command.append(prompt)

    result = _run(command, env=codex_env, timeout=240)
    assert e2e_context.marker in result.stdout
    transcript = _latest_codex_transcript(codex_home)
    transcript_text = transcript.read_text(encoding="utf-8", errors="replace")
    assert "Nowledge Mem routing" in transcript_text
    assert "Codex local Memory is only a local hint" in transcript_text
    try:
        _poll_thread(
            marker=e2e_context.marker,
            source="codex",
            space=e2e_context.space,
            env=e2e_context.env,
            timeout_seconds=12,
        )
        return
    except AssertionError as automatic_error:
        # Current Codex app-server/exec builds can expose plugin hooks without
        # firing Stop hooks in this non-interactive harness. Keep the live test
        # valuable by replaying the exact hook payload against the real
        # transcript Codex just wrote, which verifies the package setup,
        # nmem/API path, parser, and dedupe guard.
        transcript = _latest_codex_transcript(codex_home)
        meta = _codex_transcript_meta(transcript)
        hook_payload = json.dumps(
            {
                "session_id": meta.get("id"),
                "cwd": str(workspace),
                "transcript_path": str(transcript),
                "hook_event_name": "Stop",
            }
        )
        hook_result = subprocess.run(
            ["python3", str(codex_home / "hooks" / "nowledge-mem-stop-save.py"), "--event", "stop"],
            cwd=str(workspace),
            env=codex_env,
            input=hook_payload,
            text=True,
            capture_output=True,
            timeout=45,
        )
        if hook_result.returncode != 0:
            raise AssertionError(
                "Codex Stop hook did not run automatically in codex exec, and manual replay failed\n"
                f"automatic poll: {automatic_error}\n"
                f"exit: {hook_result.returncode}\n"
                f"stdout:\n{hook_result.stdout[-4000:]}\n"
                f"stderr:\n{hook_result.stderr[-4000:]}"
            ) from automatic_error

    _poll_thread(
        marker=e2e_context.marker,
        source="codex",
        space=e2e_context.space,
        env=e2e_context.env,
    )


@pytest.mark.skipif(_skip_live_host("openclaw"), reason="OpenClaw live E2E not requested")
def test_openclaw_live_hooks_and_context_engine_capture(e2e_context: E2EContext, tmp_path: Path):
    _require_live_host("openclaw")
    profile = os.environ.get("NMEM_E2E_OPENCLAW_PROFILE")
    base = ["openclaw", "--profile", profile] if profile else ["openclaw"]
    plugin_copy = tmp_path / "openclaw-nowledge-mem"
    shutil.copytree(
        OPENCLAW_PLUGIN,
        plugin_copy,
        ignore=shutil.ignore_patterns(
            ".git",
            "node_modules",
            "tests",
            "coverage",
            "dist",
            "*.log",
        ),
    )
    # OpenClaw profiles isolate config selection, but plugin installs and
    # install records live under the OpenClaw state dir. Never let this live E2E
    # rewrite the maintainer's real ~/.openclaw/extensions or plugins.installs.
    real_state = Path(os.environ.get("NMEM_E2E_OPENCLAW_SOURCE_STATE", Path.home() / ".openclaw"))
    isolated_home = tmp_path / "openclaw-home"
    isolated_state = isolated_home / ".openclaw"
    isolated_state.mkdir(parents=True)
    real_config = real_state / "openclaw.json"
    isolated_config = isolated_state / "openclaw.json"
    if real_config.exists():
        shutil.copy2(real_config, isolated_config)
    else:
        isolated_config.write_text("{}", encoding="utf-8")
    isolated_config_data = _read_json(isolated_config)
    plugins_config = isolated_config_data.get("plugins")
    if isinstance(plugins_config, dict):
        entries = plugins_config.get("entries")
        if isinstance(entries, dict):
            entries.pop("openclaw-nowledge-mem", None)
        allow = plugins_config.get("allow")
        if isinstance(allow, list):
            plugins_config["allow"] = [
                plugin_id for plugin_id in allow if plugin_id != "openclaw-nowledge-mem"
            ]
        slots = plugins_config.get("slots")
        if isinstance(slots, dict):
            for slot_name in ("memory", "contextEngine"):
                if slots.get(slot_name) in ("openclaw-nowledge-mem", "nowledge-mem"):
                    slots.pop(slot_name)
    isolated_config.write_text(
        json.dumps(isolated_config_data, indent=2) + "\n", encoding="utf-8"
    )
    for dirname in ("agents", "credentials", "identity"):
        source = real_state / dirname
        if source.exists():
            shutil.copytree(source, isolated_state / dirname, dirs_exist_ok=True)
    host_env = {
        **e2e_context.env,
        "OPENCLAW_HOME": str(isolated_home),
        "OPENCLAW_STATE_DIR": str(isolated_state),
        "OPENCLAW_CONFIG_PATH": str(isolated_config),
    }
    config_ops: list[dict[str, Any]] = [
        {"path": "plugins.entries.openclaw-nowledge-mem.enabled", "value": True},
        {
            "path": "plugins.entries.openclaw-nowledge-mem.hooks.allowConversationAccess",
            "value": True,
        },
        {"path": "plugins.entries.openclaw-nowledge-mem.config.sessionDigest", "value": True},
        {"path": "plugins.entries.openclaw-nowledge-mem.config.sessionContext", "value": True},
        {"path": "plugins.entries.openclaw-nowledge-mem.config.space", "value": e2e_context.space},
        {"path": "plugins.slots.contextEngine", "value": "nowledge-mem"},
    ]
    tools_config = isolated_config_data.get("tools", {})
    tools_allow = tools_config.get("allow")
    tools_also_allow = tools_config.get("alsoAllow")
    if isinstance(tools_allow, list):
        config_ops.append(
            {
                "path": "tools.allow",
                "value": [*tools_allow, "openclaw-nowledge-mem"]
                if "openclaw-nowledge-mem" not in tools_allow
                else tools_allow,
            }
        )
    elif tools_config.get("profile") not in (None, "full"):
        existing_also_allow = tools_also_allow if isinstance(tools_also_allow, list) else []
        config_ops.append(
            {
                "path": "tools.alsoAllow",
                "value": [*existing_also_allow, "openclaw-nowledge-mem"]
                if "openclaw-nowledge-mem" not in existing_also_allow
                else existing_also_allow,
            }
        )
    if os.environ.get("NMEM_E2E_API_URL"):
        config_ops.append(
            {
                "path": "plugins.entries.openclaw-nowledge-mem.config.apiUrl",
                "value": os.environ["NMEM_E2E_API_URL"],
            }
        )
    if os.environ.get("NMEM_E2E_API_KEY"):
        config_ops.append(
            {
                "path": "plugins.entries.openclaw-nowledge-mem.config.apiKey",
                "value": os.environ["NMEM_E2E_API_KEY"],
            }
        )
    if os.environ.get("NMEM_E2E_OPENCLAW_MODEL"):
        config_ops.append({"path": "agents.defaults.model.primary", "value": os.environ["NMEM_E2E_OPENCLAW_MODEL"]})
    batch_file = tmp_path / "openclaw-config.json"
    batch_file.write_text(json.dumps(config_ops), encoding="utf-8")

    # Install a package-shaped copy with --force so the safety scanner sees what
    # users receive from npm/ClawHub instead of checkout-only test fixtures.
    _run([*base, "plugins", "install", str(plugin_copy), "--force"], env=host_env, timeout=120)
    _run([*base, "config", "set", "--batch-file", str(batch_file)], env=host_env, timeout=60)

    prompt = f"Reply with exactly: done {e2e_context.marker}"
    _run(
        [
            *base,
            "agent",
            "--local",
            "--session-id",
            f"nmem-e2e-{e2e_context.run_id}",
            "--message",
            prompt,
            "--json",
            "--timeout",
            os.environ.get("NMEM_E2E_OPENCLAW_TIMEOUT_SECONDS", "180"),
        ],
        env=host_env,
        timeout=int(os.environ.get("NMEM_E2E_OPENCLAW_TIMEOUT_SECONDS", "180")) + 30,
    )
    thread = _poll_thread(
        marker=e2e_context.marker,
        source="openclaw",
        space=e2e_context.space,
        env=e2e_context.env,
    )
    assert thread["title"] == prompt


@pytest.mark.skipif(_skip_live_host("hermes"), reason="Hermes live E2E not requested")
def test_hermes_live_provider_hooks_capture(e2e_context: E2EContext, tmp_path: Path):
    _require_live_host("hermes")
    hermes_home = tmp_path / "hermes-home"
    hermes_home.mkdir()
    real_hermes_home = Path(
        os.environ.get("NMEM_E2E_HERMES_SOURCE_HOME", Path.home() / ".hermes")
    )
    for credential_file in (".env", "auth.json"):
        source = real_hermes_home / credential_file
        if source.exists():
            shutil.copy2(source, hermes_home / credential_file)

    env = e2e_context.env.copy()
    env["HERMES_HOME"] = str(hermes_home)

    _run(["bash", str(HERMES_PLUGIN / "setup.sh"), "--plugin"], env=env, timeout=60)
    (hermes_home / "nowledge-mem.json").write_text(
        json.dumps({"space": e2e_context.space, "timeout": 30}, indent=2),
        encoding="utf-8",
    )

    command = [
        "hermes",
        "chat",
        "-q",
        f"Reply with exactly: done {e2e_context.marker}",
        "--quiet",
        "--pass-session-id",
        "--source",
        "nmem-e2e",
        "--max-turns",
        os.environ.get("NMEM_E2E_HERMES_MAX_TURNS", "10"),
    ]
    if os.environ.get("NMEM_E2E_HERMES_PROVIDER"):
        command.extend(["--provider", os.environ["NMEM_E2E_HERMES_PROVIDER"]])
    if os.environ.get("NMEM_E2E_HERMES_MODEL"):
        command.extend(["--model", os.environ["NMEM_E2E_HERMES_MODEL"]])

    result = _run(command, env=env, timeout=240)
    assert e2e_context.marker in result.stdout
    _poll_thread(
        marker=e2e_context.marker,
        source="hermes",
        space=e2e_context.space,
        env=env,
    )


@pytest.mark.skipif(_skip_live_host("opencode"), reason="OpenCode live E2E not requested")
def test_opencode_live_tool_thread_capture(e2e_context: E2EContext, tmp_path: Path):
    _require_live_host("opencode")
    workspace = tmp_path / "opencode-workspace"
    workspace.mkdir()
    plugin_copy = tmp_path / "opencode-nowledge-mem"
    shutil.copytree(
        OPENCODE_PLUGIN,
        plugin_copy,
        ignore=shutil.ignore_patterns(".git", "node_modules", "coverage", "dist", "*.log"),
    )
    plugin_dependency = Path.home() / ".config" / "opencode" / "node_modules" / "@opencode" / "plugin"
    if not plugin_dependency.exists():
        raise AssertionError(
            "OpenCode 2.x local plugin smoke requires @opencode/plugin in ~/.config/opencode/node_modules. "
            "Run any OpenCode 2.x command once or install the plugin dependency before using a checkout path."
        )
    dependency_target = plugin_copy / "node_modules" / "@opencode"
    dependency_target.mkdir(parents=True)
    (dependency_target / "plugin").symlink_to(plugin_dependency)

    env = e2e_context.env.copy()
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"plugins": [str(plugin_copy)]})
    model = os.environ.get("NMEM_E2E_OPENCODE_MODEL", "opencode/mimo-v2.5-free")
    prompt = (
        f"Nowledge Mem OpenCode integration test marker {e2e_context.marker}. "
        "First call the nowledge_mem_status tool. "
        f"Then call the nowledge_mem_save_thread tool with summary 'OpenCode e2e {e2e_context.marker}'. "
        f"Then reply exactly: done {e2e_context.marker}"
    )
    result = _run(
        [
            "opencode",
            "run",
            "--dir",
            str(workspace),
            "--model",
            model,
            "--format",
            "json",
            prompt,
        ],
        env=env,
        timeout=int(os.environ.get("NMEM_E2E_OPENCODE_TIMEOUT_SECONDS", "360")),
    )
    assert e2e_context.marker in result.stdout
    assert '"tool":"nowledge_mem_status"' in result.stdout
    assert '"tool":"nowledge_mem_save_thread"' in result.stdout
    assert "Session capture failed" not in result.stdout
    assert "No messages found" not in result.stdout
    _poll_thread(
        marker=e2e_context.marker,
        source="opencode",
        space=e2e_context.space,
        env=env,
    )


def _run_amp_install(xdg_home: Path, *, script: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run the Amp plugin install script isolated under an XDG_CONFIG_HOME root.

    Returns the CompletedProcess regardless of exit code so callers can assert
    on success or failure. The script resolves its own source dir, so `script`
    defaults to the in-tree install.sh.
    """
    install_script = script if script is not None else AMP_PLUGIN / "scripts" / "install.sh"
    return subprocess.run(
        ["bash", str(install_script)],
        env={**os.environ, "XDG_CONFIG_HOME": str(xdg_home)},
        text=True,
        capture_output=True,
        timeout=60,
    )


def _assert_amp_artifacts(xdg_home: Path) -> None:
    plugins_dir = xdg_home / "amp" / "plugins"
    entry = plugins_dir / "nowledge-mem.ts"
    bundle_index = plugins_dir / "nowledge-mem" / "src" / "index.ts"
    skill = xdg_home / "amp" / "skills" / "nowledge-mem" / "SKILL.md"
    assert entry.is_file(), f"root plugin entry missing: {entry}"
    assert (
        'export { default } from "./nowledge-mem/src/index.ts"' in entry.read_text(encoding="utf-8")
    ), "root entry does not re-export the bundle default"
    # The entry's import target must resolve on disk, otherwise Amp cannot load it.
    assert bundle_index.is_file(), f"entry target missing: {bundle_index}"
    assert skill.is_file(), f"skill missing: {skill}"


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_amp_install_script_creates_root_entry_bundle_and_skill(tmp_path: Path):
    """First install writes the Amp-discoverable root entry, the bundle it
    re-exports, and the skill, all under the resolved XDG config directory."""
    result = _run_amp_install(tmp_path)
    assert result.returncode == 0, result.stderr
    _assert_amp_artifacts(tmp_path)


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_amp_install_script_is_idempotent(tmp_path: Path):
    """Re-running the script is a safe atomic update: all artifacts survive and
    the root entry content is stable across runs."""
    first = _run_amp_install(tmp_path)
    assert first.returncode == 0, first.stderr
    entry = tmp_path / "amp" / "plugins" / "nowledge-mem.ts"
    bundle_index = tmp_path / "amp" / "plugins" / "nowledge-mem" / "src" / "index.ts"
    entry_before = entry.read_text(encoding="utf-8")
    bundle_before = bundle_index.read_text(encoding="utf-8")

    second = _run_amp_install(tmp_path)
    assert second.returncode == 0, second.stderr
    _assert_amp_artifacts(tmp_path)
    assert entry.read_text(encoding="utf-8") == entry_before
    assert bundle_index.read_text(encoding="utf-8") == bundle_before


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_amp_install_script_keeps_prior_install_when_preflight_fails(tmp_path: Path):
    """A failed pre-flight check must not disturb a prior valid installation:
    the script stages everything before touching the active install, so a
    missing source file fails fast and leaves the live entry/bundle/skill
    intact."""
    # Establish a known-good installation first.
    seed = _run_amp_install(tmp_path)
    assert seed.returncode == 0, seed.stderr
    entry = tmp_path / "amp" / "plugins" / "nowledge-mem.ts"
    bundle_index = tmp_path / "amp" / "plugins" / "nowledge-mem" / "src" / "index.ts"
    skill = tmp_path / "amp" / "skills" / "nowledge-mem" / "SKILL.md"
    entry_before = entry.read_text(encoding="utf-8")
    bundle_before = bundle_index.read_text(encoding="utf-8")
    skill_before = skill.read_text(encoding="utf-8")

    # Build a broken source tree (missing src/index.ts) and run its install
    # script against the same config root; the staged-bundle pre-flight check
    # must abort before the live install is touched.
    broken_src = tmp_path / "broken-amp-plugin-src"
    shutil.copytree(AMP_PLUGIN, broken_src)
    (broken_src / "src" / "index.ts").unlink()
    failed = _run_amp_install(tmp_path, script=broken_src / "scripts" / "install.sh")

    assert failed.returncode != 0
    assert "staged plugin is missing src/index.ts" in failed.stderr
    # The prior installation is untouched.
    _assert_amp_artifacts(tmp_path)
    assert entry.read_text(encoding="utf-8") == entry_before
    assert bundle_index.read_text(encoding="utf-8") == bundle_before
    assert skill.read_text(encoding="utf-8") == skill_before


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_amp_install_script_preserves_prior_install_when_backup_move_fails(tmp_path: Path):
    """A failed backup of the live bundle must not delete it. restore_previous
    only removes/restores artifacts whose backup succeeded, so a failed bundle
    backup leaves the bundle in place and restores the entry from its successful
    backup."""
    seed = _run_amp_install(tmp_path)
    assert seed.returncode == 0, seed.stderr
    entry = tmp_path / "amp" / "plugins" / "nowledge-mem.ts"
    bundle_dir = tmp_path / "amp" / "plugins" / "nowledge-mem"
    bundle_index = bundle_dir / "src" / "index.ts"
    skill = tmp_path / "amp" / "skills" / "nowledge-mem" / "SKILL.md"
    entry_before = entry.read_text(encoding="utf-8")
    bundle_before = bundle_index.read_text(encoding="utf-8")
    skill_before = skill.read_text(encoding="utf-8")

    # Inject a deterministic bundle-backup failure after the entry backup has
    # succeeded. chmod on the bundle dir is not portable here: POSIX rename
    # checks the parent directory, not the moved directory's own write bit.
    broken_src = tmp_path / "broken-backup-amp-plugin-src"
    shutil.copytree(AMP_PLUGIN, broken_src)
    install_script = broken_src / "scripts" / "install.sh"
    script = install_script.read_text(encoding="utf-8")
    script = script.replace(
        'if mv "$PLUGIN_DEST" "$BACKUP_PLUGIN"; then',
        'if false && mv "$PLUGIN_DEST" "$BACKUP_PLUGIN"; then',
        1,
    )
    install_script.write_text(script, encoding="utf-8")
    failed = _run_amp_install(tmp_path, script=install_script)

    assert failed.returncode != 0
    assert "could not replace the active installation" in failed.stderr
    # The prior installation is fully intact; the bundle was never deleted.
    _assert_amp_artifacts(tmp_path)
    assert entry.read_text(encoding="utf-8") == entry_before
    assert bundle_index.read_text(encoding="utf-8") == bundle_before
    assert skill.read_text(encoding="utf-8") == skill_before


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell installer or /bin/sh hook")
def test_amp_install_script_removes_fresh_partial_install_when_entry_move_fails(tmp_path: Path):
    """If a first install fails after moving the bundle and skill but before
    moving the root entry, rollback removes the new partial install. Amp should
    not see a half-installed bundle without the discoverable entry."""
    broken_src = tmp_path / "broken-entry-amp-plugin-src"
    shutil.copytree(AMP_PLUGIN, broken_src)
    install_script = broken_src / "scripts" / "install.sh"
    script = install_script.read_text(encoding="utf-8")
    script = script.replace(
        'if mv "$STAGED_ENTRY" "$PLUGIN_ENTRY_DEST"; then',
        'rm -f "$STAGED_ENTRY"\n  if mv "$STAGED_ENTRY" "$PLUGIN_ENTRY_DEST"; then',
        1,
    )
    install_script.write_text(script, encoding="utf-8")

    failed = _run_amp_install(tmp_path, script=install_script)

    assert failed.returncode != 0
    assert "could not replace the active installation" in failed.stderr
    assert not (tmp_path / "amp" / "plugins" / "nowledge-mem.ts").exists()
    assert not (tmp_path / "amp" / "plugins" / "nowledge-mem").exists()
    assert not (tmp_path / "amp" / "skills" / "nowledge-mem").exists()
