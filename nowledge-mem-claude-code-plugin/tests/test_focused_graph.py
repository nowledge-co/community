import json
import shutil
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1]


def test_graph_skill_and_shared_reference_are_self_contained(tmp_path):
    # Apply the same isolated-install and symlink checks as the other packages.
    source = PLUGIN.parent / "nowledge-mem-codex-plugin/tests/test_codex_plugin.py"
    spec = spec_from_file_location("codex_graph_contracts", source)
    contracts = module_from_spec(spec)
    spec.loader.exec_module(contracts)
    canonical = PLUGIN.parent / "nowledge-mem-npx-skills/skills/explore-graph/SKILL.md"
    contracts.MemoryGraphSkillTests().assert_graph_package_is_standalone(
        PLUGIN, (PLUGIN / "skills/explore-graph/SKILL.md").read_bytes()
    )
    reference = Path("skills/explore-graph/references/graph-contract.md")
    for path in (reference.parent, reference):
        assert not (PLUGIN / path).is_symlink()
    installed = tmp_path / "plugin"
    shutil.copytree(PLUGIN, installed, symlinks=True)
    assert (installed / reference).read_bytes() == canonical.read_bytes()


def test_claude_graph_skill_routes_only_ranked_memory_results():
    graph = (PLUGIN / "skills/claude-memory-graph/SKILL.md").read_text(encoding="utf-8")
    for term in (
        "Claude Code only", "non-empty", "exact ranked Memory IDs", "ranked order",
        "depth=1, limit=15", "thread-only retrieval", "explore-graph",
        "explore_graph", "owner/member", "Space", "show_widget", "desktop_graph.py",
    ):
        assert term in graph
    for guard in (
        # Host identification: anything but Desktop Code keeps the text answer.
        "Identify the host", "Outside Claude Desktop Code, keep the text answer",
        # The connector checks cover explicit requests and the shared skill.
        "before every `explore_graph` call", "explicit\nrequest to see the graph",
        "`claude mcp get <name>`", "reports only `api_url`, `mode` and `backend`",
        "account-level connector", "cannot be paired", "even as a probe",
        "empty metadata", "stop after a valid graph result", "backend: cloud",
        "browser session independently matches", "graph the final result once",
        "final search result array", "Never trim the graph to citations",
        "at most once per session",
    ):
        assert guard in graph, guard


def test_shared_search_text_stays_host_neutral():
    # Grok loads these files too; the graph route belongs to the Claude-only skill.
    grok = json.loads((PLUGIN / ".grok-plugin/plugin.json").read_text(encoding="utf-8"))
    shared = [PLUGIN / root / "SKILL.md" for root in grok["skills"]]
    shared += sorted((PLUGIN / "commands").glob("*.md"))
    for path in shared:
        text = path.read_text(encoding="utf-8")
        for term in ("explore_graph", "show_widget", "desktop_graph", "Claude Code only",
                     "Claude Desktop", "claude-memory-graph", "/graph/vis"):
            assert term not in text, f"{path.relative_to(PLUGIN)} mentions {term}"
    search = (PLUGIN / "skills/search-memory/SKILL.md").read_text(encoding="utf-8")
    assert "Do not open a browser or return a graph link\nunless the user asks" in search
    assert "Do not\nlook for one in plugin files" in search
    assert "./skills/claude-memory-graph" not in grok["skills"]
    assert (PLUGIN / "skills/claude-memory-graph/desktop_graph.py").is_file()
    assert not (PLUGIN / "skills/search-memory/desktop_graph.py").exists()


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


def test_direct_graph_entrypoint_applies_claude_checks_without_hooks():
    skill = (PLUGIN / "skills/explore-graph/SKILL.md").read_text(encoding="utf-8")
    description = skill.split("description: ", 1)[1].split("\n", 1)[0]
    assert "claude-memory-graph" in description
    assert "automatically after successful Memory retrieval" not in description
    for guard in (
        "Before every graph rendering or expansion", "load `claude-memory-graph`",
        "even when no plugin hooks are installed", "Terminal sessions keep text",
        "connector pairing checks", "Do not send IDs", "references/graph-contract.md",
        "override the automatic trigger", "progressive expansion",
    ):
        assert guard in skill, guard
