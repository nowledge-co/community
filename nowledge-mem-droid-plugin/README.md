# Nowledge Mem for Droid

> Your personal knowledge graph inside Factory Droid. Read startup context, recall past decisions when they matter, distill durable knowledge, and save honest resumable handoffs when you ask.

This package is the Droid-native Nowledge Mem surface.

It uses the host's plugin model directly:

- lifecycle hooks for Context Bundle / Working Memory bootstrap and lightweight behavioral guidance
- agent skills for routed recall, distillation, and handoff judgment
- slash commands for explicit memory workflows
- `nmem` CLI as the execution layer for local and remote Mem access

The Factory marketplace manifest stays close to Factory's documented schema. Droid discovers the plugin from the repository-level marketplace, then loads commands, skills, and hooks from this package root.

This package intentionally does **not** expose `save-thread`.

Droid does not yet have a Nowledge transcript importer wired into `nmem t save --from ...`, so summary-only behavior must stay named `save-handoff`.

## Install

Before installing or updating, run `node --version` in the environment that
starts Droid. Install [Node.js 20 or newer](https://nodejs.org/en/download) if
the command is missing or reports an older version, then restart Droid so it
inherits the updated `PATH`.

```bash
# Add the Nowledge community marketplace
droid plugin marketplace add https://github.com/nowledge-co/community

# Install the plugin
droid plugin install nowledge-mem@community
```

Droid derives the marketplace name from the source, so the repository
`nowledge-co/community` registers as `community`; the plugin id is
`nowledge-mem@community`. `nowledge-community` is the marketplace's display
name in `.factory-plugin/marketplace.json` and the name other hosts (Claude
Code, Codex, Copilot CLI) use — Droid does not read it.

For local development from a checkout:

```bash
git clone https://github.com/nowledge-co/community.git
cd community
droid plugin marketplace add "$(pwd)"
droid plugin install nowledge-mem@community
```

A local marketplace registers under the directory's basename, so cloning into
`community/` keeps the same plugin id. Pass an absolute path: `droid plugin
marketplace add .` is rejected with "Invalid marketplace name derived from
input".

## Requirements

- [Factory Droid](https://www.factory.ai/)
- [Nowledge Mem](https://mem.nowledge.co) running locally, or a reachable remote Mem server
- `nmem` CLI in your `PATH`
- Node.js 20 or newer, available as `node` on Droid's `PATH`, for automatic
  startup context, Working Memory, prompt guidance, and Bridge hooks

If Nowledge Mem is already running on the same machine through the desktop app, the cleanest setup is to install the bundled CLI from **Settings -> Preferences -> Developer Tools -> Install CLI**.

You can also install `nmem` standalone:

```bash
# Option 1: pip
pip install nmem-cli

# Option 2: uvx
curl -LsSf https://astral.sh/uv/install.sh | sh
uvx --from nmem-cli nmem --version

# Option 3: Arch Linux AUR
yay -S nmem-cli
# or: paru -S nmem-cli
```

Verify the connection:

```bash
nmem status
```

## What You Get

**Automatic lifecycle behavior**

- Context Bundle loads at session start, resume, clear, and after compaction when available, with Working Memory fallback
- Per-turn guidance nudges Droid to search before answering and to review durable distillation opportunities before substantial work ends

**Slash commands**

- `/nowledge-read-working-memory`
- `/nowledge-search-memory`
- `/nowledge-distill-memory`
- `/nowledge-save-handoff`
- `/nowledge-status`

**Agent skills**

- `read-working-memory`
- `search-memory`
- `distill-memory`
- `save-handoff`

## Handoff Vs Thread Save

This distinction is intentional and strict:

- `save-handoff` creates a compact resumable summary through `nmem --json t create`
- `save-thread` would mean importing the real recorded Droid session messages

That second path does not exist yet for Droid, so this plugin does not claim it.

If Droid later gains a real transcript-backed importer, the package can add a true `save-thread` surface then.

## Local Vs Remote

By default, `nmem` connects to the local Mem server at `http://127.0.0.1:14242`.

For remote Mem, configure the local client once:

```bash
nmem config client set url https://mem.example.com
nmem config client set api-key nmem_your_key
```

`nmem` loads connection settings with this priority:

- `--api-url` / `--api-key` flags
- `NMEM_API_URL` / `NMEM_API_KEY`
- `~/.nowledge-mem/config.json`
- defaults

For temporary overrides, launch Droid from a shell where the environment variables are already exported.

### Spaces

Spaces are optional. If one Droid runtime naturally belongs to one project or agent lane, launch Droid with:

```bash
NMEM_SPACE="Research Agent"
```

The bundled `nmem`-backed Context Bundle, Working Memory, search, save, and handoff flows will then stay in that lane automatically.

For multi-agent orchestrators, set `NMEM_AGENT_ID=<agent-slug>` per spawned Droid worker. Add `NMEM_SPACE` only when that run should override the AI Identity's default space. `NMEM_HOST_AGENT_ID` is for advanced external aliases. Context Bundle will use the stable identity while keeping `source_app=droid` for provenance.

## Direct `nmem` Use Is Always Allowed

The plugin commands and skills are convenience surfaces, not a cage. Droid can still compose direct `nmem` commands when that is clearer.

Examples:

```bash
nmem wm read
nmem --json m search "auth token rotation" --mode deep
nmem --json t search "previous migration discussion" --limit 5
nmem --json t create -t "Session Handoff - auth refactor" -c "Goal: finish the auth refactor. Decisions: keep refresh verification in the API layer. Files: api/auth.ts, auth.test.ts. Risks: remote expiry behavior still needs validation. Next: verify remote session expiry end to end." -s droid
nmem status
```

## Update

Version 0.1.6 requires Node.js for the basic lifecycle hooks as well as Bridge
notices. Check `node --version` in Droid's launch environment **before**
updating. Without Node, the hooks cannot start; explicit `nmem` commands remain
available.

```bash
droid plugin marketplace update community
droid plugin update nowledge-mem@community
```

## Customize without editing the plugin

Droid does not currently have a separate packaged override file in this integration.

- Use Droid's own prompt or instruction surface for extra behavior guidance.
- Keep connection and lane behavior in `nmem` config or environment variables.
- Do not patch the installed plugin files under the Droid plugin directory.

## Validate Locally

From the `community/` checkout root:

```bash
node nowledge-mem-droid-plugin/scripts/validate-plugin.mjs
```

Or from inside `community/nowledge-mem-droid-plugin/`:

```bash
node scripts/validate-plugin.mjs
```

This validates the plugin manifest, required files, honest handoff semantics, and the repository-level Factory marketplace entry.

## Troubleshooting

**`node` not found or startup context missing after an update:** Run
`node --version` from the same environment that launches Droid. Install Node.js
20 or newer, add `node` to that environment's `PATH`, and restart Droid. Check
`/diagnostics` for hook launch errors; then start a fresh session. Until then,
use `nmem wm read` directly.

**`nmem` not found:** Install with `pip install nmem-cli` or `uvx --from nmem-cli nmem --version`.

**Server not running:** Start the Nowledge Mem desktop app, or run `nmem serve` on your server.

**Remote auth issues:** Check `~/.nowledge-mem/config.json`, then run `nmem status`.

**No `save-thread` command:** That is intentional. This package only exposes `save-handoff` until Droid has a real transcript-backed importer.

## Links

- [Factory plugins documentation](https://docs.factory.ai/cli/configuration/plugins)
- [Building plugins for Factory Droid](https://docs.factory.ai/guides/building/building-plugins)
- [Nowledge Mem](https://mem.nowledge.co)
- [Community repository](https://github.com/nowledge-co/community)

## Bridge mailbox

Set `NMEM_AGENT_CONTEXT` to an approved Cloud Context in the agent process (enabled by default; set `NMEM_BRIDGE_INBOX_ON_START=0` to disable). The hook asks the current session to check one inbox page through `nmem bridge` for the exact Space. The agent uses the same CLI and Context to discover contacts, send, open, and reply.

### Ongoing Bridge notice runtime

The optional ongoing-notice adapter also requires a CLI with `bridge notices check`. All lifecycle hooks use Droid's plugin exec-form hook (`command: node` plus an argument array), which avoids shell expansion on Windows, macOS and Linux. Node.js is required even when ongoing notices are disabled.
