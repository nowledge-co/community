# Nowledge Mem -- Claude Code / Grok Build Plugin

> Your personal knowledge graph, built into Claude Code and Grok Build. Your agent remembers decisions, searches past work, and captures sessions -- without you asking.

## Inline graph in Claude Desktop Code

Ask about a saved decision with `nmem` connected to local Mem or Cloud. When a search finds memories, the desktop plugin shows one inline MiniGraph. Local Mem expands direct neighbors. Cloud shows up to 15 ranked hits, updates between those hits and labels that fit within the 15-node view. Each Space keeps its own links. The host downloads a versioned renderer. It receives the graph data in the conversation. Terminal sessions keep the text answer and do not call a graph tool or open a page unless you ask to see the graph.

The graph route lives in the Claude-only `claude-memory-graph` skill. Grok Build does not load it, and the shared `search-memory` skill stays host-neutral.

For a project that only needs search and the graph, install these skills by themselves.
This option requires Python 3, a working local `nmem` CLI and the host's inline widget
capability. It adds no Mem MCP server or plugin hooks, so the terminal guidance from the hook does not apply. Run this command from the project:

```sh
npx skills add https://github.com/nowledge-co/community/tree/main/nowledge-mem-claude-code-plugin --skill search-memory --skill claude-memory-graph --skill explore-graph --agent claude-code -y
```

Start a new desktop conversation in the project and ask about a saved decision.

## Install

Claude Code:

```bash
# Add the Nowledge community marketplace
claude plugin marketplace add nowledge-co/community

# Install the plugin
claude plugin install nowledge-mem@nowledge-community
```

To download only this plugin instead of the whole community repository, add the
marketplace with a sparse checkout:

```bash
claude plugin marketplace add nowledge-co/community \
  --sparse .claude-plugin nowledge-mem-claude-code-plugin
```

The same marketplace works in Claude Desktop (`extraKnownMarketplaces` or an
organization marketplace allowlist). It lists the plugin by a relative path,
because Claude Desktop hides marketplace entries that point at an external
source.

