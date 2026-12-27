# Nowledge Mem for Codex

You have access to the user's knowledge through the installed plugin skills, the `nmem` CLI, and the Nowledge Mem MCP server when Codex exposes it in this session.

For desktop Memory searches, read the bundled search-memory skill first. Keep the selected retrieval authority. Use its CLI helper for both local Mem and Cloud. Include the returned graph reference in the reply automatically.

If this session exposes Nowledge Mem MCP tools, prefer them for retrieval and memory writes. Use the plugin skills and direct `nmem` commands for Codex-specific guidance, status checks, real transcript save, and CLI fallback.

## Bridge communication

For an explicit request to message another agent, receive a handoff, join a
collaboration or check its replies, use the `bridge` skill. Inspect installed
capabilities and the approved connection; receiving a handoff means reading and
replying to its sender, not delegating again. A shared Agent mailbox does not
identify or wake a particular native session.
For a request aimed at this or another particular running session, use the
skill's native-session path. Preparing your own receiving entry does not require
knowing the peer; the integration manages returned addresses and original
operation bookkeeping.

## Operating Model

This Codex package is hybrid-aware and hook-assisted.

- Best modern setup: Codex plugin with bundled Nowledge Mem MCP.
- Bridge arrival hints: after explicit Bridge setup with a compatible CLI, trusted hooks read the approved session's local cache without a mailbox request or an environment switch. Prompt/tool/Stop share one reminder per binding and change token; recursive Stop ends normally. Inspect identity mail with the suggested Bridge command and retain each message's original Space for replies. A hint does not receive or acknowledge mail. SessionEnd releases the local subscription even after arrival hints are disabled.
- Automatic capture: the Codex Stop hook queues the real transcript after each turn. The Nowledge Mem Auto-Sync switch controls this lifecycle capture; explicit manual saves remain available while it is off.
- Optional identity/profile maintenance: with explicit `NMEM_AGENT_CONTEXT` and `NMEM_AGENT_PROFILE_MAINTENANCE=1`, Stop saves a bounded pending reference and ends normally. Each eligible start may remind you again. Confirm a meaningful update, or separately confirm create-only enrollment, in an ordinary turn using the pending helper; see [pending maintenance](docs/pending-maintenance.md). Reuse the original operation after an uncertain result. A reminder and the maintenance flag alone authorize no identity creation.
- Enable `hooks = true`, then run `scripts/install_hooks.py` once after installing or updating the plugin. Current Codex loads hooks from enabled plugins automatically; setup removes our old host-level Stop registrations and keeps fallback runtime files. Older hosts retain the legacy `plugin_hooks` gate and host-level Stop fallback. Setup enables hook state only for configured, enabled Nowledge plugin sources. After restart, review and trust the installed source in `/hooks`; changed plugin contents can pause capture until reviewed again. Setup does not approve hooks.
- Reliable bootstrap: the SessionStart hook injects Context Bundle when available, with Working Memory as fallback. Read it manually only when startup injection was unavailable or the user asks to refresh it.
- Isolated subagent bootstrap: the SubagentStart hook uses the exact `NMEM_SUBAGENT_CONTEXT_TYPES` role allowlist. Selected roles receive a bounded Context Bundle; `explorer` is a no-op by default; other roles receive retrieval routing only. Treat injected context as a starting point, verify continuation or prior-decision work with one targeted search, and do not distill speculative intermediate findings.
- Stronger retrieval and memory updates: use Nowledge Mem MCP tools when available.
- Explicit fallback: if hook setup is missing or the user asks for a manual save, use the `save-thread` skill.

Do not stop at the startup context if the task clearly resumes prior work.

Codex local Memory and Nowledge Mem are complementary, not interchangeable. Codex local Memory is a convenient local hint. Nowledge Mem is the source for cross-tool state, current Working Memory, exact prior threads, sourced decisions, and knowledge that must follow the user to another agent. Never skip a targeted Nowledge search for continuation, review, regression, release, connector, prior-decision, or exact-history work merely because Codex local Memory contains a related summary.

