# Nowledge Mem

Use Nowledge Mem when prior decisions, preferences, project history, or durable
context can improve the answer across OpenBot agents.

## When To Read

- At the start of continuation work or multi-agent handoffs, read Context
  Bundle (`read_context_bundle`). Use Working Memory (`read_working_memory`)
  for a lighter daily briefing or when Context Bundle is unavailable.
- Before architecture, release, integration, or debugging decisions, run a
  targeted memory search (`memory_search`).
- When the user asks about past conversations, use `thread_search`. Read a
  specific thread (`thread_fetch_messages`) at most once per question with a
  small message range. Never loop over offsets or raise limits to drain a
  thread; if the result is incomplete or slow, report the evidence gap and
  refine the search.

## Space Isolation

- In multi-agent OpenBot workspaces, keep each agent scoped to its configured
  `space_id` (passed via MCP header `X-Nmem-Space-Id` or explicit tool
  argument).
- Do not mix facts from unrelated project Spaces unless the user explicitly
  asks for cross-Space recall.

## When To Save (With Dedup Guard)

Save proactively when the conversation produces a durable fact, preference,
decision, plan, procedure, learning, or event. Do not wait to be asked.

Before saving:
1. Search Mem for a close existing match (`memory_search`).
2. If an existing memory already captures >=90% of the same fact, update it
   instead of creating a duplicate.

Good saves are concrete:

- "We chose X because Y; revisit if Z changes."
- "For this project, run A before B."
- "The user prefers C for this kind of work."

Avoid saving pleasantries, temporary narration, command output, secrets, or
unsettled guesses.

## OpenBot Threads

The Nowledge Mem MCP server can search and read saved threads, but it does not
automatically import OpenBot's own conversation database today. Keep
`source_app` accurate for any transcript imported from another runtime, and use
a Mem AI Identity such as `agent_id=openbot-research` only for a durable role.
