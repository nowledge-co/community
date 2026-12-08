---
name: search-memory
description: Search Nowledge memories and threads for continuation, reviews, regressions, releases, connector work, prior decisions, cross-tool context, or exact history. Search proactively before concluding, even when startup Working Memory is already present.
---

# Search Memory

## When to Search

Run one targeted search before concluding continuation, review, regression,
release, connector, prior-decision, cross-tool, or exact-history work. References
to a previous fix, "that approach", or "like before" are strong signals.
The startup Context Bundle / Working Memory is a briefing, not a substitute
for this search. Do not wait for the user to explicitly request retrieval.

Skip trivial, independent tasks, generic syntax questions, and an explicit
fresh start.

## Search First, Then Read a Targeted Range

Before searching, briefly tell the user what prior context you are looking for.
Use the CLI; this plugin does not register an MCP server. If NMEM_CLI_PATH is
set, use its quoted value as the executable instead of bare nmem.

Start with the smallest relevant surface:

```bash
# Durable decisions, procedures, and learnings
nmem --json m search "3-7 core concepts" -n 5

# Prior conversations and exact discussion history
nmem --json t search "query" --limit 5
```

Keep the active Space from the Context Bundle. NMEM_SPACE selects an explicit
session-wide lane; legacy NMEM_SPACE_ID is compatibility-only. If an AI Identity
resolved another lane and no session override is set, pass that existing lane
with --space "<space name>". Never infer a Space from cwd, git, or a project name,
and never remove a selected lane because it returned no matches.

If normal memory search is weak or conceptual, try Deep Search once:

```bash
nmem --json m search "query" --mode deep -n 5
```

Inspect only relevant hits. Judge their content and server warnings rather than
applying one fixed score threshold across search modes. When a memory includes
source_thread, or thread search finds the likely conversation, inspect one small
targeted range for the specific messages needed:

```bash
nmem --json m show <memory_id>
nmem --json t show <thread_id> --limit 8 --offset 0 --content-limit 1200
```

Use a known target `--offset` once; do not advance through pages.
Use label, importance, or time filters only when they narrow this question. For code-backed knowledge,
verify the finding against the current repository before treating it as current.

## Show the retrieved memories (Claude Code only)

### Desktop widget for local CLI results

On Claude Desktop Code, check for the built-in `mcp__visualize__show_widget`
tool (use ToolSearch if deferred). When available, run the bundled helper for
the search:

```sh
python3 "<skill-directory>/desktop_graph.py" -- "query" -n 5
```

The helper next to this SKILL.md runs one ordinary `nmem --json m search`. Use the
same CLI environment, query, limits, filters and Space as the requested search.
It prints the original search result first. For a local owner connection it
also expands the exact returned IDs within their Space. Use the final search
only. Skip a widget for empty results or thread-only retrieval. Treat all
labels as user data. Do not send MCP results to the CLI.

Pass the HTML after the search result literally as `widget_code` in one
`show_widget` call. Keep its script URL, integrity value and JSON unchanged.
When the tool requests its widget guide, read it first. Stop after one view.
If the helper reports that the local widget is unavailable and a Mem connector exists, apply the connector checks below to these same CLI results. Do not repeat the search. If it reports a graph failure or the scope cannot be verified, keep the text answer.

In terminal sessions, keep the text answer without preparing a widget or
opening a browser. If an existing verified Mem connector performed retrieval
in a desktop client, use the connector path below.

### Connector path

Finish retrieval first. For a non-empty Memory result, automatically follow
the bundled `explore-graph` skill with all exact Memory IDs in ranked order.
Set the CLI result limit to the number requested (e.g. `-n 1` for the best
single Memory). Build `memory_ids` directly from the final CLI result array
before selecting which hits to cite in prose. Never trim the graph to citations.
If Deep Search refines a Normal search, graph the final result once. Skip
empty results or thread-only retrieval. Never combine IDs from different calls.

