# CLAUDE.md - Nowledge Mem Alma Plugin

This file is a practical continuation guide for future agent sessions working on
`community/nowledge-mem-alma-plugin`.

## Scope

- Plugin target: Alma local plugin system
- Runtime: plain ESM (`main.js`), no build step
- Shared sync logic: checked-in ESM at `generated/plugin-core`; regenerate from the Community root rather than editing it.
- Memory backend: direct HTTP to Nowledge Mem API (default `http://127.0.0.1:14242`). CLI (`nmem`) is only used for diagnostic in the status tool.

## Current Implementation (v0.7.18)

- Registers 13 tools. Prior releases were observed installed and activated in Alma; that evidence does not qualify this candidate's live host acceptance.
- Thread sync uses three hooks: `willSend` (user msg + recall), `didReceive` (AI response + idle timer), `thread.activated` (flush on switch).
- The plugin ships a native Alma Skill at `skills/nowledge-mem/SKILL.md`; it is supplementary guidance on top of tools/hooks.
- Thread IDs are deterministic: `alma-{sha1(almaThreadId)[:12]}`. Survives plugin restarts, LRU eviction, and Alma relaunches. First flush tries append (thread may exist from prior session), falls back to create.
- Captured text comes only from canonical `context.chat.getMessages()` records; hooks coordinate rereads and recall, never supply fallback saved text.
- Titles resolved at flush time via `context.chat.getThread()` with 4-strategy fallback.
- Hook registration: `context.events ?? context.hooks` (canonical API first).
- Thread buffer LRU eviction at 20 entries; pending capture remains in draining buffers with its timer. Background and completion-event reads do not select a thread. Capture setting changes retire both reads and timers from the old generation.
- Main unresolved UX issue is often chat tool allowlist/routing (session-level),
  not plugin registration.
- Tool contracts were normalized in recent passes:
  - search-style: `{ ok, type, query, total, items, raw }` — items may include `sourceThreadId`
  - singleton-style: `{ ok, item, ... }` — show includes `sourceThreadId` when available
  - store: `{ ok, item, summary }` or `{ ok, skipped, reason, existingId, similarity }`
  - delete-style: `{ ok, id, [cascade], notFound, item? }`
  - status: `{ ok, status:{ connectionMode, apiUrl, apiKeyConfigured, cliAvailable, cliCommand, serverConnected, serverError, settings } }`
  - errors: `{ ok:false, error:{ code, operation, message } }`

## Files That Matter

- `main.js`: tool registration, hooks, nmem client, validation/error mapping
- `session-delta.js`, `sync-lifecycle.js`, `sync-outbox.js`, `thread-sync-timeout.js`: sync planning, cancellation, persistence, and timeout policy
- `manifest.json`: plugin metadata + contributed tools + settings schema
- `README.md`: user-facing behavior, response contract examples
- `skills/nowledge-mem/SKILL.md`: native Alma Skill policy for better tool-calling
- `alma-skill-nowledge-mem.md`: legacy copy/paste skill policy for older manual setups
- `CHANGELOG.md`: versioned changes

## Tool Inventory

Registered IDs (plugin-qualified at runtime as `nowledge-mem.<id>`):

- `nowledge_mem_query`
- `nowledge_mem_search`
- `nowledge_mem_store`
- `nowledge_mem_show`
- `nowledge_mem_update`
- `nowledge_mem_delete`
- `nowledge_mem_context_bundle`
- `nowledge_mem_working_memory`
- `nowledge_mem_status`
- `nowledge_mem_thread_search`
- `nowledge_mem_thread_show`
- `nowledge_mem_thread_create`
- `nowledge_mem_thread_delete`

## Hooks

- `chat.message.willSend`: reread canonical stored records + recall injection
- `chat.message.didReceive`: reread canonical stored records + start 7s idle timer; missing events are recovered by bounded pending-turn rereads
- `thread.activated`: flush previous thread immediately on switch
- Quit hooks (`app.willQuit`, `app.will-quit`, `app.beforeQuit`, `app.before-quit`): safety net flush

## Settings (manifest + `context.settings`)

