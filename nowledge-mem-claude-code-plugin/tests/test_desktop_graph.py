import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
claude = ROOT / "nowledge-mem-claude-code-plugin/skills/claude-memory-graph/desktop_graph.py"
codex = ROOT / "nowledge-mem-codex-plugin/skills/search-memory/desktop_graph.py"
spec = importlib.util.spec_from_file_location("desktop_graph", claude)
graph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph)


def hit(key, space="personal"):
    return {"id": key, "space_id": space, "title": "Title " + key}


def test_both_plugins_ship_the_same_helper_and_pin_the_renderer():
    assert claude.read_bytes() == codex.read_bytes()
    asset = ROOT / "static/desktop-graph/minigraph.js"
    digest = base64.b64encode(hashlib.sha384(asset.read_bytes()).digest()).decode()
    assert graph.INTEGRITY == "sha384-" + digest


def test_keep_ranked_seeds_and_only_edges_inside_the_bounded_snapshot():
    def expand(seed, space):
        assert space == "personal"
        return {
            "center_node": seed,
            "neighbors": [{"id": str(i), "label": str(i), "node_type": "entity",
                           "metadata": {"space_id": space}} for i in range(20)],
            "edges": [{"id": f"{seed}-{i}", "source": seed, "target": str(i), "edge_type": "MENTIONS"}
                      for i in range(20)],
        }
    data = graph.snapshot([hit("b"), hit("a")], expand)
    nodes = [n["id"] for n in data["nodes"]]
    assert nodes[:2] == ["b", "a"]
    assert len(nodes) == graph.LIMIT
    assert len(data["edges"]) == 2 * (graph.LIMIT - 2)
    assert all(e["target"] in nodes for e in data["edges"])


def test_reject_foreign_neighbors_or_unverified_search_scope():
    with pytest.raises(ValueError):
        graph.snapshot([hit("a"), hit("b", "other")], lambda *_: pytest.fail("unexpected expansion"))
    with pytest.raises(ValueError):
        graph.snapshot([hit("a")], lambda *_: {"center_node": "a", "edges": [], "neighbors": [
            {"id": "b", "metadata": {"space_id": "other"}}
        ]})
    with pytest.raises(ValueError):
        graph.snapshot([hit("a")], lambda *_: {"center_node": "b"})


def test_labels_stay_data_in_the_html_fragment():
    title = "A </script> in a note & a quote \""
    data = {"nodes": [{"label": title}], "edges": []}
    html = graph.fragment(data)
    payload = html.split('type="application/json">')[1].split("</script>")[0]
    assert json.loads(payload) == data
    assert title not in html
    assert html.count("https://") == 1


@pytest.mark.parametrize("api", ["https://mem.example.org", "http://localhost@foreign.test",
                                 "http://u:p@localhost", "http://localhost/?key=secret"])
def test_remote_and_credential_urls_cannot_expand(api):
    assert graph.local_api(dict(api_url=api, mode="local", backend="local", status="ok")) is None


def test_local_entry_point_uses_one_search_and_keeps_text_on_expansion_failure(monkeypatch, capsys):
    import subprocess
    from types import SimpleNamespace

    api = "http://127.0.0.1:14242"
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "status" in command:
            value = dict(api_url=api, status="ok", mode="local", backend="local")
        elif "search" in command:
            value = {"memories": [hit("seed")]}
        else:
            assert command == ["nmem", "--json", "--api-url", api, "graph", "expand", "--depth", "1",
                               "--limit", "15", "--", "seed"]
            assert kwargs["env"]["NMEM_SPACE"] == "personal"
            raise subprocess.CalledProcessError(1, command)
        return SimpleNamespace(stdout=json.dumps(value))

    monkeypatch.setattr(graph.subprocess, "run", run)
    monkeypatch.delenv("NMEM_AGENT_CONTEXT", raising=False)
    monkeypatch.delenv("NMEM_CLI_PATH", raising=False)
    monkeypatch.setattr(graph.sys, "argv", ["helper", "--", "decision", "-n", "1"])
    graph.main()
    out = capsys.readouterr()
    assert len(calls) == 3
    assert json.loads(out.out)["memories"] == [hit("seed")]
    assert "Graph unavailable" in out.err


