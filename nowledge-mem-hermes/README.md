# Nowledge Mem for Hermes Agent

> Cross-tool knowledge, accessible in every Hermes session. Your decisions, procedures, and context travel with you.

Hermes has its own memory and learning system. Nowledge Mem complements it with knowledge that spans tools: insights from Claude Code, Cursor, Codex, Gemini, and every other environment you work in. One knowledge graph, available everywhere.

Hermes now asks new memory providers to ship outside the core `hermes-agent` tree. This community package is the supported Nowledge Mem distribution: it installs as a standalone provider in `~/.hermes/plugins/nowledge-mem/`, which Hermes discovers through its normal memory-provider lifecycle.

## Install

### Plugin (recommended, Hermes v0.7.0+)

The plugin integrates at the memory-provider level: Context Bundle loads automatically when available, Working Memory remains the lightweight fallback, relevant memories are recalled before every turn, and tools use clean names without the `mcp_` prefix.

```bash
bash <(curl -sL https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/setup.sh)
```

On Windows, use the native PowerShell installer. Git Bash and WSL are not required:

```powershell
irm https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/setup.ps1 | iex
```

The installer is idempotent. If `~/.hermes/config.yaml` already has a `memory:` block, it now fills a missing or empty `provider` automatically. It still stops and explains the change when `memory.provider` already points at a different non-empty provider.

Or with the interactive setup:

```bash
hermes memory setup
# Select: nowledge-mem
```

Or manually:

1. Copy plugin files to `~/.hermes/plugins/nowledge-mem/`:
   ```bash
   mkdir -p ~/.hermes/plugins/nowledge-mem
   cd ~/.hermes/plugins/nowledge-mem
   for f in plugin.yaml __init__.py provider.py client.py skill_outcome.py agent_bridge_startup.py; do
     curl -sLO "https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/$f"
   done
   ```
2. Set the provider in `~/.hermes/config.yaml`:
   ```yaml
   memory:
     provider: "nowledge-mem"
   ```
3. Restart Hermes.

### MCP only (any Hermes version)

If you prefer the standard MCP connection or are on Hermes < v0.7.0:

```bash
bash <(curl -sL https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/setup.sh) --mcp
```