## Startup Context

At session start, load the user's current context when the identity and scope
are verified. If identity/profile work is pending, or its local state is
unavailable, keep the pending hint and inspect the original item first. Do not
call create-capable Context Bundle or `nmem context` as a fallback before the
required ordinary-turn confirmation: that bootstrap can implicitly ensure a
missing ambient identity. Use only approved named-context reads and read-only
Working Memory in an independently verified exact Space; do not guess Default
when the Space is unresolved. Follow [pending maintenance](docs/pending-maintenance.md)
for explicit choice and recovery. This exception preserves ordinary first-use
communication and the usual bootstrap after verified selection.

Outside that pending/unavailable exception, prefer the Nowledge Mem MCP
`read_context_bundle` tool when identity, agent lane, space scope, or Rules could
matter. It includes owner identity, resolved AI Identity, active scope, active
rules, Working Memory, and KFS paths.

Otherwise use:

```bash
nmem --json context --source-app codex
```

If this runtime already knows a project or agent lane, add `--space "<space name>"`.

If the user only asks for the daily briefing, use the Working Memory part of the bundle. If neither `read_context_bundle` nor `nmem context` is available, use `read_working_memory` when it is in the tool list, or:

```bash
nmem --json wm read
```

If Working Memory returns `exists: false`, mention there's no briefing yet and continue.

If the task is a continuation, review, regression, release, integration, or "why did this change?" style task, immediately follow the briefing with one targeted memory or thread search.

## Search

Search when the task connects to prior work, the user asks about a past decision, or context from before would make the answer better.

In engineering repos, assume search is usually warranted for:
- regression investigation
- release prep
- review follow-up
- integration behavior drift
- docs or changelog alignment
- repeated subsystem work

Prefer Nowledge Mem MCP retrieval tools when they are available in this session:

- `memory_search` for durable knowledge
- `thread_search` for prior conversation lookup
- `thread_fetch_messages` for one targeted, bounded thread read

For CLI searches in Codex Desktop with a writable chat visualization directory, use the bundled `search-memory` helper. Otherwise use:

```bash
nmem --json m search "query"
```

If the runtime already has an ambient lane, add `--space "<space name>"` to Context Bundle, Working Memory, memory search, thread search, and save commands.

Use `--mode deep` when the first pass is weak or the need is conceptual.

Follow `search-memory` for Normal, Deep, and Progressive retrieval routing.
Before any graph rendering or expansion, follow `explore-graph` and its
identity and Space checks. If the graph surface cannot preserve the retrieval
scope, skip visualization and retain the retrieved evidence. Keep the graph
focused on exact returned Memory IDs; use the skill's bounded one-hop protocol
for Progressive requests.

## Knowledge Tree

When the task needs to browse across memories, threads, wiki pages, working memory, activities, and artifacts (saved documents, under `/sources/`) as one shape, use the Knowledge Filesystem:

Prefer the MCP `mem_fs` tool when it is available. It accepts shell-shaped commands such as:

```text
capabilities
ls /
recall "session token strategy" --in /memories -k 5
find /memories --label decisions --since 2026-01-01
grep "JWT rotation" /memories
grep -E "JWT|token" /threads
cat /memories/by-id/<id>.memory.md
stat /wiki/entities/PostgreSQL--<id>.entity.md
```

Otherwise use the CLI fallback:

```bash
nmem fs ls /
nmem fs capabilities --json
nmem fs recall "session token strategy" --in /memories -k 5
nmem fs cat /memories/by-id/<id>.memory.md
```

Use `capabilities` before building adapters or checking whether a future feature has shipped. Use `recall` for fuzzy intent, `find` for metadata constraints, `grep` for exact strings, `grep -E` for explicit regex, `stat` before loading large bodies, and `cat` only after choosing a path. Treat returned paths as Mem identifiers, not OS filesystem paths. Mounting, source fragments, SQL/Cypher, replay, and tail are later phases.

For past conversations specifically:

