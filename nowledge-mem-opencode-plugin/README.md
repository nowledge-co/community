# Nowledge Mem for OpenCode

> Cross-tool knowledge, accessible in every OpenCode session. Your decisions, procedures, and context travel with you.

Nowledge Mem gives OpenCode access to knowledge from all your other AI tools: insights from Claude Code, Cursor, Codex, Gemini, ChatGPT, and every other environment you work in. One knowledge graph, available everywhere.

## What you get

- **Start every session informed.** The plugin can load your Context Bundle at session start: owner identity, AI Identity, active space, active rules, and Working Memory.
- **The agent searches for you.** When past context would improve the answer, OpenCode finds it through your knowledge graph without being asked.
- **Insights stick around.** Key decisions and learnings are saved to Nowledge Mem, ready for any future session in any tool.
- **Sessions are captured automatically.** When OpenCode goes idle after a turn, the plugin saves the conversation as a searchable Mem thread.
- **Resumable handoffs.** Save structured session summaries that any future session in any tool can pick up from.

## Prerequisites

1. **Nowledge Mem desktop app** running (or the server accessible on port 14242)
2. **`nmem` CLI** on your PATH. In Nowledge Mem go to **Settings > Developer Tools > Install CLI**, use `pip install nmem-cli`, or on Arch Linux use `yay -S nmem-cli` / `paru -S nmem-cli`
3. **OpenCode 2.x** installed. This release targets the OpenCode v2 plugin API.

```bash
nmem status        # Nowledge Mem is running
opencode --version # OpenCode is available
```

## Setup

Check `opencode --version` first. Use the global command for your installed major.
For OpenCode 2.x:

```bash
opencode plugin add opencode-nowledge-mem
```

OpenCode 2 manages global package plugins by default. For manual setup, merge
this entry into your global config, preserving other settings and plugins:

```json title="~/.config/opencode/opencode.json"
{
  "plugins": ["opencode-nowledge-mem"]
}
```

Restart OpenCode to load the plugin.

### OpenCode 1.x

Version `0.4.0` and newer require OpenCode 2.x. On OpenCode 1.x, pin the last
v1-compatible release and install it globally:

```bash
opencode plugin opencode-nowledge-mem@0.3.10 --global
```

On OpenCode 1.x, the package follows `plugin` directly; there is no `add`
subcommand. Keep the version pin so an update cannot install the incompatible
0.4.x implementation. The equivalent global config uses the v1 `plugin` key:

```json title="~/.config/opencode/opencode.json"
{
  "plugin": ["opencode-nowledge-mem@0.3.10"]
}
```

## Verify

Start a new OpenCode session and ask:

> What was I working on recently?

OpenCode should call `nowledge_mem_context_bundle` when full startup context matters, or `nowledge_mem_working_memory` as the lightweight fallback, then return your current context. If Mem is not running, you will see a connection error in the tool output.

## Update

OpenCode 2.x updates the global package with:

```bash
opencode plugin update opencode-nowledge-mem
```

OpenCode 1.x reinstalls its compatible release with:

```bash
opencode plugin opencode-nowledge-mem@0.3.10 --global --force
```

To pin an OpenCode 2 release, merge this entry into the global config:

```json title="~/.config/opencode/opencode.json"
{
  "plugins": ["opencode-nowledge-mem@0.4.14"]
}
```

## Choose automatic context guidance

Plugin 0.4.9 adds a server/project option. The default is `automatic`: the
plugin adds its usual context and recall guidance. To omit that guidance,
configure the plugin entry with `sessionContext: "off"`:

```json
{
  "plugins": [
    {
      "package": "opencode-nowledge-mem@0.4.14",
      "options": { "sessionContext": "off" }
    }
  ]
}
```

Edit the entry that loads this plugin in the relevant OpenCode server/project
configuration. The effective configuration must contain a single active
declaration of this plugin, including global, project and auto-discovered
entries. Adding a second project entry does not override a global entry's
options: OpenCode rejects duplicate server plugin IDs. Move or update the
existing declaration rather than adding a duplicate. This option belongs to
the loaded server/project plugin instance, not an individual Desktop tab.
Keep the version pin: older plugin versions do not implement this option.
Only `automatic` and `off` are accepted. The choice takes effect when OpenCode
loads the plugin. It does not change an already assembled conversation.

With `off`, the plugin omits its context hook guidance and gives the context,
Working Memory and search tools manual-use descriptions. All tools remain
available. Explicit reads, fallback reads and read-before-save workflows can
still return personal context. This option does not filter data or enforce
access permissions, and it does not change other plugins, MCP connections,
project instructions or previously loaded context.

Capture remains independent: `NMEM_OPENCODE_AUTO_SYNC=false` disables automatic
transcript capture, while `sessionContext` controls guidance. A Space is a
routing choice, not a filter for the global profile.

If the model must receive no Mem content, disable the whole plugin in the
configuration used by its OpenCode server and check other Mem connections.
OpenCode 2 supports the plugin's ID in its ordered `plugins` controls:

```json
{ "plugins": ["-nowledge-mem"] }
```

