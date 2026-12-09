import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1]


def test_graph_skill_is_an_independent_copy():
    # Apply the same isolated-install and symlink checks as the other packages.
    source = PLUGIN.parent / "nowledge-mem-codex-plugin/tests/test_codex_plugin.py"
    spec = spec_from_file_location("codex_graph_contracts", source)
    contracts = module_from_spec(spec)
    spec.loader.exec_module(contracts)
    canonical = PLUGIN.parent / "nowledge-mem-npx-skills/skills/explore-graph/SKILL.md"
    contracts.MemoryGraphSkillTests().assert_graph_package_is_standalone(
        PLUGIN, canonical.read_bytes()
    )


def test_search_routes_only_ranked_memory_results_to_the_connector():
    search = (PLUGIN / "skills/search-memory/SKILL.md").read_text(encoding="utf-8")
    command = (PLUGIN / "commands/search.md").read_text(encoding="utf-8")
    for term in (
        "Claude Code only", "non-empty", "all exact Memory IDs", "ranked order",
        "depth=1, limit=15", "empty results or thread-only", "explore-graph",
        "explore_graph", "owner/member", "Space", "inline", "standalone",
    ):
        assert term in search
    for guard in (
        "Before sending any IDs", "even as a probe", "empty metadata",
        "stop after a valid graph result", "host is text-only", "backend: cloud",
        "browser session independently matches", "graph the final result once",
        "final CLI result array", "Never trim the graph to citations",
    ):
        assert guard in search
    assert "search-memory" in command


def test_grok_discovers_only_its_registered_skills():
    registry = json.loads((PLUGIN.parent / "integrations.json").read_text(encoding="utf-8"))
    grok = next(entry for entry in registry["integrations"] if entry["id"] == "grok")
    # Grok resolves its own manifest before the Claude-compatible fallback.
    assert not (PLUGIN / "plugin.json").exists()
    grok_manifest = json.loads((PLUGIN / ".grok-plugin/plugin.json").read_text(encoding="utf-8"))
    roots = grok_manifest.pop("skills")
    assert grok_manifest.pop("hooks") == "./hooks/grok-capture.json"
    assert set(roots) == {f"./skills/{name}" for name in grok["skills"]}
    assert "./skills/explore-graph" not in roots
    assert all((PLUGIN / root / "SKILL.md").is_file() for root in roots)
    assert grok_manifest == json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