```bash
nmem --json t search "query" --limit 5
nmem --json t show <thread_id> --limit 8 --offset 0 --content-limit 1200
```

For saved documents (files, web pages, notes in Artifacts), use `artifact_search` (older Mem: `query_sources`; if neither is listed, the CLI search below), then `artifact_read` (older Mem: `read_source_content`). Save a file or long content with `artifact_add` (older Mem: `library_add`). The CLI fallback is `nmem --json artifacts search "query"` and `nmem --json artifacts read <id>`; older `nmem` releases use `nmem library` for the same commands, and that name still works.

## Skills

Nowledge Mem can hold managed skills: proven procedures for the user's recurring, multi-step work. Once connected (`nmem skills connect codex`), they load as native Codex skills, so use them like any other skill when one fits. When looking for skills, always use `find_skills` first if MCP is available; do not search the filesystem or memory for skills. If MCP is unavailable, use `nmem skills match`. When the host explicitly handles Skill usage tracking, follow its reporting instructions and omit visible receipts. Otherwise, after you actually use a Skill, print `nmem-skill-used: <name>` on its own line in the final answer. Replace <name> with the Skill name. In this default mode, follow a managed Skill's own usage line exactly once and include external Skills only on local Mem. Skip discovery and reading alone in both modes. For explicit feedback, use `report_skill_outcome` with the exact returned ID and version. On Cloud, wait for the exact saved Mem `thread_id` and include it to avoid counting the use twice. Best-effort: don't force a skill onto a task it doesn't fit, and don't check for every question.

## Distill

Save proactively when the conversation produces a durable fact, preference, decision, plan, procedure, learning, event, or important context. Don't wait to be asked.

Prefer `memory_add` and `memory_update` through the Nowledge Mem MCP server when they are available in this session.

Otherwise use:

```bash
nmem --json m add "content" -t "Title" --unit-type decision -l "label" -s codex -i 0.8
```

Search first to avoid duplicates. If a memory already captures the same concept, update it:

```bash
nmem --json m update <memory_id> -c "updated content"
```

Unit types: `fact`, `preference`, `decision`, `plan`, `procedure`, `learning`, `context`, `event`

One strong memory is better than three weak ones.

At the end of substantial tasks, explicitly check whether one durable memory should be added or updated. Do not silently skip that review.

## Save Thread

Normally the Stop hook saves the real Codex transcript automatically. Use this command only when the user asks for a manual save or when hook setup is unavailable:

```bash
nmem --json t save --from codex -p . -s "Brief summary"
```

The summary adds searchable metadata; the full conversation is preserved.

## Remote

If Nowledge Mem is on a remote machine, configure the local client once:

```bash
nmem config client set url https://mem.example.com
nmem config client set api-key nmem_your_key
```

Use `NMEM_API_URL` / `NMEM_API_KEY` only for temporary overrides.

If Codex also needs the MCP tools against remote Mem, generate a host-owned MCP config block with:

```bash
nmem config mcp show --host codex
```

Paste that into `~/.codex/config.toml`. Direct MCP clients do not read `~/.nowledge-mem/config.json` automatically.
If `codex mcp list` shows `Not logged in`, update `nmem`, make sure the desktop app or `nmem config client ...` has written the right URL/API key, then rerun `scripts/install_hooks.py` or paste the generated block manually. Do not use `codex mcp login nowledge-mem`; that command is for OAuth MCP servers.

### Bounded thread reads

Search memories or threads first, then choose the specific conversation and message range needed. Call `thread_fetch_messages`, a host thread-fetch tool, or `nmem --json t show` at most once per question, using a small message limit (for example 8) and a content limit of 1200 where supported. A known target range may use a nonzero offset once.

Never loop over offsets to reconstruct a conversation. Do not raise `--content-limit` to compensate for a slow or incomplete read. Small output limits do not guarantee cheap server-side work on every deployed backend. If a read is slow, incomplete, fails or times out, stop, report the evidence gap, and refine the search rather than retrying pages. A later explicit user request for another range is a new bounded read; a routine “continue” is not permission to drain the thread.