Check the effective configuration and start a fresh session: plugin lists from
global and project configs are combined, and later entries can re-enable an ID.
OpenCode Desktop's plugin UI switch disables only the desktop UI, not the server
plugin. See [OpenCode's plugin controls](https://opencode.ai/v2/docs/plugins/).

## Tools

| Tool | What it does |
|------|-------------|
| `nowledge_mem_context_bundle` | Read startup context: owner identity, AI Identity, active space, active rules, Working Memory, and KFS paths. |
| `nowledge_mem_working_memory` | Read today's Working Memory: focus areas, priorities, recent activity. |
| `nowledge_mem_search` | Search knowledge from all your tools. Supports label, date, and deep mode filters. |
| `nowledge_mem_save` | Save a decision, insight, or preference so any tool can find it. |
| `nowledge_mem_update` | Update an existing memory with refined information. |
| `nowledge_mem_thread_search` | Search past conversations from any tool. |
| `nowledge_mem_save_thread` | Save the current session as a full conversation thread (SDK extraction + HTTP). |
| `nowledge_mem_save_handoff` | Save a curated handoff summary (lighter, agent-composed). |
| `nowledge_mem_status` | Check Nowledge Mem server connectivity and diagnostics. |

Tools that read, write, or save scoped knowledge accept optional `space` and `space_id` arguments for one-call routing. Use `space_id` when you have checked `nmem --json spaces list`; otherwise pass the exact Space name as `space`. Explicit tool arguments override `NMEM_SPACE` and the shared client config for that call.

## How session capture works

Nowledge Mem captures OpenCode sessions in four complementary ways:

1. **Plugin automatic live capture.** When OpenCode reports `session.execution.succeeded` (or a legacy `session.status=idle` / `session.idle` event), the plugin waits briefly for messages to flush, reads the current session through OpenCode's SDK, and creates or appends the matching `opencode-<sessionID>` thread in Nowledge Mem. This works in local and remote mode because the plugin runs where OpenCode owns the session.

2. **Pre-compaction flush.** Before OpenCode compacts a long session, the plugin saves the current transcript through the same thread path. The normal context hook restores the Nowledge Mem guidance on the next agent-loop request.

Set `NMEM_OPENCODE_AUTO_SYNC=false` to disable completion, idle, and pre-compaction capture; manual `nowledge_mem_save_thread` remains available. Tool calls in captured Threads show their name and status by default, without copying their arguments, output, or error text. If you explicitly want those details, set `NMEM_OPENCODE_CAPTURE_TOOL_DETAILS=true` **before** the session is first captured and restart OpenCode. On OpenCode 2.x, the variable must be in the environment of the shared background service, which keeps the environment it started with: run `opencode service stop`, then reopen OpenCode from an environment that has the variable. Do the same, without the variable, to turn details off. This opt-in can upload command arguments, file contents, secrets, and third-party MCP results to the selected Mem destination; each field is capped at 500 characters, but the cap is not redaction. Mem's own `nowledge_mem_*` tool payloads remain excluded. This includes code-mode `execute` calls that run a Mem tool: the whole `execute` call keeps only its name and status. Already-saved messages are not rewritten when you change this setting.

3. **Manual full session capture.** `nowledge_mem_save_thread` uses the same capture path on demand. It is idempotent (safe to call multiple times) and handles large sessions via HTTP, not shell arguments.

4. **Plugin proactive knowledge save.** `nowledge_mem_save` captures individual decisions and insights as they happen, stamped with `source=opencode`. `nowledge_mem_save_handoff` creates a curated summary at wrap-up.

**Desktop backfill note:** The desktop app can still import OpenCode sessions from the local session database in **Threads > Import**. That is a historical/backfill path, not the only live-capture path.

**Remote mode note:** Desktop database polling reads files on the Mem server machine. Plugin automatic capture and `nmem t sync` run on the machine where OpenCode stores the session, then upload to the configured local or remote Mem server.

To backfill older OpenCode sessions, preview first:

```bash
nmem t sync --from opencode --all-projects --limit 20
```

Then import:

```bash
nmem t sync --from opencode --all-projects --apply
```

Use `-p /path/to/project` instead of `--all-projects` when you only want one project. The command reads OpenCode's local session database or legacy JSON storage and writes to the Mem server configured in `nmem`. Historical imports are marked searchable immediately and leave expensive distillation for an explicit review path.

## Hooks

The plugin uses three OpenCode v2 extension points:

- **System prompt injection** (`session.hook("context")`): teaches the agent when to read Context Bundle, use Working Memory fallback, search proactively, and save autonomously. Active on every agent-loop request.
- **Session event capture** (`event.subscribe()`): listens for `session.execution.succeeded`, legacy `session.status=idle`, and `session.idle` on the v2 event stream, debounces briefly, then saves the current session as a Mem thread with stable dedupe metadata.
- **Compaction resilience** (`session.hook("compaction")`): flushes the current transcript before compaction. The `context` hook restores Nowledge Mem guidance on the next agent-loop request, instead of adding instructions to the compaction model call.

For project-specific behavioral guidance, add to your `AGENTS.md` or OpenCode instructions. The included `AGENTS.md` in this package serves as a reference.

## Customize without editing the plugin

OpenCode already gives you a proper instruction layer.

- Shared repo rules: `AGENTS.md`
- Personal global rules: `~/.config/opencode/AGENTS.md`
- Reusable extra files: list them in `opencode.json` `instructions`
- Do not edit the installed plugin bundle directly

Treat the package `AGENTS.md` as reference text and keep your real overrides in OpenCode's own instruction files.

## Configuration

No config needed for local use.

| Env Variable | Default | What it does |
|-------------|---------|-------------|
| `NMEM_API_URL` | *(local)* | Remote Nowledge Mem server URL |
| `NMEM_API_KEY` | *(none)* | API key for remote access |
| `NMEM_SYNC_TIMEOUT_MS` | `120000` | Automatic thread-sync timeout in milliseconds, bounded between 1 second and 30 minutes |

The plugin also reads `~/.nowledge-mem/config.json` (shared with all Nowledge Mem integrations). Environment variables take priority.

### Remote access

```json title="~/.nowledge-mem/config.json"
{
  "apiUrl": "https://your-server",
  "apiKey": "your-key"
}
```

That shared config is used by both the `nmem` command paths and the HTTP session-save path.

See [Access Mem Anywhere](https://mem.nowledge.co/docs/remote-access).

### Spaces

Spaces are optional. If one OpenCode process naturally belongs to one project or agent lane, set it once in the shared Mem client config:

```json title="~/.nowledge-mem/config.json"
{
  "space": "Research Agent"
}
```

You can also launch OpenCode with an explicit lane:

```bash
NMEM_SPACE="Research Agent" opencode
```

The plugin's Context Bundle, Working Memory, search, save, and full-session thread save paths will follow that lane. Environment variables take priority over the shared config. If you do not have a real ambient lane, stay on `Default`.

When a single request names another Space, OpenCode can pass `space` or `space_id` directly to the relevant `nowledge_mem_*` tool. The ambient setting remains the default only for calls that do not provide an explicit Space.

For multi-agent orchestrators, set `NMEM_AGENT_ID=<agent-slug>` per spawned OpenCode worker. Add `NMEM_SPACE` only when that run should override the AI Identity's default space. `NMEM_HOST_AGENT_ID` is for advanced external aliases. Context Bundle will use the stable identity while keeping `source_app=opencode` for provenance. Automatic session checkpoints isolate cursor state by destination lane (API URL, API key, space, and identity) so one process cannot reuse another destination's acknowledged suffix.

Shared spaces, default retrieval, and agent guidance still come from Mem's own space profile. OpenCode should pick the lane once, not invent a second plugin-local memory partition.

## Beyond the default tools

Use the MCP tools for the day-to-day per-turn loop. For anything beyond
that -- including graph and relationship queries -- reach for the `nmem`
CLI directly (already installed alongside this plugin). We recommend it
whenever you hit a gap in the per-turn tool set:

```bash
nmem graph expand <memory-or-crystal-id> --depth 2
nmem graph evolves <memory-id>
```

Run `nmem --help` (and `nmem graph --help`, `nmem <command> --help`, etc.)
to see its full capabilities.

## Troubleshooting

- **nmem not found.** Install with `pip install nmem-cli`, or on Arch Linux `yay -S nmem-cli` / `paru -S nmem-cli`, then run `nmem status` to verify.
- **Server not responding.** Start the Nowledge Mem desktop app, or check `nmem status` for diagnostics.
- **Slow automatic thread sync.** Thread writes allow 120 seconds by default. If a remote or heavily loaded Mem server needs a different budget, set `NMEM_SYNC_TIMEOUT_MS` before starting OpenCode. A timeout is not retried immediately because the server may still have completed the write; a later lifecycle sync safely reconciles the transcript through stable message IDs.
- **Plugin not loading.** Confirm `"opencode-nowledge-mem"` appears in your `opencode.json` `plugins` array on OpenCode 2.x. Restart OpenCode after changes. On OpenCode 1.x, use the v1 `plugin` key and pin `@0.3.10` as shown in Setup.
- **OpenCode Desktop sees the package but no tools appear.** Fully quit OpenCode Desktop, clear the OpenCode package cache, then restart so it installs the latest package. On Windows the cache is `%USERPROFILE%\.cache\opencode`; on macOS/Linux it is `~/.cache/opencode`.

## Links

- [OpenCode integration guide](https://mem.nowledge.co/docs/integrations/opencode)
- [Documentation](https://mem.nowledge.co/docs/integrations)
- [Discord](https://nowled.ge/discord)
- [GitHub](https://github.com/nowledge-co/community)

---

Made with care by [Nowledge Labs](https://nowledge-labs.ai)

## Bridge mailbox

Set `NMEM_AGENT_CONTEXT` to an approved Cloud Context before starting the host (enabled by default; set `NMEM_BRIDGE_INBOX_ON_START=0` to disable). The plugin asks the session to use the configured `nmem bridge` CLI to check one inbox page in the exact Space. Use the same CLI and Context to discover contacts, send, open, or reply. Mailbox access and work remain subject to the current connection and host permissions.
