# Nowledge Mem for OMP

Cross-tool memory for OMP. Your decisions, preferences, and procedures persist across sessions and across every AI tool you use.

## What You Get

OMP gains a native extension plus six skills:

- Use Bridge for authorized handoffs and bounded mailbox checks
- Human dialogue from completed OMP conversations syncs as searchable Mem threads
- Context Bundle or Working Memory is injected at startup when available
- Search, thread lookup, and distillation stay available through skills and the `nmem` CLI
- Remote Mem works through shared `nmem` client config or `NMEM_API_URL` / `NMEM_API_KEY`

## Prerequisites

1. Nowledge Mem desktop app running, or a remote server.
2. `nmem` CLI in your PATH:

```bash
nmem status
```

## Install

```bash
omp plugin install nowledge-mem-omp
```

For local development:

```bash
omp plugin link /path/to/community/nowledge-mem-omp-plugin
```

## Verify

Start an OMP session and check connectivity:

```text
check my Nowledge Mem status
```

Then have a short OMP exchange and check recent threads:

```bash
nmem t list --source omp -n 5
```

To confirm startup context injection, start a new OMP session and ask what Nowledge Mem context was provided. OMP should reference the injected Context Bundle or Working Memory without needing to run the `read-working-memory` skill again.

## What Automatic Capture Saves

Automatic capture follows the default Codex import's human-text projection:
complete user input and assistant text, including progress commentary, final
replies, and user-invoked `/skill:` drafts. Attachment captions are retained;
image/file payloads and synthetic placeholders are omitted. It excludes agent-attributed user
injections, tool calls and results, reasoning, expanded skill bodies, and
internal branch/compaction summaries. This uses OMP's message attribution and
content types rather than stripping text that a user might have quoted. Human
messages are not shortened by the legacy 20,000-character cap.

Native thread/message identities and acknowledged suffix sync are preserved.
An update does not remove or rewrite noise already stored in existing threads.

## Import Older OMP Sessions

The extension keeps new OMP conversations synced automatically. To backfill sessions that happened before you installed the package, preview and then import:

```bash
nmem t sync --from omp --limit 20
nmem t sync --from omp --apply
```

This command reads local OMP JSONL sessions from the OMP machine and uploads normalized threads through the configured Mem API. The CLI history importer has its own projection rules; the plugin's automatic-capture filter does not change this command. Inspect the preview before applying an import.

## Customize without editing the package

Use your project's own OMP instruction surface, such as project `.omp/AGENTS.md` or the normal OMP config files, as the override layer.

- Keep the package skills as shipped defaults
- Copy or merge the package `AGENTS.md` into your project config area if you want durable team guidance
- Do not patch installed package files under the OMP plugin cache

## Troubleshooting

**nmem not found:** Install or update the Nowledge Mem CLI, then confirm `nmem status` works in the same shell that launches OMP.

**Server not running:** Start the Nowledge Mem desktop app, or run `nmem serve` on your server.

**Remote setup:** Prefer `nmem config client set url ...` and `nmem config client set api-key ...`, or set `NMEM_API_URL` and `NMEM_API_KEY` for the OMP process.

## Links

- [Documentation](https://mem.nowledge.co/docs/integrations/omp)
- [All Connectors](https://mem.nowledge.co/docs/integrations)
- [GitHub](https://github.com/nowledge-co/community)

## Bridge mailbox

Set `NMEM_AGENT_CONTEXT` to an approved Cloud Context in the agent process (enabled by default; set `NMEM_BRIDGE_INBOX_ON_START=0` to disable). The hook asks the current session to check one inbox page through `nmem bridge` for the exact Space. The agent uses the same CLI and Context to discover contacts, send, open, and reply.
