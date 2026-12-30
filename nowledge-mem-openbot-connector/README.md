# Nowledge Mem for OpenBot

OpenBot (`openbot-hub/openbot`) is a local-first desktop AI agent workspace with
support for MCP connectors and per-agent external memory sources. Nowledge Mem
connects to OpenBot in two layers today:

- a `nowledge-mem` streamable HTTP MCP server generated via `nmem`
- a bundled `nowledge-mem` Skill and behavioral guide for multi-agent OpenBot
  workspaces (Context Bundle / Working Memory startup reads, targeted recall,
  dedup-guarded saves, and `space_id` routing)

This connector does not publish an npm package today. Automatic context
injection, pre-send auto-recall, and live thread capture are being tracked
alongside native `AgentMemorySource` provider support upstream in
`openbot-hub/openbot`.

## Install

Make sure Nowledge Mem is running, then generate the OpenBot MCP config from the
same client settings used by `nmem`:

```bash
nmem status
nmem config mcp show --host openbot
```

In OpenBot, add a custom MCP server named `nowledge-mem` using the generated URL
and headers.

### Local desktop Mem

```text
http://127.0.0.1:14242/mcp
```

### Access Anywhere or self-hosted HTTPS

Configure your remote endpoint and API key first, then regenerate the snippet:

```bash
nmem config client set url https://your-mem-server
nmem config client set api-key nmem_...
nmem config mcp show --host openbot
```

Pass the generated `Authorization: Bearer <api-key>` header (alongside
`X-Nmem-Space-Protocol: exact-v1` and `APP: OpenBot`). Never commit or share the
rendered snippet with a live API key.

### Space isolation for multi-agent workspaces

Pass `--space-id` when generating per-agent configs so each OpenBot agent stays
in its intended Mem Space:

```bash
nmem config mcp show --host openbot --space-id "Research Agent"
```

When you omit `--space-id`, reads use your key's allowed scope and writes land
in your default/personal lane. For multi-agent setups, keep one dedicated Mem
Space (or AI Identity via `agent_id`) per durable role instead of collapsing all
agents into one shared profile.

## Add the OpenBot Skill & Behavior Guidance

Load the bundled Skill directory in OpenBot (or any Agent Skills-compatible
loader):

```text
nowledge-mem-openbot-connector/skills/nowledge-mem/SKILL.md
```

If your OpenBot build only accepts plain system instructions per agent, copy
[`guide.md`](guide.md) into that agent's instructions instead.

## Thread Capture Boundary

Today, MCP tools can search memories, read Context Bundle / Working Memory,
save durable memories, and search/read threads that already exist in Mem. MCP
alone does not automatically import OpenBot's local conversation database or
transcript files.

- For exact transcript capture inside OpenBot, do **not** label another
  runtime's transcript as `source=openbot`; keep `source_app` as the runtime
  that actually produced the conversation.
- Use a durable Mem AI Identity (for example `agent_id=openbot-research`) only
  when an OpenBot agent represents a persistent role.
- Native `AgentMemorySource` integration (automatic startup context, bounded
  pre-send recall, and live thread capture with `sourceThreadId` linkage) is
  being coordinated upstream with `openbot-hub/openbot`.

## Verify

1. Run `nmem status` and confirm Nowledge Mem is reachable.
2. In OpenBot, confirm the `nowledge-mem` MCP server reports healthy.
3. Ask an agent to read your Context Bundle (`read_context_bundle`) or Working
   Memory (`read_working_memory`) and confirm it returns your active context.
4. For multi-agent Space setups, confirm a test save with `space_id` lands in
   the expected Space and stays absent from unrelated Spaces.
