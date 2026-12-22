# Showing the memory graph after a search

> Shared contract for every integration that shows a focused Nowledge Mem graph
> after retrieval. Package skills, hooks and the `graphDisplay` entries in
> [`integrations.json`](../integrations.json) must agree with it.
> Tracking issue: https://github.com/nowledge-co/mem/issues/12957

## Trigger

- Show a graph automatically only after a successful Memory search with at
  least one Memory result. Empty results, Thread-only retrieval and failed
  searches keep the text answer.
- Show at most one graph for one search. When Deep Search refines a Normal
  search, graph the final result once.
- An explicit request to view the graph follows the same seed and scope rules.

## Seeds and bounds

- Use the exact Memory IDs returned by that search, in ranked order. Build the
  seed list from the search result, not from the subset cited in prose.
- Never combine IDs from different searches, backends or connections.
- Default to direct neighbors: `depth=1, limit=15`.

## Scope

- Keep the retrieval's endpoint, owner/member identity, agent and Space.
  Never infer a Space from the folder, repository or project name.
- Omit a legacy neighbor that has no Space, together with its edges.
- If a neighbor belongs to another Space, or the authority cannot be
  confirmed, show no graph and keep the search result.
- Do not hand IDs from one retrieval source to a different graph source
  unless trusted configuration shows both use the same endpoint, identity and
  Space. A tool name, a matching hostname or an accessible Memory does not
  prove this. When the evidence is missing, do not send the IDs, even as a
  probe.

## Cloud CLI results in desktop chats

The desktop helper builds a Cloud MiniGraph from the single authorized search
response. It takes up to 15 ranked hits, including isolated memories. Show
updates only between returned hits in the same Space. Fill remaining slots
with label memberships from matching label ID and name arrays, shared labels
first. Label identity stays separate across Spaces even in a multi-Space
search. Missing Space evidence keeps the text answer. Never send these hits to
an expansion route or a second connector.

## Display by host capability

Pick the first path the host actually supports. Do not search again, switch
accounts or ask the user to configure a new connector to show a graph.

| Mode | Host | Display |
| --- | --- | --- |
| `local-inline` | Desktop GUI with a local CLI and its own inline view | Run the bundled `desktop_graph.py` helper once. It expands local seeds on the same local endpoint or uses the Cloud response above, then returns one inline MiniGraph. |
| `connector-inline` | Host whose already configured Mem MCP connection renders MCP App cards | Call that connection's `explore_graph` after its own search. A host's built-in display tool is not a Mem MCP connection. |
| `text-related` | Host without an inline view that exposes related-memory tools | List related memories in text when asked. |
| `on-request` | Host that shows or links a graph only when the user asks | Keep the text answer by default. |
| `none` | Host without any graph path | Keep the text answer. |

Terminal hosts keep the text answer. They never open a browser or return a
graph link automatically. When a standalone page or link is the only option
and every scope check passes, offer it at most once per session unless the
user asks again.

## Evidence

Each `graphDisplay` entry records how its mode is known:

- `host-verified`: a person saw the graph, or the documented text-only
  behavior, in the real host.
- `static`: package files and tests implement the mode; no host run is
  recorded.
- `unverified`: the registry declares the mode, but the package does not
  implement it in a way the tests can check.

Package tests are implementation evidence. Only a run in the real host is
display evidence.
