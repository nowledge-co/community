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


def snapshot(hits, expand):
    if not hits or len(hits) > LIMIT:
        raise ValueError("no bounded Memory result")
    space = hits[0].get("space_id")
    if not isinstance(space, str) or not space or any(h.get("space_id") != space for h in hits):
        raise ValueError("the search did not return one exact Space")
    nodes = {}
    edges = {}
    seeds = []
    for hit in hits:
        key = hit["id"]
        if not isinstance(key, str) or not key or key in nodes:
            raise ValueError("invalid or duplicate Memory ID")
        nodes[key] = node(key, hit.get("title") or hit.get("content"), "memory", hit)
        nodes[key]["isSearchResult"] = True
        seeds.append(key)
    for key in seeds:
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
    if not override and not os.environ.get("NMEM_AGENT_CONTEXT"):
        try:
            api = local_api(read("status", timeout=5))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    connection = ["--api-url", api] if api else []
    result = read(*connection, "m", "search", *search_args, timeout=120)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    hits = result.get("memories", [])
    if not hits:
        return
    if not api:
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
        html = fragment(snapshot(hits, expand))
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
