---
name: nowledge-mem
description: Use Nowledge Mem in OpenBot multi-agent workspaces for Context Bundle startup reads, targeted recall, bounded thread inspection, dedup-guarded memory saves, and Space isolation.
---

# Nowledge Mem for OpenBot

Use Nowledge Mem as the shared external memory layer for OpenBot agents.

## First Move

At the start of work that depends on owner identity, active rules, Space scope,
recent priorities, or prior decisions, call `read_context_bundle`.

Use `read_working_memory` only when you need a lighter daily briefing or when
`read_context_bundle` is unavailable. If Context Bundle was already loaded and
includes Working Memory, do not reload Working Memory unless the user asks or
the active Space/role changed.

## Retrieval

- Use `memory_search` for focused memory retrieval before making architecture,
  release, integration, or debugging decisions.
- Use `thread_search` when the user is asking about prior conversation history.
- When a memory includes `sourceThreadId`, inspect that original thread with
  `thread_fetch_messages` before making strong claims.

### Bounded thread reads

Call `thread_fetch_messages` or `nmem --json t show` at most once per question,
using a small message limit (for example 8) and a content limit of 1200 where
supported. A known target range may use a nonzero offset once.

Never loop over offsets to reconstruct a conversation. Do not raise
`--content-limit` or message limits to compensate for a slow or incomplete
read. If a read is slow, incomplete, fails, or times out, stop, report the
evidence gap, and refine the search rather than retrying pages. A later
explicit user request for another range is a new bounded read.

## Space & Multi-Agent Routing

- Pass your assigned `space_id` explicitly when the MCP server does not bind
  `X-Nmem-Space-Id` for the active agent.
- Preserve distinct Mem AI Identities (`agent_id`) only for persistent OpenBot
  roles; do not collapse distinct agents into one profile or invent fake
  `source_app` values.
- On handoffs between OpenBot agents, save concrete decisions, constraints, and
  open risks to the shared project Space so the next agent can pick them up via
  `memory_search` or `read_context_bundle`.

## Saving (With Dedup Guard)

Save durable knowledge proactively when the conversation produces:

- decisions
- user preferences
- debugging conclusions
- workflow agreements
- plans that should survive the current session
- verified project facts

Before creating a new memory:
1. Run `memory_search` with the core topic.
2. If an existing memory already captures >=90% of the same fact or decision,
   update it instead of writing a duplicate.

Choose `unit_type` deliberately: `decision`, `learning`, `preference`,
`fact`, `plan`, `procedure`, `context`, or `event`. Never save pleasantries,
raw command logs, credentials, API keys, or unsettled guesses.

## If MCP Tools Are Unavailable

If MCP tools are not exposed in the current session, use Bash with `nmem` when
available:

```bash
nmem --json context --source-app openbot
nmem --json m search "<query>" -n 5
nmem --json t search "<query>" -n 5
nmem --json t show <thread_id> --limit 8 --offset 0 --content-limit 1200
nmem --json m add "<content>" -t "<title>" --unit-type decision
```

If neither MCP tools nor `nmem` are available, state the blocker and ask for
one concrete enablement step (for example enabling the `nowledge-mem` MCP
server or checking `nmem status`).

## Response Contract

When memory affected the answer, include a short source line:

- `Source: memory_search`
- `Source: memory_search + get_memory_by_id`
- `Source: thread_search + thread_fetch_messages`
- `Source: read_context_bundle`
- `Source: nmem CLI`