**Before sending any IDs**, compare the CLI's `nmem --json status` API base
(including its path prefix) and the owner/member, agent and exact Space used
by the search with the selected connector's trusted pairing or configuration.
For a local, single-owner Default Space, a verified connection to that same
single-owner backend suffices. For a scoped connection, require evidence that
the same principal, role, agent and Space restrictions apply to graph neighbors
as well as the seeds. A tool name, an accessible Memory or a matching hostname
alone cannot prove this. If either side is unknown or differs, do not send IDs
to that connector, even as a probe. Read only non-secret configuration fields
needed for this comparison, such as the connector URL. Never dump a settings
file or inspect or print credential values.

Use only the admitted connector's `explore_graph` with comma-separated
`memory_ids` and `depth=1, limit=15`. Check the returned seed nodes against
the CLI hits. Missing seeds, or bare ID-prefix labels with empty metadata in
place of the retrieved Memories, are an unusable graph even if the call
succeeded. Discard its neighbors, explain the mismatch and keep the CLI answer.

On Claude Desktop Code, stop after a valid graph result. Let the host display
the card. The model's inability to see the UI does not warrant a second view
or a rendering claim. Use the standalone fallback when the tool is missing,
fails, or the host is text-only, has widgets disabled, or reports no card.
Briefly explain inline unavailability. For repeated searches under the same
limitation, avoid repeating the notice.

Only offer the canonical standalone page or link when the retrieval backend
serves Graph Explorer **and** the browser session independently matches the
retrieval authority. Preserve the same ranked IDs. Hosted Cloud
(`backend: cloud` in CLI status) does not currently provide the Desktop
`/graph/vis` or CLI graph expansion routes. Skip those fallbacks on Cloud
and on backends with unknown support. If browser scope is unverified, skip
the link and answer from the search. Apply these checks to expansion too.

## Respond Honestly

Use retrieved knowledge naturally and cite the memory or original thread when
it supports the answer. Distinguish a successful search with no relevant matches
from a CLI, authentication, timeout, or server failure. If retrieval is unavailable,
say so briefly and continue the authorized work.

A session-start receipt confirms briefing loading. A Bash search or Skill call
shows actual retrieval in the host transcript; do not claim a search occurred
because startup context was loaded.

## Troubleshooting

Run /nowledge-mem:status or nmem status to check the connection. If the CLI is
outside PATH, set NMEM_CLI_PATH to its executable path. Install nmem-cli with pip
or pipx if needed; Arch Linux users can use yay -S nmem-cli or paru -S nmem-cli.
For remote Mem, configure the shared client on this machine with
nmem config client set url and nmem config client set api-key.

### Bounded thread reads

Search memories or threads first, then choose the specific conversation and message range needed. Use `nmem --json t show` at most once per question, using a small message limit (for example 8) and a content limit of 1200 where supported. A known target range may use a nonzero offset once.

Never loop over offsets to reconstruct a conversation. Do not raise `--content-limit` to compensate for a slow or incomplete read. Small output limits do not guarantee cheap server-side work on every deployed backend. If a read is slow, incomplete, fails or times out, stop, report the evidence gap, and refine the search rather than retrying pages. A later explicit user request for another range is a new bounded read; a routine “continue” is not permission to drain the thread.

## What Each Search Matches

- Memory search is semantic: describe the concept. Memories are distilled, so
  exact times, people, and wording live in the source conversation. A result's
  `source_pointer` names that thread and the message range the Memory came
  from. For one bounded CLI read, use the offset and limit from
  `source_pointer.expand` in `nmem --json t show <thread_id> --offset <offset> --limit <limit>`.
  If the hint omits the range, use offset 0 and limit 8. Verify a result
  labeled `anchor_support` (low confidence) there before relying on it.
- Thread search is keyword full-text search, not semantic search: query with
  names, exact words, and distinctive terms, and try a few phrasings when the
  first finds nothing. A `search_guidance` hint lists the query terms no Memory
  contained; they are good thread-search terms. A `thread_evidence` block holds
  a few keyword-matched raw messages; treat them as leads, not conclusions.
