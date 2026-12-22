"""Keep each registry graphDisplay entry consistent with its package.

The contract lives in shared/memory-graph-display.md.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "integrations.json").read_text(encoding="utf-8"))
CONTRACT = (ROOT / "shared/memory-graph-display.md").read_text(encoding="utf-8")
CANONICAL_GRAPH_SKILL = (ROOT / "nowledge-mem-npx-skills/skills/explore-graph/SKILL.md").read_bytes()
CANONICAL_HELPER = (ROOT / "nowledge-mem-codex-plugin/skills/search-memory/desktop_graph.py").read_bytes()
MODES = {"local-inline", "connector-inline", "text-related", "on-request", "none"}
EVIDENCE = {"host-verified", "static", "unverified"}
GRAPH_ROUTE = re.compile(r"explore_graph|show_widget|desktop_graph|/graph/vis")
RELATED_TOOL = re.compile(r"nmem[^\n]*graph expand|graph_expand|mem\.connections|nowledge_mem_connections|graph/expand")
ENTRIES = [pytest.param(entry, id=entry["id"]) for entry in REGISTRY["integrations"]]


def package_files(entry, pattern):
    return sorted((ROOT / entry["directory"]).rglob(pattern))


def skill_text(entry, name):
    path = ROOT / entry["directory"] / "skills" / name / "SKILL.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def test_contract_documents_every_value():
    for value in MODES | EVIDENCE:
        assert f"`{value}`" in CONTRACT
    assert "depth=1, limit=15" in CONTRACT
    assert "graphDisplay" in REGISTRY["_comment"]


@pytest.mark.parametrize("entry", ENTRIES)
def test_entry_declares_a_known_mode_and_evidence(entry):
    display = entry["graphDisplay"]
    assert set(display) <= {"mode", "evidence", "note"}
    assert display["mode"] in MODES
    assert display["evidence"] in EVIDENCE
    # The legacy boolean and the new field must agree in both directions,
    # except for unverified entries that only claim graph tool access.
    if display["mode"] != "none":
        assert entry["capabilities"]["graphExploration"] is True
    elif entry["capabilities"]["graphExploration"]:
        assert display["evidence"] == "unverified", "graphExploration without a declared display"
    # Package evidence needs a package in this repository.
    if display["evidence"] != "unverified":
        assert entry.get("directory") and (ROOT / entry["directory"]).is_dir()


@pytest.mark.parametrize("entry", ENTRIES)
def test_package_implements_its_declared_mode(entry):
    display = entry["graphDisplay"]
    if display["evidence"] == "unverified":
        return
    mode = display["mode"]
    skills = entry.get("skills", [])
    if mode == "local-inline":
        helpers = package_files(entry, "desktop_graph.py")
        assert len(helpers) == 1 and helpers[0].read_bytes() == CANONICAL_HELPER
        guide = (helpers[0].parent / "SKILL.md").read_text(encoding="utf-8")
        assert "desktop_graph.py" in guide and helpers[0].parent.name in skills
    elif mode == "connector-inline":
        assert "explore-graph" in skills
        path = ROOT / entry["directory"] / "skills/explore-graph/SKILL.md"
        assert path.read_bytes() == CANONICAL_GRAPH_SKILL
    elif mode == "on-request":
        assert "explore-graph" in skills
        assert "explore" in skill_text(entry, "explore-graph").lower()
    elif mode == "text-related":
        sources = [p for p in package_files(entry, "*") if p.suffix in {".js", ".ts", ".py", ".md"}
                   and "test" not in p.parts]
        assert any(RELATED_TOOL.search(p.read_text(encoding="utf-8", errors="ignore")) for p in sources)
    else:
        # A package without a graph route must not teach one, in skills or commands.
        texts = {f"skills/{name}": skill_text(entry, name) for name in skills}
        for path in package_files(entry, "*.md"):
            if "commands" in path.parts:
                texts[str(path.relative_to(ROOT))] = path.read_text(encoding="utf-8")
        for where, text in texts.items():
            assert not GRAPH_ROUTE.search(text), f"{entry['id']}: {where} teaches a graph route"


def test_local_inline_hosts_ship_one_helper_and_one_renderer():
    local = [e for e in REGISTRY["integrations"] if e["graphDisplay"]["mode"] == "local-inline"]
    assert {e["id"] for e in local} >= {"claude-code", "codex-cli"}
    helpers = {p.read_bytes() for e in local for p in package_files(e, "desktop_graph.py")}
    assert helpers == {CANONICAL_HELPER}