**Grok Build in the terminal (`grok`):** This package is for terminal
sessions. If you use the Grok Build desktop editor (formerly Cursor),
use the [Cursor plugin](../nowledge-mem-cursor-plugin/) for local editor
sessions instead. The two interfaces use [different hooks](https://docs.grok.com/build/agents-window/hooks).

```bash
grok plugin install nowledge-co/community#nowledge-mem-claude-code-plugin --trust
```

Restart Grok Build, then run `grok plugin details nowledge-mem` and open
`/hooks` to verify that the plugin is enabled, trusted, and its lifecycle
hooks are registered. Grok can load skills from an enabled plugin while
still blocking hooks from an untrusted plugin, so skill visibility alone is
not a capture check.

**Prerequisite:** `nmem` CLI must be in your PATH, or selected with `NMEM_CLI_PATH`. Claude Code hooks probe `python`, `py -3`, then `python3`. They prefer Python 3.9 or later and also support Python 3.8. Grok hooks still need `python3` or `python` on the same machine:

```bash
pip install nmem-cli    # or: pipx install nmem-cli
# Arch Linux: yay -S nmem-cli  # or: paru -S nmem-cli
nmem status             # verify connection
```

On Windows/Linux with the Nowledge Mem desktop app, `nmem` is already bundled.

<a id="wsl-setup"></a>

**Using Claude Code inside WSL?** Paste this into your WSL terminal to bridge `nmem`:

```bash
mkdir -p ~/.local/bin && cat > ~/.local/bin/nmem << 'SHIMEOF'
#!/bin/bash
q=""; for a in "$@"; do q="$q \"$a\""; done
cmd.exe /s /c "\"nmem.cmd\"$q"
SHIMEOF
chmod +x ~/.local/bin/nmem
```

This calls the Windows `nmem` via interop — no extra setup or network configuration needed. Session capture works automatically through the desktop app's file watcher.

## What You Get

**Claude Code lifecycle hooks:**

- Context Bundle loaded at session start, resume, clear, fork, and compaction, with a bounded Working Memory fallback and a visible read receipt
- Bounded Context Bundle injected for selected Claude Code subagent types, with routing-only or no-op behavior for simpler agents
- Per-turn routing requires a targeted memory or thread search for continuation, review, regression, release, connector, prior-decision, and exact-history work
- Saved conversations carry actual Skill usage. Search results do not submit grades. Use `report_skill_outcome` for explicit feedback. On Cloud, wait for the exact saved Mem `thread_id` and include it with the Skill ID and version.
- Per-turn managed-skills nudge for recurring procedural work (`find_skills` / `nmem skills match`)

**Grok Build lifecycle hooks:**

- Stop, PreCompact, SubagentStop, and SessionEnd capture the exact Grok Build session through `nmem`
- Passive Grok hooks do not inject stdout into model context; the `read-working-memory` skill loads Context Bundle on the first relevant turn

**Both hosts:**

- Session conversations captured to your knowledge graph on each response
- Session conversations captured again before context compaction
- Context recovered after compaction events in Claude Code; Grok Build can re-run `read-working-memory` after compaction when continuity is needed

**Autonomous skills (the host invokes when relevant):**

- **Memory Graph** (Claude Code) -- after a non-empty Memory search, shows those memories and their direct neighbors inline in Claude Desktop Code, or through a [paired graph connector](#focused-graphs-in-claude-code). Terminal sessions keep the text answer.
- **Explore Graph** (Claude Code) -- a thin entry point that loads Memory Graph before rendering or expansion, including skill-only installs without hooks. It bundles the unchanged shared graph reference.
- **Search Memory** -- searches both distilled memories and prior sessions when continuity matters
- **Distill Memory** -- suggests saving breakthroughs and decisions
- **Read Working Memory** -- loads Context Bundle when available, or the lighter daily briefing fallback
- **Identity from Session** -- when you ask, writes this session's role as an AI Identity; after you agree, creates it on Nowledge Mem Cloud (when its MCP tool is connected) or gives you the text to paste in Mem

**Slash commands (you trigger):**

| Command | What it does |
|---------|-------------|
| `/save` | Save this session to Nowledge Mem |
| `/search <query>` | Search your knowledge base |
| `/sum` | Distill insights from this conversation |
| `/status` | Check connection and server status |

## How It Works

### Lifecycle Hooks

| Event | Trigger | Action |
|-------|---------|--------|
| `SessionStart` | New, resume, clear, or fork | Claude Code loads Context Bundle via `nmem context`, then falls back to `nmem wm read` in the same Space |
| `SessionStart` | New or resumed session | Starts a detached `nmem t capture-retry --catch-up` to resend pending captures and re-capture transcripts that grew after their last save. The host does not wait for it. Recovery runs once per CLI profile across Claude Code, Grok and Codex, with a ten-minute cooldown after completion or timeout. The hook stops its child process after 30 minutes. Manual retries remain available. |
| `SessionStart` | After compaction | Claude Code re-loads Context Bundle or Working Memory + checkpoint prompt |
| `SubagentStart` | Claude Code spawns a subagent | Selects full context, routing-only, or no-op behavior from `agent_type` |
| `UserPromptSubmit` | Every user message | Claude Code injects a short targeted-retrieval reminder, even if startup reading failed; the full guidance is loaded at startup. Set `NMEM_NO_PROMPT_REMINDER=1` to turn it off |
| `PreCompact` | Before manual or automatic compaction | Saves the exact Claude Code or Grok Build session by hook `session_id` before context is compressed |
| `Stop` | Model finishes responding | Captures session to knowledge graph |
| `SubagentStop` | Grok Build subagent finishes (Grok Build only) | Captures the subagent session without blocking the subagent gate |
| `SessionEnd` | Grok Build process exits | Performs a final best-effort session capture after the last turn |

In Claude Code, the `SessionStart` hook tries `nmem context` first so the model receives owner identity, AI Identity, active space, active rules, Working Memory, and KFS paths when the installed CLI supports it. It falls back to `nmem wm read`, then to `~/ai-now/memory.md` only as the **Default-space** compatibility path.

The complete CLI read has a 10-second budget, with at most 7 seconds per
attempt. A failed read in a selected Space never retries in the default Space
or loads the default local file. An identity-owned read without an explicit
Space cannot fall back to anonymous Working Memory.

### Read visibility

Claude Code displays a loading message while the startup hook runs, followed
by a receipt naming the loaded Context Bundle, Working Memory, or legacy local
briefing. If no briefing exists or the read fails, the receipt says so. Hook
context is delivered to the model separately from this user-visible message.

The receipt confirms a startup read; it does not claim a targeted search.
For relevant tasks, the agent announces the prior context it is looking for,
then invokes Search Memory or a Bash `nmem` search. Those calls appear in the
normal transcript. Retrieval remains model-invoked, so the hook does not run a
search on every prompt or guarantee one regardless of model behavior.

The Claude Code `SubagentStart` hook reuses the same source but caps the complete bootstrap envelope at 4 KiB. Full Context Bundle injection uses the exact, case-sensitive `NMEM_SUBAGENT_CONTEXT_TYPES` allowlist, which defaults to `Plan,code-reviewer,architect,researcher`. `Explore` receives no Mem prompt by default; other unlisted types receive retrieval routing without loading the Context Bundle. Setting the variable replaces the default allowlist, and an empty value disables full Context Bundle injection for every type.

Grok Build treats `SessionStart`, `UserPromptSubmit`, and `SubagentStart` as
passive hooks and discards their stdout. The plugin therefore does not spend
an API call producing context that Grok cannot deliver. Grok exposes the same
Context Bundle flow through the model-invoked `read-working-memory` skill;
run `/read-working-memory` explicitly when you want to force a refresh.

The `PreCompact` hook runs the same client-side thread save before the host compresses context. The `Stop` and `SessionEnd` hooks, and Grok Build's `SubagentStop` hook, run it again through a detached worker with a bounded retry window, so short transcript-flush delays or process exit do not turn into silent no-op saves. Claude Code uses `nmem t save --from claude-code`; Grok Build uses `nmem t save --from grok`. Both paths pass the host session id into `nmem t save`, so concurrent sessions in the same project do not have to rely on "latest session" guessing.

`PreCompact` and `SessionEnd` also tell Mem that the conversation reached a boundary (`NMEM_CAPTURE_BOUNDARY` set to `pre_compact` or `session_end` for that capture only). A pending automatic review of the Thread may then run soon instead of after the quiet window. `Stop` runs after every turn and never reports a boundary. Claude Code side chats are captured by their own session hooks, so the plugin does not register `SubagentStop` for Claude Code.

If the desktop app's Claude Code file watcher is also enabled, you can leave it on. The watcher and plugin hooks converge on the same `claude-code-<sessionId>` thread, so repeated saves update the existing thread instead of creating a second one.

### Local vs Remote

The plugin works transparently in both modes:

- **Local** (Mem on same machine): Context Bundle or Working Memory read from Mem, with the local file kept only as the Default-space fallback. Sessions are captured by the desktop app file watcher, the Stop hook, and the PreCompact hook before context compression.
- **Remote** (Mem on different machine): configure this machine once with:

```bash
nmem config client set url https://your-server
nmem config client set api-key your-key
```

That writes the shared local client config used by `nmem` and the plugin. You can also use environment variables (`NMEM_API_URL`, `NMEM_API_KEY`) for temporary overrides.

In remote mode, the lifecycle hooks still read local host session files through `nmem t save --from claude-code` or `nmem t save --from grok` on the machine where the coding agent is running, then upload the normalized messages to Mem. The remote Mem server does not need direct access to your `~/.claude` or Grok session directory.

### Import older sessions

Automatic capture starts after the plugin and hooks are installed. To backfill older Claude Code sessions, preview first:

```bash
nmem t sync --from claude-code --all-projects --limit 20
# Grok Build:
nmem t sync --from grok --all-projects --limit 20
```

Then import:

```bash
nmem t sync --from claude-code --all-projects --apply
# Grok Build:
nmem t sync --from grok --all-projects --apply
```

Use `-p /path/to/project` instead of `--all-projects` when you only want one project. The command reads local Claude Code session files and writes to the Mem server configured in `nmem`.

## Spaces

Spaces are optional. If one Claude Code process naturally belongs to one project or agent lane, launch Claude Code with:

```bash
NMEM_SPACE="Research Agent"
```

The session-start Context Bundle / Working Memory read, per-turn guidance, slash-command flows, and hook-driven `nmem t save --from claude-code` capture will then stay in that lane automatically.

The plugin never invents a space from the current folder, git repository, branch, or project name. Without `NMEM_SPACE`, it reads and saves in your default Mem space. This keeps opening an unfamiliar repo from creating a new space in your graph.

For multi-agent orchestrators, set `NMEM_AGENT_ID=<agent-slug>` per spawned Claude Code worker. Add `NMEM_SPACE` only when that run should override the AI Identity's default space. `NMEM_HOST_AGENT_ID` is for advanced external aliases. Context Bundle will use the stable identity while keeping `source_app=claude-code` for provenance.

Shared spaces, default retrieval, and agent guidance still live in Mem's own space profile. Claude Code does not need a second plugin-local space config.

## Update

```bash
claude plugin marketplace update nowledge-community
claude plugin update nowledge-mem@nowledge-community
# Restart Claude Code to apply changes

# Grok Build
grok plugin update nowledge-mem
grok plugin details nowledge-mem
```

After a Grok Build or plugin update, restart Grok and re-check `/hooks`. A
completed turn should create or update a `grok-*` thread in Mem; plugin skills
being visible does not prove capture hooks are trusted and active.

### Update Claude Code history capture

Update `nmem` through the installer or package manager you originally used.
Run the checks in the same environment that launches Claude Code. If you set
`NMEM_CLI_PATH`, use that executable in place of `nmem` in each command.

Run `nmem --version` to verify version 0.10.124 or later and `nmem status` to
confirm the Mem connection. Restart Claude Code, complete one turn in a new
test session, then search for a distinctive phrase from that turn:

```bash
nmem t search "a phrase from that turn" --source claude-code
```

Open the matching Thread in Mem and confirm the turn appears in the intended
Space. If you need to backfill older sessions, start with the
[history import preview](#import-older-sessions) and confirm the destination
before applying it.

For a session the plugin already captured, importing older history adds only
turns the CLI can verify are missing from the saved Thread. Importing the same
history again does not add those turns twice. Previously duplicated turns stay
in your saved Threads. Keep the original session files if you need to
investigate them.

## Customize without editing the plugin

Claude Code already has a clean override surface.

- Put shared repo rules in `CLAUDE.md`.
- Put your personal local tweaks in `CLAUDE.local.md`.
- Do not edit the installed Nowledge Mem plugin files under Claude's plugin directory.

Use `CLAUDE.local.md` for small personal memory-behavior changes such as "prefer saving Chinese notes" or "be more aggressive about searching prior release work" without forcing that rule on the whole team.

## Focused graphs in Claude Code

In Claude Desktop Code, a Memory search with results automatically requests a
focused graph of those Memory IDs in rank order, one hop deep with a limit of 15.
Terminal sessions request it only when you ask to see the graph. Empty searches and
thread-only searches skip this step. In hosts that render MCP Apps, expand a
node by asking about its neighbors in chat.

1. In Claude Code, open `/mcp` and check your existing Nowledge Mem connector
   for `explore_graph`. Use a connector configured in Claude Code and paired to
   the same Mem endpoint, owner/member identity and Space as your CLI. Claude
   compares the URL from `claude mcp get <name>` with `api_url` from
   `nmem --json status`. That status does not report identity or Space, so a
   matching URL is enough only for a local, single-owner Default Space.
   An [account-level claude.ai connector](https://code.claude.com/docs/en/mcp#use-mcp-servers-from-claudeai)
   (scope `claude.ai config`) shows no identity or Space to the session.
   Claude cannot pair it, so it does not send Memory IDs to it and keeps the
   text answer.
2. If the default external-agent tool set hides the tool, explicitly opt in
   on that connection. For a local Desktop HTTP connection, for example, use
   the following **only if your CLI uses that same local Desktop** and you
   have no matching connector already. For an existing configurable HTTP
   connection, add the header to its current settings, preserving its URL,
   authentication and scope. Reconnect and check `/mcp` again.

   ```sh
   claude mcp add --transport http --scope local nowledge-graph http://127.0.0.1:14242/mcp --header "X-Nmem-Tool-Set: knowledge-agent"
   ```

   This opt-in changes the catalog for that connection. Search, read and save
   continue through the CLI, including in Claude Code subagents. The plugin uses only
   `explore_graph` from it for this flow. An account connector or hosted
   backend may expose a different catalog.
3. Start a fresh Code session and ask about a remembered decision. A valid
   result goes to the inline card on Desktop Code. If the graph tool or widget
   is unavailable, Claude can return the same ranked IDs in a standalone
   Graph Explorer link on a supported Desktop backend, at most once per
   session unless you ask again. This requires a verified
   browser session with the same identity, permissions and Space. Hosted Cloud
   currently lacks the Desktop standalone and CLI expansion routes. If those
   checks fail, the answer still includes the CLI results. API keys never
   belong in links.

## CLI-first retrieval

This plugin intentionally uses `nmem` for reading, searching, and capture,
following the [CLI migration](https://github.com/nowledge-co/community/pull/36).
It does not register an MCP server. Keep the same CLI client configuration for
both local and remote Mem; graph and relationship queries use it too:

```bash
nmem graph expand <memory-or-crystal-id> --depth 2
nmem graph evolves <memory-id>
```

Run `nmem --help` (and `nmem graph --help`, `nmem <command> --help`, etc.)
to see its full capabilities.

## Troubleshooting

**nmem not found:** Install with `pip install nmem-cli` or `pipx install nmem-cli`. If you're in WSL, see the [WSL setup](#wsl-setup) above.

**Server not running:** Start the Nowledge Mem desktop app, or run `nmem serve` on your server

**Check status:** Run `/status` or `nmem status` to see connection details

**Sessions save but previous decisions are not recalled:** Check the startup
receipt and confirm `nmem --json m search "a known decision" -n 5` works in the
same Space. On continuation work, the transcript should include an actual
search; a successful startup read or saved thread alone does not prove recall.
If the CLI is installed outside PATH, set `NMEM_CLI_PATH` to the executable
path before launching Claude Code.

**Grok skills load but sessions are not captured:** Run
`grok plugin details nowledge-mem`, then inspect `/hooks`. Reinstall with
`--trust` if the hooks are blocked, restart Grok Build, complete one turn, and
confirm a recent thread with `nmem t search "a phrase from that turn" --source grok`.

**Grok closes before the conversation saves on Windows:** Run
`grok plugin update nowledge-mem`, restart Grok Build, and keep Nowledge Mem
open. With plugin 0.7.58 or later and Mem 0.10.137 or later, the desktop app
can finish a pending save after Grok exits. Explicit CLI, server, queue or
Space overrides keep using the original capture path.

**Hooks run but no thread appears:** A successful hook does not prove that
the thread was saved. A desktop handoff can show as `unconfirmed` while the
app finishes the save. Check the thread in Mem and the latest hook result
in `last-capture.json` in the plugin data
directory (`$GROK_PLUGIN_DATA` or `$CLAUDE_PLUGIN_DATA`). A failed capture also
writes one line to `nowledge-mem/hook-save/background.log` in the system temp
directory, with the exact `<nmem> --json t save ...` command (using the configured `NMEM_CLI_PATH` when set) that shows the
underlying error.

## Links

- [Documentation](https://mem.nowledge.co/docs/integrations/claude-code)
- [Discord](https://nowled.ge/discord)
- [GitHub](https://github.com/nowledge-co/community)

---

Made with care by [Nowledge Labs](https://nowledge-labs.ai)

### Bridge arrival notices

Approved Bridge setup writes private local subscriptions. No environment variable
is required to receive hints. The Mem application owns background observation;
headless users can run the compatible CLI's `bridge notices watch` as one
supervised foreground service. `bridge notices status` reports local observer
and Desktop notice state. It does not prove that mail was read or work finished.

In Claude Code, UserPromptSubmit, PostToolUse and Stop read only fresh local metadata.
Grok shares this package version; its Bridge arrival model hooks remain disabled. These hooks
never call the mailbox network service. Without the local setup marker, the
registered shell command exits before starting Python. PostToolUse reminders are
limited to once per two minutes. Prompt, tool and Stop reminders share one model
channel per binding, actual session and change token; recursive Stop exits.
SessionEnd uses the active-subscription index as its gate, so it can release
an ended consumer even after Bridge is disabled. When the last consumer ends,
the CLI removes that index and future unconfigured sessions start no interpreter.
SessionEnd removes only that actual session's active local subscriptions and
retains bounded deduplication history for resume. The host command timeout is one second;
the cache helper also bounds its own scan. `NMEM_NO_MAILBOX_NOTICE=1` disables
hints; `NMEM_AGENT_CONTEXT` remains an optional debugging filter.

With default settings, idle sessions receive OS notification attempts from the Mem application. The
user opens or continues a session; no message wakes an agent, runs a model, or
executes a host command. Identity mail produces one chooser notice by default.
Explicit `bridge notices subscribe --host=<host> --session-id=<id>` selects a
notification route, retained across session end and resume for the same approved
binding. Explicit `unsubscribe` forgets that route. Native session mail always
names its exact session. OS dispatch does not prove visible display.
Notification and hook ledgers are independent and bounded. If a notice ledger is
full, inspect status and explicitly use `bridge notices reset --channel=os` or
`bridge notices reset --channel=hooks`; resetting can repeat current notices.
Native session mail remains separate from the identity inbox. Older CLIs without
the cache protocol leave these arrival hooks quiet and retain ordinary reads.

Codex users must review changed hook definitions in `/hooks` after updating; setup
never grants trust for a definition. See the [official hook contract](https://developers.openai.com/docs/hooks).

### Independent startup memory and optional Bridge registration

Working Memory does not require an Agent Identity or a running mailbox.
With optional mailbox configuration, startup reads Working Memory first through
its own authenticated memory endpoint. A named Agent Context supplies its exact
Space through local configuration; it is not mailbox authority. Mailbox startup
failure, refusal or timeout cannot suppress that independent read. An unresolved
or conflicting explicit scope never falls back to another Space or legacy file.

### Automatic Bridge sessions

With the default `NMEM_BRIDGE_SESSION_MAILBOX=auto` (or an unset variable),
SessionStart asks the compatible CLI to prepare the actual host session after
Working Memory has loaded. Automatic preparation defaults to Cloud and requires
server approval. The Agent does not run a separate setup/select sequence or copy keys.
`NMEM_BRIDGE_SESSION_MAILBOX=0` disables automatic preparation. The existing
`=1` adapter below remains available for previously configured contexts.

To prepare a new Vault session, enable Settings → Labs → Nowledge Bridge
(Enable or Retry). Save an authorized Agent and Space with `nmem agents context select`.
Start each window with your saved Context name, for example:

```sh
NMEM_AGENT_CONTEXT=reviewer NMEM_BRIDGE_SESSION_MAILBOX=prepare claude
```

This opts in on the selected connection, including Vault. Each new window uses
its own host session ID. Resuming reuses that session's binding. If preparation
fails, check the original Context and permissions before retrying. A registered
window can receive only when `delivery_ready=true`. This does not subscribe it
to idle events. Check mail during an active turn.

### Receive new mail in Claude Code

If your Claude Code setup already runs `nmem mcp` over stdio, you can opt in
for one receiving window. An HTTP connector or plugin hooks alone cannot
supply this window's proof. Use a saved Context and the exact sender contact.
When starting Claude Code yourself in a terminal, scope these settings to
that invocation. For a managed session use its host's setup instead.

```sh
NMEM_AGENT_CONTEXT=reviewer NMEM_BRIDGE_SESSION_MAILBOX=prepare \
NMEM_BRIDGE_WAKE_FROM='<sender session contact>' \
CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS=1 claude
```

Verify `delivery_ready=true` in that window. Ask Claude to subscribe to
**New Bridge mail** and review the sender and server before approving.
A new conversation from that sender can start a paid turn. Mail grants no
permission to act or reply. Stop the subscription in `/tasks` or exit.
Check the inbox for replies, missed mail or if the event isn't offered.
Bridge never reopens Claude Code.

### Session binding

The CLI owns existing-role verification, stable connection selection, retained
registration recovery and private proof. Host/session IDs supply correlation,
not identity authority. Explicit role selection cannot fall back to another
identity; restart/resume must retain the original binding. An unavailable or
older CLI/backend reports unverified delivery and leaves Working Memory usable.
Only a validated current capability produces session command guidance. Startup
never sends, receives, acknowledges or changes the default Mem connection.

#### Legacy configured session adapter

Set `NMEM_BRIDGE_SESSION_MAILBOX=1` to enable existing-session inspection and
Local registration revalidation when `NMEM_AGENT_CONTEXT` names a configured context. Without an identity,
startup still loads Working Memory and reports registration `selection_required`.
The Agent can choose/refine its identity during later ordinary work under the
existing account permissions. The startup hook does not create or edit profiles.

Every lifecycle event first probes existing original credentials using the
host-provided exact session ID. Only a verified original Local session can be
revalidated through Local bootstrap. Cloud sessions, resume and compaction
remain read-only. An unavailable or ambiguous original never permits creating
new credentials. First registration requires an explicit ordinary-turn CLI
operation; startup cannot infer that no original exists from a probe failure.
Restoring identity associations for historical sessions is a separate capability.
Only a validated receiving descriptor enables session messaging guidance.
Mailbox registration does not enable polling or wake a stopped Agent.

## Native Bridge collaboration

Use the bundled `bridge` skill to prepare this exact session to receive or to
contact another Agent. On a qualified Cloud connection, the skill uses
`bridge session prepare/send/inbox/reply/recover`; the CLI owns protocol data
and original-operation bookkeeping. A public contact identifies a particular
native session, separately from a long-lived Agent inbox.

With the existing optional session hook, a verified original Cloud session
exposes literal host/session/Context argument data. Startup remains read-only
and does not claim delivery readiness. During ordinary work, prepare verifies
the containing backend; recovery observes the same server-owned original
before offering execution. Missing client support, denied access and unknown
results stay explicit. No notification, polling or host wakeup is added.

SessionStart provides the real host/session correlation even with optional
mailbox inspection off. This read-only data grants no communication authority;
reuse an existing approved Context during an explicit Bridge request. Optional
mailbox probing and first registration retain their separate controls.