def test_legacy_neighbor_cannot_supply_an_edge_even_if_it_is_a_ranked_seed():
    def expand(key, space):
        if key == "b":
            return {"center_node": key, "neighbors": [], "edges": []}
        return {"center_node": key, "neighbors": [
            {"id": "b", "metadata": {"space_id": None}},
            {"id": "allowed", "metadata": {"space_id": space}},
        ], "edges": [
            {"id": "unknown-edge", "source": key, "target": "b", "edge_type": "EVOLVES"},
            {"id": "valid-edge", "source": key, "target": "allowed", "edge_type": "MENTIONS"},
        ]}

    data = graph.snapshot([hit("a"), hit("b")], expand)
    assert [node["id"] for node in data["nodes"]] == ["a", "b", "allowed"]
    assert [edge["id"] for edge in data["edges"]] == ["valid-edge"]


def test_output_is_written_when_its_directory_does_not_exist_yet(monkeypatch, capsys, tmp_path):
    from types import SimpleNamespace

    api = "http://127.0.0.1:14242"
    target = tmp_path / "work" / "graph.html"

    def run(command, **kwargs):
        if "status" in command:
            value = dict(api_url=api, status="ok", mode="local", backend="local")
        elif "search" in command:
            value = {"memories": [hit("seed")]}
        else:
            value = {"center_node": "seed", "neighbors": [], "edges": []}
        return SimpleNamespace(stdout=json.dumps(value))

    monkeypatch.setattr(graph.subprocess, "run", run)
    monkeypatch.delenv("NMEM_AGENT_CONTEXT", raising=False)
    monkeypatch.delenv("NMEM_CLI_PATH", raising=False)
    monkeypatch.setattr(graph.sys, "argv", ["helper", "--output", str(target), "--", "decision", "-n", "1"])
    graph.main()
    out = capsys.readouterr()
    assert out.out.splitlines()[-1] == str(target)
    assert "nowledge-graph" in target.read_text(encoding="utf-8")
    assert "Graph unavailable" not in out.err


@pytest.mark.parametrize("case", ["match", "empty", "foreign", "remote", "blocked"])
def test_codex_reference_requires_a_complete_local_graph(case, monkeypatch, capsys, tmp_path):
    from types import SimpleNamespace

    directory = tmp_path / "chat with spaces"
    if case == "blocked":
        directory.touch()
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "status" in command:
            value = dict(api_url="http://127.0.0.1:14242", status="ok", mode="local",
                         backend="remote" if case == "remote" else "local")
        elif "search" in command:
            value = {"memories": [] if case == "empty" else [hit("seed")]}
        else:
            value = {"center_node": "seed", "neighbors": [], "edges": []}
            if case == "foreign":
                value["neighbors"].append({"id": "other", "metadata": {"space_id": "team"}})
        return SimpleNamespace(stdout=json.dumps(value))

    monkeypatch.setattr(graph.subprocess, "run", run)
    monkeypatch.delenv("NMEM_AGENT_CONTEXT", raising=False)
    monkeypatch.setattr(graph.sys, "argv", ["helper", "--codex-dir", str(directory), "--", "decision"])
    graph.main()
    lines = capsys.readouterr().out.splitlines()
    assert sum("search" in command for command in calls) == 1
    assert json.loads(lines[0])["memories"] == ([] if case == "empty" else [hit("seed")])
    if case != "match":
        assert len(lines) == 1
        assert not list(tmp_path.rglob("*.html"))
        return

    def read_reference(lines):
        assert len(lines) == 2
        assert lines[1].startswith("\ue200visualize\ue202") and lines[1].endswith("\ue201")
        path = Path(json.loads(lines[1].split("\ue202")[1][:-1])["path"])
        assert path.parent == directory and path.suffix == ".html"
        assert "nowledge-graph-data" in path.read_text(encoding="utf-8")
        return path

    first = read_reference(lines)
    graph.main()
    assert read_reference(capsys.readouterr().out.splitlines()) != first
    assert first.exists()

    # The default Claude call still emits HTML, with no Codex reference.
    monkeypatch.setattr(graph.sys, "argv", ["helper", "--", "decision"])
    graph.main()
    assert capsys.readouterr().out.split("\n", 1)[1].startswith("<style>")