- `nowledgeMem.recallPolicy` (default `balanced_thread_once`)
- `nowledgeMem.autoCapture` (default `true`) — enables live thread sync via willSend/didReceive/thread.activated hooks
- `nowledgeMem.autoCaptureExcludedThreadIds` (default `""`) excludes exact Alma Thread IDs from automatic capture and retains queued data for future opt-in.
- `nowledgeMem.maxRecallResults` (default `5`, clamp 1-20)
- `nowledgeMem.apiUrl` (default `""`, empty = local `http://127.0.0.1:14242`)
- `nowledgeMem.apiKey` (default `""`, sent via `Authorization: Bearer` header, never logged)

## Ground Truth Debug Checklist

When user says "tools not visible/callable", do this before changing code:

1. Plugin API state:
   - `curl -s http://localhost:23001/api/plugins/nowledge-mem | jq`
2. Confirm `enabled: true`, expected `version`, and `manifest.contributes.tools`.
3. Confirm session tools attached to thread:
   - `curl -s http://localhost:23001/api/threads/<thread_id> | jq '.tools'`
4. If thread lacks `nowledge-mem.*`, this is often a chat mode/tool allowlist issue.
5. Check Alma logs (`scope_v3.json`) for:
   - `Registered tool: nowledge-mem.nowledge_mem_*`

Do not assume registration failed if ToolSearch can discover names.

## Local Smoke Commands

```bash
node --check main.js
node -e "JSON.parse(require('fs').readFileSync('manifest.json','utf8'));console.log('manifest ok')"
curl -s http://127.0.0.1:14242/health | head -c 200   # Verify API is reachable
curl -s 'http://127.0.0.1:14242/memories/search?q=alma&limit=3'   # Test search (param is `q`, not `query`)
```

## Reinstall / Reload in Alma

```bash
mkdir -p ~/.config/alma/plugins/nowledge-mem
cp manifest.json main.js agent-bridge-startup.mjs session-delta.js sync-lifecycle.js sync-outbox.js thread-sync-timeout.js package.json README.md CHANGELOG.md alma-skill-nowledge-mem.md ~/.config/alma/plugins/nowledge-mem/
cp -R skills generated ~/.config/alma/plugins/nowledge-mem/
osascript -e 'tell application "Alma" to quit' || true
node -e "const fs=require('fs');const p=process.env.HOME+'/Library/Application Support/alma/plugin-cache';if(fs.existsSync(p))for(const f of fs.readdirSync(p))if(f.endsWith('.mjs'))fs.unlinkSync(p+'/'+f)"
open -a Alma
```

## Known Constraints

- Some chat sessions expose only a fixed builtin tool set (e.g., ToolSearch/Bash/etc.).
  In those sessions plugin tools are not callable even when plugin is enabled.
- Tool invocation quality depends on model routing. `nowledge_mem_query` exists to
  reduce multi-step ToolSearch loops.

## Key v0.6.0 Features

- **sourceThreadId**: Search/show/query results include thread provenance for distilled memories.
  The agent can chain `sourceThreadId` → `nowledge_mem_thread_show` for one small targeted message range.
- **Structured save**: `nowledge_mem_store` supports `unit_type`, `event_start`, `event_end`,
  `temporal_context` for richer knowledge graph nodes.
- **Save dedup**: Before saving, searches for near-identical existing memories. Blocks at >=90% similarity.
- **Targeted thread read**: `nowledge_mem_thread_show` accepts `offset` for a single targeted read.
  Returns `totalMessages`, `hasMore`, `returnedMessages` metadata.
- **Thread source filter**: `nowledge_mem_thread_search` accepts `source` to filter by platform.
- **Behavioral guidance**: Recall injection includes proactive save nudge + sourceThreadId awareness.

## Alma Hook Availability

All three hooks were observed in Alma with plugin v0.6.15; that historical observation does not guarantee every event on every provider. Alma 0.4.337 reportedly omits `didReceive` when usage is absent:
- `chat.message.willSend` — fires before user message is sent. Input: `{threadId, content, model, providerId}`.
- `chat.message.didReceive` — fires after AI response. Input: `{threadId, response: {content, usage?}, pricing?}`.
- `thread.activated` — fires on thread switch. Input: `{threadId, title?}`.