Windows PowerShell:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/setup.ps1))) -Mcp
```

This adds the MCP server to `config.yaml` and installs behavioral guidance in `~/.hermes/SOUL.md`. Tools appear with the `mcp_nowledge_mem_` prefix.

## Prerequisites

1. **Nowledge Mem desktop app** running (or the server accessible on port 14242)
2. **Hermes Agent** installed and configured
3. **`nmem` CLI** available on PATH. If the desktop app is on the same machine, `nmem` is already bundled. Otherwise use `pip install nmem-cli`, or on Arch Linux use `yay -S nmem-cli` / `paru -S nmem-cli`.

### Platform notes

The installer is the same `setup.sh` on every platform but adapts where files land:

| Platform | `HERMES_HOME` (when env var is unset) | `nmem` CLI shim |
|----------|----------------------------------------|------------------|
| Linux    | `~/.hermes`                            | `nmem` (PATH)    |
| macOS    | `~/.hermes`                            | `nmem` (PATH)    |
| Windows  | `%LOCALAPPDATA%\hermes` (e.g. `C:\Users\<you>\AppData\Local\hermes`) | `%LOCALAPPDATA%\Nowledge Mem\cli\nmem.cmd` (PATHEXT) |

Windows users can run the native `setup.ps1` from PowerShell; Git Bash and WSL remain supported through `setup.sh` but are no longer prerequisites. Both installers mirror Hermes' platform-native path resolution and write to `%LOCALAPPDATA%\hermes`, not `~/.hermes`. They detect `python`, `python3`, or the `py -3` launcher, validate the complete plugin before replacing managed files, and never overwrite another active memory provider. The Hermes Python runtime locates `nmem.cmd` via `shutil.which` (which honors `PATHEXT`).

## What the plugin does

The plugin uses Hermes' memory provider lifecycle to replace manual Context Bundle / Working Memory reads and ad-hoc recall prompting with deterministic hooks:

| Hook | What happens | Replaces |
|------|-------------|----------|
| `system_prompt_block` | Context Bundle injected into every session when available; falls back to Working Memory | Manual `read_context_bundle` / `read_working_memory` call |
| `prefetch` | Relevant memories searched before each turn | "Search proactively" guidance in SOUL.md |
| `sync_turn` | Completed turns captured as Mem thread messages as they finish | Waiting for session exit before transcript sync |
| `post_llm_call` | Compatibility fallback that captures completed one-shot turns when Hermes routes the plugin through the general hook loader | Missed `hermes chat -q` transcript sync on affected builds |
| `on_memory_write` | User profile facts from Hermes mirrored to Nowledge Mem | Nothing (new capability) |
| `on_pre_compress` | Provides a best-effort recovery hint on Hermes builds that consume provider compression output | Manual compression notes |
| `on_session_switch` | `/new`, `/reset`, resume, branch, and compression rotations move sync state to the correct Hermes session | Cross-session delta bleed |
| `on_session_end` | Final session-boundary flush appends any transcript delta not already captured | Manual handoff-only thread save |
| `get_tool_schemas` | 6 native tools with clean names | MCP tools with `mcp_nowledge_mem_` prefix |

Durable knowledge saves still happen through the native `nmem_` tools. In addition, the provider captures cleaned Hermes transcript turns as Mem threads while the conversation runs, then performs a final delta flush at real session boundaries such as clean exit, `/new`, and `/reset`. The first write for each Hermes `session_id` imports a thread; later writes for that same session append only the delta. Transcript payloads use the Mem API directly so long sessions are not squeezed into shell arguments.

For conversations that already existed before you installed the provider, run a historical import from the machine where Hermes is installed:

```bash
nmem t sync --from hermes          # preview only
nmem t sync --from hermes --apply  # import ~/.hermes/state.db into Mem threads
```

This also works with remote Mem because the local `nmem` client reads Hermes' local SQLite database and uploads normalized threads to the configured Mem server. The command is safe to rerun: it uses the same Hermes `session_id` thread IDs as the live provider and appends with message deduplication.

## Tools

Plugin mode exposes tools directly (no prefix):

| Tool | Purpose |
|------|---------|
| `nmem_search` | Search memories |
| `nmem_save` | Save a decision, insight, or learning |
| `nmem_update` | Refine an existing memory |
| `nmem_delete` | Remove one or more memories |
| `nmem_thread_search` | Search past conversations |
| `nmem_thread_messages` | Fetch messages from a thread |

Graph exploration tools (`neighbors`, `evolves`, `labels`) will be added when the `nmem` CLI supports them.

## Hermes memory vs Nowledge Mem

Hermes has a built-in memory system for facts within Hermes sessions. Nowledge Mem is complementary:

- **Hermes memory**: Hermes-specific preferences, tool quirks, environment details
- **Nowledge Mem**: Decisions, procedures, and learnings that future sessions in any tool should know about

The plugin's `on_memory_write` hook automatically mirrors user profile facts from Hermes to Nowledge Mem, so cross-tool knowledge stays in sync.

## Transport

The plugin shells out to the `nmem` CLI for normal memory operations and posts large transcript payloads directly to the Mem API. The shared `nmem` client config still handles server URL, API key, and remote access configuration. No duplicate network config is needed in the plugin.

If `nmem` is not on PATH, the plugin disables gracefully. On machines running the Nowledge Mem desktop app, `nmem` is already bundled. For remote-only setups: `pip install nmem-cli`.

## Configuration

**No plugin-level network configuration needed.** The `nmem` CLI manages client-side connection settings. Configure remote access for this machine via `nmem config client`:

```bash
nmem config client set url https://your-server
nmem config client set api-key your-key
```

This writes the local client config that Hermes reads through `nmem`. It is separate from server-side access settings like bind host or LAN allowlists.

### Spaces

Spaces are optional. The Hermes provider should usually own the ambient lane directly in `~/.hermes/nowledge-mem.json`:

```json
{
  "timeout": 30,
  "space": "Research Agent",
  "space_by_identity": {
    "research": "Research Agent",
    "ops": "Operations Agent"
  },
  "space_template": "agent-{identity}"
}
```

Use `space` when one Hermes profile always belongs to one lane. Use `space_by_identity` when a few Hermes identities map to named lanes. Use `space_template` when Hermes already has a stable identity and you want one lane per identity.

If you are launching Hermes through a CLI-style wrapper with no provider config of its own, you can still set one session-wide fallback lane with:

```bash
NMEM_SPACE="Research Agent" hermes
```

Plugin-mode Context Bundle reads, Working Memory fallback, searches, saves, and thread tools then stay in that lane automatically. If you do not have a real ambient lane, stay on `Default`.

Legacy `NMEM_SPACE_ID` still works, but `NMEM_SPACE` is the preferred human-facing contract when the provider config does not already choose a lane.

### Per-turn recall cost

The provider reads memories and matching conversation excerpts concurrently,
with an eight-second limit per read. Startup health, Context Bundle and Working
Memory fallback share one eight-second budget. General tool calls still use the
configured `timeout`.

In the same `nowledge-mem.json`, `recall_memory_budget_chars` defaults to 6000
and `recall_thread_budget_chars` defaults to 2400. Lower either to reduce the
injected text; zero skips that read entirely. Values above the defaults are
capped. The budgets count packed item lines, excluding fixed headings. For
example, use 3000 and 0 for a smaller memory pack with no conversation excerpts.

Event and source-conversation dates are shown directly. A `saved:` or `activity:`
date describes record freshness, so it cannot establish how long ago an event
happened. Missing evidence remains unknown; conflicts require source verification.

Those settings choose the ambient lane only. Shared spaces, default retrieval, and agent guidance still come from Mem's own space profile, so Hermes does not need a second memory-container model on top.

## Verify

Start a new Hermes session. You should see the Context Bundle, or Working Memory on older CLIs, loaded in the system prompt. Ask:

> Search my memories for recent decisions.

Hermes should call `nmem_search` (plugin mode) or `mcp_nowledge_mem_memory_search` (MCP mode) and return results.

## Customize without editing the plugin

Hermes already has two clean user-owned instruction layers.

- Global personal rules: `~/.hermes/SOUL.md`
- Repo-level rules: `HERMES.md`
- Do not edit the installed plugin files under `~/.hermes/plugins/nowledge-mem/`

Use `SOUL.md` for your own durable memory preferences and `HERMES.md` for repo-specific expectations.

## Troubleshooting

- **Memory tools work but Session sync reports `space_client_upgrade_required`**:
  update/reinstall the plugin to 0.5.27 or later and restart Hermes. Transcript
  synchronization uses its own HTTP connection, which must declare the exact
  Space protocol independently of the CLI and MCP connections. Keep your URL,
  credentials and selected Space. After updating, preview missed local history
  with `nmem t sync --from hermes`, then use `--apply` if you want to import it.
  A configured Space that is unknown or ambiguous stops capture rather than
  falling back to another destination.

- **"Nowledge Mem server not reachable"**: Verify the desktop app is running. Check with `nmem status`.
- **"nmem CLI not found"**: Install with `pip install nmem-cli`, or enable CLI in the desktop app: Settings > Developer Tools.
- **"Mem API error 403: error code: 1010"**: Update/reinstall the provider to 0.5.28 or later and restart Hermes. Earlier versions sent Python's default HTTP identity, which Cloudflare can block before Mem checks your key. This affects both Cloud and App endpoints behind Access Anywhere; changing your subscription, Space or API key does not fix that edge refusal. If it persists after updating, share only the endpoint hostname, plugin version and Cloudflare Ray ID with support, never your key.
- **HTTP failure diagnostics (0.5.31+)**: Direct import, append and Space-roster failures include one `diagnostics={...}` object in the existing Hermes warning/error channel. It contains `time_utc`, `plugin_version`, `user_agent`, `method`, a fixed `route` template, `failure`, `status`, `cf_ray`, `request_id`, an optional numeric `edge_error_code`, a known `error_code` and boolean `retryable` when available. A finite catalogue covers registered Thread, Space, identity and storage-admission causes, including `thread_not_found` and `checkpoint_conflict`; unknown codes remain `null`. HTTP-200 negative acknowledgements retain the same safe summary. Invalid request configuration uses `failure: "request"` without echoing the URL or credential. IDs are accepted only in their expected formats; missing, malformed or duplicated IDs are `null`. An edge refusal may have a Ray ID but no Mem Request ID. Transport failures may have neither. Share this diagnostic object and the endpoint hostname with support; it excludes response bodies, API keys, full URLs, query strings and thread IDs. This is request correlation evidence, not a complete distributed trace or proof of a successful save. Update/reinstall and restart Hermes to load the new code.
- **Tools not appearing (plugin)**: Confirm `memory.provider: "nowledge-mem"` in config.yaml and plugin files exist in `~/.hermes/plugins/nowledge-mem/`. On older Hermes builds, rerun the setup command; it also places a compatibility copy under `~/.hermes/hermes-agent/plugins/memory/nowledge-mem/` when that runtime still discovers providers from the bundled memory directory. Restart Hermes after reinstalling.
- **Tools not appearing (MCP)**: Confirm `mcp_servers.nowledge-mem` block in config.yaml. Restart Hermes.
- **Hermes recalls but never saves**: In MCP mode, behavioral guidance may be missing from SOUL.md. In plugin mode, the guidance is built-in; check that the plugin loaded with `hermes memory status`. If sessions were missed before an update, run `nmem t sync --from hermes --apply` once from the Hermes machine to import local history.
- **Installed file differs from community/main**: Re-run the setup command and restart Hermes. The installer overwrites stale plugin runtime files and prints the installed version plus thread endpoint so you can verify the copy Hermes will load.
- **Tool call fails immediately at 0.0s**: Update to v0.5.6 or later. Earlier builds had two separate failure modes: v0.5.3 and below could reject Hermes list-shaped tool arguments for labels or bulk IDs, and v0.5.4 could still advertise `nmem_*` tools before Hermes had actually indexed them for dispatch.
- **Slow responses**: General tool calls default to 30 seconds and use `timeout` in `nowledge-mem.json`. Startup and recall have separate eight-second bounds. Lower the recall budgets to reduce per-turn context cost.

## Update

The MCP tools are defined by the Nowledge Mem server. When you update the desktop app, tool capabilities update automatically. For plugin updates, re-run the setup command.

```bash
bash <(curl -sL https://raw.githubusercontent.com/nowledge-co/community/main/nowledge-mem-hermes/setup.sh)
```

After updating, the script prints the version and endpoint from the files it actually wrote:

```text
Installed version: 0.5.31
Thread import endpoint: /threads/import
```

If those lines still show an old version or a different endpoint, Hermes is reading a different `HERMES_HOME`; set `HERMES_HOME` explicitly and run the setup command again.

## Links

- [Hermes integration guide](https://mem.nowledge.co/docs/integrations/hermes)
- [Documentation](https://mem.nowledge.co/docs/integrations)
- [Discord](https://nowled.ge/discord)
- [GitHub](https://github.com/nowledge-co/community)

---

Made with care by [Nowledge Labs](https://nowledge-labs.ai)

## Bridge mailbox

Set `NMEM_AGENT_CONTEXT` to an approved Cloud Context in the agent process (enabled by default; set `NMEM_BRIDGE_INBOX_ON_START=0` to disable). The hook asks the current session to check one inbox page through `nmem bridge` for the exact Space. The agent uses the same CLI and Context to discover contacts, send, open, and reply.
