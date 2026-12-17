"""Render one final nmem search result as a desktop chat fragment."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import uuid4

ASSET = "https://cdn.jsdelivr.net/gh/nowledge-co/community@35fcaf324f99efd03ec053bf0121d9ec642192df/static/desktop-graph/minigraph.js"
INTEGRITY = "sha384-y5qTuJvlFApJAITrMYGdFhxm5p3UUTIJKCfswL37Kbc3E5dlkf0ipWeVAmD6I17h"
LIMIT = 15


def ranked_nodes(hits):
    if not isinstance(hits, list) or not hits:
        raise ValueError("no Memory result")
    nodes = {}
    for hit in hits:
        space = hit.get("space_id") if isinstance(hit, dict) else None
        if not isinstance(space, str) or not space.strip():
            raise ValueError("missing Memory Space")
        key = hit["id"]
        if not isinstance(key, str) or not key.strip() or key in nodes:
            raise ValueError("invalid or duplicate Memory ID")
        nodes[key] = node(key, hit.get("title") or hit.get("content"), "memory", hit)
        nodes[key]["isSearchResult"] = True
    return nodes


def cloud_snapshot(hits):
    # The CLI already authorized this response. Never replay IDs on a second
    # connection or treat a label name as an identifier.
    hits = hits[:LIMIT]
    nodes = ranked_nodes(hits)
    spaces = {hit["id"]: hit["space_id"] for hit in hits}
    edges = {}
    labels = {}
    for hit in hits:
        key = hit["id"]
        updates = hit.get("later_updates")
        for update in updates if isinstance(updates, list) else ():
            if not isinstance(update, dict) or update.get("space_id", spaces[key]) != spaces[key]:
                continue
            other = update.get("memory_id")
            relation = update.get("relation")
            if not isinstance(other, str) or other == key or spaces.get(other) != spaces[key]:
                continue
            if relation not in ("enriches", "replaces", "challenges"):
                continue
            edges[key, other] = ("EVOLVES", relation)
        ids, names = hit.get("label_ids"), hit.get("labels")
        if not isinstance(ids, list) or not isinstance(names, list) or len(ids) != len(names):
            continue
        for uid, name in zip(ids, names):
            if not isinstance(uid, str) or not uid or not isinstance(name, str) or not name:
                continue
            labels.setdefault((spaces[key], uid, name), set()).add(key)

    # Shared labels connect more hits. Keep search order for equal counts.
    ranked_labels = sorted(labels.items(), key=lambda item: -len(item[1]))
    for index, ((_, _, name), members) in enumerate(ranked_labels):
        if len(nodes) == LIMIT:
            break
        target = f"label:{index}"
        if target in nodes:
            continue
        nodes[target] = node(target, "#" + name, "label", {})
        for key in spaces:
            if key in members:
                edges[key, target] = ("HAS_LABEL", "has label")
    return {"nodes": list(nodes.values()), "edges": [
        {"id": f"edge:{i}", "source": source, "target": target, "type": kind, "label": label}
        for i, ((source, target), (kind, label)) in enumerate(edges.items())
    ]}


def snapshot(hits, expand):
    if len(hits) > LIMIT:
        raise ValueError("too many seeds for local expansion")
    nodes = ranked_nodes(hits)
    space = hits[0]["space_id"]
    if any(hit["space_id"] != space for hit in hits):
        raise ValueError("cannot expand across Spaces")
    edges = {}
    for key in list(nodes):
        graph = expand(key, space)
        if graph.get("center_node") != key:
            raise ValueError("the CLI returned another seed")
        admitted = {key}
        for other in graph["neighbors"]:
            meta = other.get("metadata") or {}
            neighbor_space = meta.get("space_id")
            if neighbor_space is None:
                continue  # Legacy nodes without a Space cannot contribute nodes or edges.
            if neighbor_space != space:
                raise ValueError("a graph neighbor belongs to another Space")
            admitted.add(other["id"])
            if len(nodes) < LIMIT and other["id"] not in nodes:
                nodes[other["id"]] = node(other["id"], other.get("label"), other.get("node_type"), meta)
        for edge in graph["edges"]:
            source, target = edge["source"], edge["target"]
            if key not in (source, target) or not {source, target} <= admitted:
                continue
            if source not in nodes or target not in nodes:
                continue
            kind = edge["edge_type"]
            edge_id = edge["id"]
            edges[edge_id] = {"id": edge_id, "source": source, "target": target, "type": kind,
                              "label": str(edge.get("label") or kind)[:80]}
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def node(key, label, kind, meta):
    result = {"id": key, "label": str(label or key)[:180], "type": kind or "memory"}
    importance = meta.get("importance")
    if isinstance(importance, (int, float)) and math.isfinite(importance):
        result["importance"] = importance
    return result


def fragment(graph):
    # HTML parses script end tags even inside JSON strings.
    data = json.dumps(graph, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    # Both desktop hosts place a menu over the top-right corner.
    return ('<style>#nowledge-graph button{padding:0}#nowledge-graph button svg{flex:none}'
            '#nowledge-graph .absolute.top-2.right-2{right:42px}</style>\n'
            f'<div id="nowledge-graph" role="region" aria-label="Nowledge Mem graph" '
            f'style="height:360px;width:100%">{len(graph["nodes"])} nodes · {len(graph["edges"])} relationships</div>\n'
            f'<script id="nowledge-graph-data" type="application/json">{data}</script>\n'
            f'<script src="{ASSET}" integrity="{INTEGRITY}" crossorigin="anonymous" '
            f'referrerpolicy="no-referrer"></script>')


def local_api(status):
    api = status.get("api_url") or ""
    base = urlsplit(api)
    if (status.get("status") == "ok" and status.get("backend") == "local"
            and status.get("mode") == "local" and base.hostname in {"localhost", "127.0.0.1", "::1"}
            and base.scheme in {"http", "https"} and not (base.username or base.password or base.query or base.fragment)):
        return api
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output", type=Path, help="write a new file and print its path")
    output.add_argument("--codex-dir", type=Path, help="write a new graph and print its Codex reference")
    parser.add_argument("search", nargs=argparse.REMAINDER, help="-- followed by nmem m search arguments")
    args = parser.parse_args()
    if args.search[:1] != ["--"] or not args.search[1:]:
        parser.error("supply -- and the arguments for nmem m search")
    search_args = args.search[1:]
    cli = os.environ.get("NMEM_CLI_PATH") or "nmem"

    def read(*command, env=None, timeout=30):
        result = subprocess.run([cli, "--json", *command], env=env, capture_output=True,
                                check=True, timeout=timeout)
        return json.loads(result.stdout)

    # Use the caller's normal CLI search even when graph access is unavailable.
    override = any(a.split("=")[0] in {"--api", "--api-url", "--agent-context"} for a in search_args)
    api = None
    cloud = False
    if not override and not os.environ.get("NMEM_AGENT_CONTEXT"):
        try:
            status = read("status", timeout=5)
            if isinstance(status, dict):
                cloud = (status.get("status") == "ok" and status.get("backend") == "cloud"
                         and status.get("mode") == "remote")
                if not cloud:
                    api = local_api(status)
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            pass
    connection = ["--api-url", api] if api else []
    result = read(*connection, "m", "search", *search_args, timeout=120)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    hits = result.get("memories", [])
    if not hits:
        return
    if not api and not cloud:
        print("Local widget unavailable for this connection.", file=sys.stderr)
        return

    deadline = time.monotonic() + 25

    def expand(key, space):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError("graph expansion timed out")
        return read(*connection, "graph", "expand", "--depth", "1", "--limit", str(LIMIT), "--", key,
                    env={**os.environ, "NMEM_SPACE": space}, timeout=remaining)

    try:
        html = fragment(cloud_snapshot(hits) if cloud else snapshot(hits, expand))
        path = args.output
        if args.codex_dir is not None:
            if not args.codex_dir.is_absolute():
                raise ValueError("Codex requires an absolute chat directory")
            path = args.codex_dir / f"mem-{uuid4().hex}.html"
        if path is None:
            print(html)
            return

        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "w", encoding="utf-8") as stream:
            stream.write(html)
        if args.codex_dir is not None:
            # Codex reads this line from the final reply. Only the file path goes here.
            reference = json.dumps({"path": str(path)}, separators=(",", ":"))
            print("\ue200visualize\ue202" + reference + "\ue201")
        else:
            print(path)
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        print("Graph unavailable. Use the search results above.", file=sys.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit("Memory search failed. Check nmem status.")