@pytest.mark.parametrize("case", ["normal", "deep", "isolated", "empty", "foreign", "missing", "many"])
def test_cloud_widget_uses_only_the_ranked_search_response(case, monkeypatch, capsys, tmp_path):
    from types import SimpleNamespace

    title = 'Decision </script><script>alert(1)</script>'
    hits = [dict(hit("b"), labels=[title], label_ids=["x"],
                 later_updates=[dict(memory_id="a", title="Stale title", relation="enriches")]),
            dict(hit("a"), labels=[title], label_ids=["x"]), hit("c")]
    if case == "isolated":
        hits = [hit("one")]
    elif case == "empty":
        hits = []
    elif case == "foreign":
        hits.append(hit("other", "team"))
    elif case == "missing":
        hits[0].pop("space_id")
    elif case == "many":
        hits = [hit(str(i)) for i in range(16)]
    search = ["decision", "--mode", "deep" if case == "deep" else "normal"]
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "status" in command:
            value = dict(api_url="https://cloud.example.org/api", status="ok", mode="remote", backend="cloud")
        else:
            value = {"memories": hits}
        return SimpleNamespace(stdout=json.dumps(value))

    monkeypatch.setattr(graph.subprocess, "run", run)
    monkeypatch.delenv("NMEM_AGENT_CONTEXT", raising=False)
    monkeypatch.setenv("NMEM_CLI_PATH", "/configured/nmem")
    monkeypatch.setattr(graph.sys, "argv", ["helper", "--codex-dir", str(tmp_path), "--", *search])
    graph.main()
    lines = capsys.readouterr().out.splitlines()
    assert calls == [["/configured/nmem", "--json", "status"],
                     ["/configured/nmem", "--json", "m", "search", *search]]
    assert json.loads(lines[0]) == {"memories": hits}
    if case in {"empty", "missing"}:
        assert len(lines) == 1 and not list(tmp_path.iterdir())
        return
    assert len(lines) == 2
    assert lines[1].startswith("\ue200visualize\ue202") and lines[1].endswith("\ue201")
    path = Path(json.loads(lines[1].split("\ue202")[1][:-1])["path"])
    assert path.parent == tmp_path
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    html = path.read_text(encoding="utf-8")
    assert title not in html and "cloud.example.org" not in html
    data = json.loads(html.split('type="application/json">')[1].split("</script>")[0])
    seeds = [n["id"] for n in data["nodes"] if n.get("isSearchResult")]
    assert seeds == [h["id"] for h in hits[:15]]
    if case in {"normal", "deep", "foreign"}:
        assert [n["label"] for n in data["nodes"]] == [h["title"] for h in hits] + ["#" + title]
        label = data["nodes"][-1]["id"]
        assert {(e["source"], e["target"], e["type"]) for e in data["edges"]} == {
            ("b", "a", "EVOLVES"), ("b", label, "HAS_LABEL"), ("a", label, "HAS_LABEL")}
    else:
        assert not data["edges"]


def test_cloud_hits_in_different_spaces_cannot_share_labels_or_updates():
    hits = [dict(hit("one"), labels=["topic"], label_ids=["shared"],
                 later_updates=[dict(memory_id="two", relation="enriches")]),
            dict(hit("two", "team"), labels=["topic"], label_ids=["shared"])]
    data = graph.cloud_snapshot(hits)
    assert [n["id"] for n in data["nodes"][:2]] == ["one", "two"]
    assert len(data["nodes"]) == 4
    assert len(data["edges"]) == 2
    assert {e["type"] for e in data["edges"]} == {"HAS_LABEL"}
    assert len({e["target"] for e in data["edges"]}) == 2


def test_cloud_keeps_isolated_hits_when_relationship_evidence_is_incomplete():
    data = graph.cloud_snapshot([
        dict(hit("a"), labels=["wrong"], label_ids=[], later_updates=[
            dict(memory_id="other", relation="enriches"),
            dict(memory_id="b", relation="replaces", space_id="other"),
            dict(memory_id="b", relation="unknown")]),
        dict(hit("b"), labels=None, later_updates=42)])
    assert [n["id"] for n in data["nodes"]] == ["a", "b"]
    assert not data["edges"]


def test_cloud_keeps_shared_labels_before_single_use_labels():
    hits = [dict(hit(str(i)), labels=["unique", "common"], label_ids=[str(i), "x"]) for i in range(14)]
    data = graph.cloud_snapshot(hits)
    assert len(data["nodes"]) == 15
    assert data["nodes"][-1]["label"] == "#common"
    assert len(data["edges"]) == 14
