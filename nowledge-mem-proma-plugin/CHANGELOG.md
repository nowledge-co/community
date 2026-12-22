## [0.1.13] - 2026-12-21

- Sync shared Bridge startup helper (`agent_bridge_startup.py`) with automatic Cloud session preparation and silent gating (#1277).

# Changelog — nowledge-mem-proma-plugin

## [0.1.12] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.11] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.1.10] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.1.9] - 2026-11-20

- Add opt-in startup guidance for the approved Bridge Agent mailbox.

## [0.1.8] - 2026-11-14

- Send a truthful versioned NowledgeMem-Proma User-Agent on direct HTTP fallback requests so Cloudflare does not mistake session sync for a default urllib client. Covers Cloud and Access Anywhere without changing authentication or server security rules.

## [0.1.7] - 2026-11-12

- Refuse HTTP redirects on authenticated API requests, preserving the configured
  credential and transcript destination.

## [0.1.6] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

## Unreleased

- Lifecycle capture now durably enqueues the exact Proma session before parsing
  it, removing complete JSONL reads from the hook's blocking path.
- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## 0.1.5 (2026-07-31)

- Make Proma MCP examples explicit about `"enabled": true`, which recent Proma builds require before they inject the MCP server or mark Nowledge Mem hooks as active.
- Align packaged hook commands with Proma's `PROMA_NOWLEDGE_MEM_ENABLED` gate while keeping older Proma builds working when that variable is absent.
- Document the split between Proma Agent hook capture and Proma Chat history import through `nmem t sync --from proma --apply` / the Mem Agent Sessions view.

## 0.1.4 (2026-07-02)

- Hide the child console window when the Proma startup/asyncRewake hook reads Nowledge Mem context through `nmem` on Windows.

## 0.1.3 (2026-06-22)

- Add optional `PROMA_ALLOWED_WORKSPACES` filtering to `save-to-nmem.py` for multi-workspace Proma users. Leaving it unset keeps the previous behavior and syncs every workspace; setting a comma-separated list such as `default,research` skips other workspaces with a log entry.
- Use `$HOME/.proma` and `python3` in the packaged `hooks/hooks.json` commands instead of relying on a `PROMA_HOME` environment variable. Proma v0.13.0 does not set `PROMA_HOME` for SDK hook commands by default, so copied hook templates now work without extra shell environment setup.
- Document Proma v0.13.0's built-in Nowledge Mem setup card as the easiest starting point, while keeping this package as the canonical hook/script source.

## 0.1.2 (2026-06-13)

- Align hooks with current Proma builds: install into `~/.proma/sdk-config/.claude/settings.json`, copy scripts to `~/.proma/scripts/`, and read transcripts from `~/.proma/sdk-config/projects/**/<session-id>.jsonl`.
- Add `UserPromptSubmit` capture for near-real-time thread sync, with `Stop` remaining as the fallback save.
- Replace stdout-only startup context with an idempotent Nowledge Mem block in Proma's workspace `CLAUDE.md`, preserving user-authored content and `CLAUDE.md.template`.
- Add `Stop` asyncRewake Working Memory refresh for live context reminders after assistant turns.
- Keep local/remote nmem config support and legacy `~/.proma/agent-sessions/` transcript fallback.

## 0.1.1 (2026-06-06)

- SessionStart now loads Context Bundle when available, then falls back to Working Memory. Proma receives identity, active scope, active rules, and current priorities on newer Nowledge Mem installs without losing compatibility with older `nmem` clients.

## 0.1.0 (2026-05-12)

- Initial Proma integration
- MCP server configuration template (`mcp.json` with `"servers"` key)
- Stop hook: automatic session capture via `save-to-nmem.py`
- SessionStart hook: Working Memory injection via `read-working-memory.py`
- 5 standard skills: `read-working-memory`, `search-memory`, `distill-memory`, `save-thread`, `status`
- Proma session JSONL parser (dedup by UUID, extract text from content blocks)
- nmem REST API client (reads credentials from `~/.nowledge-mem/config.json`, supports local mode without an API key)
- Repeated Stop hook runs append to the existing Proma thread with deduplication
- `uvx` fallback for nmem CLI discovery (per plugin development guide)
- Static contract tests (`tests/plugin_e2e/test_proma_plugin.py`)
- Graceful fallback: hooks silent on error, skills available as manual alternative