**Key pattern**: Read stored records with stable IDs and outer `createdAt` timestamps via `context.chat.getMessages()`. If a read returns no records, later activity and bounded idle rereads retry capture. Pending turns back off from 7 seconds to a maximum 30-second interval, stop after 10 minutes with a warning, and retain the outbox for later activity. The optional `captureRetryUntil` wall-clock deadline is journaled with the cutoff/anchor before the host read. Startup reuses its remaining budget; expired and legacy records receive one read, and live activity renews the window. `willSend` journals the last captured ID and cutoff before the host read so storage visibility delayed beyond the initial read or across restart does not end recovery early. Completed records omit the optional waiting anchor. Never substitute hook input or transformed recall output for stored text. Persist the capture cutoff and IDs so restart and eviction cannot duplicate older messages.

## Known Limitations

1. **Skill file is supplementary** — Alma reads native `SKILL.md` folders, and the plugin now ships `skills/nowledge-mem/SKILL.md`. If Alma does not surface the bundled skill from the plugin package, users can copy it to `~/.config/alma/skills/nowledge-mem/SKILL.md` and refresh Skills. The plugin still injects core behavioral guidance via the `chat.message.willSend` hook, so memory tools and thread sync do not depend on the Skill.
2. **`recallPolicy` live reload is incomplete** — `recallInjectionEnabled` and `recallFrequency` are `const` computed once at activation. If the user changes `recallPolicy` at runtime via `onDidChange`, the hook registration state doesn't change. Fix requires disposing and re-registering the hook.

## Recommended Next Improvements

Only implement if needed; verify with runtime evidence first.

1. Add test fixture script to validate response shape per tool automatically.
2. Add explicit telemetry fields for hook outcomes (`recallUsed`, `captureSavedThreadId`) in logs.
3. Fix live `recallPolicy` reload by moving hook registration logic into a function that can be torn down and re-created on settings change.

## HTTP API Parameter Mapping

The plugin talks directly to the Nowledge Mem HTTP API. Parameter names must match exactly (FastAPI silently ignores unknown query params). Key mappings:

| Operation | Plugin param | HTTP API param | Notes |
|-----------|-------------|---------------|-------|
| Memory search | `q` | `q` | NOT `query` (thread search uses `query`) |
| Memory search | `labels` | `labels` | NOT `filter_labels` |
| Memory search | `time_range` | `time_range` | Accepts `today/week/month/year`. NOT `event_date_from` (which expects `YYYY-MM-DD`) |
| Thread search | `query` | `query` | Thread search DOES use `query` |
| Thread append | path `{thread_id}` | `thread_id` | Human-readable ID, not UUID |

When modifying API calls, always verify parameter names against the backend endpoint signatures in `nowledge-graph-py/src/nowledge_graph_server/api/routers/`.

## Cache Safety

- Alma's only injection point is `chat.message.willSend` which modifies **user message content**. This is user-message space, NOT system-prompt space — it does not break Anthropic's system prompt cache.
- However, avoid embedding per-turn variance (timestamps, random IDs) in injected content. Removed `generated_at` in 0.6.4.
- `balanced_thread_once` limits injection to once per thread, which is the best mitigation available given Alma's API constraints.
- If Alma adds a system-level injection API in the future, migrate to it.


## Non-Goals / Avoid

- Do not add external dependencies (keep plugin self-contained).
- Do not reintroduce plugin command/slash UX unless Alma API guarantees consistent behavior.
- Do not assume missing tool calls imply missing plugin registration.

### Bounded thread reads

Search memories or threads first, then choose the specific conversation and message range needed. Call `thread_fetch_messages`, a host thread-fetch tool, or `nmem --json t show` at most once per question, using a small message limit (for example 8) and a content limit of 1200 where supported. A known target range may use a nonzero offset once.

Never loop over offsets to reconstruct a conversation. Do not raise `--content-limit` to compensate for a slow or incomplete read. Small output limits do not guarantee cheap server-side work on every deployed backend. If a read is slow, incomplete, fails or times out, stop, report the evidence gap, and refine the search rather than retrying pages. A later explicit user request for another range is a new bounded read; a routine “continue” is not permission to drain the thread.
