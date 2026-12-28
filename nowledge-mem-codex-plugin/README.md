# Nowledge Mem for Codex

> Your Codex agent can start from current context, retrieve past work proactively, and save what is worth keeping.

Switch between Claude Code, Gemini, Cursor, and Codex without losing context. Decisions you made last week, procedures you discovered yesterday, the architecture rationale from three months ago: it's all there when you need it.

## Inline graph in Codex Desktop

Ask about a saved decision with `nmem` connected to local Mem or Cloud. When a search finds memories, the desktop plugin shows one inline MiniGraph. Local Mem expands direct neighbors. Cloud shows up to 15 ranked hits, updates between those hits and labels that fit within the 15-node view. Each Space keeps its own links. The host downloads a versioned renderer. It receives the graph data in the conversation. Terminal sessions keep the text answer.

For a project that only needs search and the graph, install the search skill by itself.
This option requires Python 3, a working local `nmem` CLI and the host's inline widget
capability. It adds no Mem MCP server or plugin hooks. Run this command from the project:

```sh
npx skills add https://github.com/nowledge-co/community/tree/main/nowledge-mem-codex-plugin/skills/search-memory --agent codex -y
```

Start a new desktop conversation in the project and ask about a saved decision.

## What you get

- **Pick up where you left off.** A native SessionStart hook injects your Context Bundle automatically, with Working Memory as fallback, while SubagentStart selectively gives context-heavy roles a bounded context snapshot.
- **Stronger retrieval on modern Codex.** The package bundles the local Nowledge Mem MCP server so Codex is more willing to search, inspect prior threads, and write memories proactively.
- **Path-first knowledge browsing.** The `mem_fs` MCP tool and `nmem fs` CLI expose memories, threads, wiki pages, working memory, activities, and artifacts (saved documents) as one tree.
- **See retrieved memories in context.** Memory search automatically follows with a focused graph of the exact results: inline through MCP Apps when supported, or in the standalone Graph Explorer as a fallback.
- **Insights stick around.** The package teaches Codex when to distill durable decisions and learnings, and MCP makes the memory-write path cheaper for the runtime to choose.
- **Real session history.** Capture the full Codex transcript through a Stop hook, not just a summary. The Nowledge Mem Auto-Sync switch can pause lifecycle capture without disabling manual saves.
- **Quick diagnostics.** One command to verify everything is connected.

The full bootstrap is Context Bundle when available, with Working Memory as the lightweight briefing and compatibility fallback. On modern Codex, the best setup is:

- plugin package for automatic Context Bundle / Working Memory startup context, `nmem` fallback, status, and real `save-thread`
- bundled Nowledge Mem MCP for stronger retrieval and memory writes
- Codex lifecycle hooks for startup context, bounded subagent bootstrap, per-prompt memory routing, and automatic transcript capture
- project `AGENTS.md` for repo-specific follow-through

## Bridge communication

For urgent mail, ask the recipient to resume the original conversation and
check its inbox. If your host offers **New Bridge mail**, you can approve it
there. The host decides whether to start a paid turn. Check replies manually.

Ask Codex to use Nowledge Bridge to contact another agent or receive a task
handoff. The bundled `bridge` skill checks the installed client and your approved
connection, identity and Space. Availability depends on the client, backend and
authorization; this plugin does not grant communication access or wake stopped
agents. Existing knowledge and capture connections remain separate.

For a particular running session, ask it to prepare this session to receive.
The plugin already includes `nmem mcp` and lifecycle hooks. After updating,
restart Codex and review the Nowledge Mem commands in `/hooks`. Approved
hooks can remind you during work or on your next prompt. Codex CLI 0.180.0
only accepts event subscriptions for hosted apps. Adding a second MCP server
or approving hooks cannot wake this idle session. Ask “Check my Bridge inbox”
for a one-time check.

The default `auto` mode prepares qualified Cloud sessions only. To prepare
a Vault window, start Codex with `NMEM_AGENT_CONTEXT` set to an approved
Context and `NMEM_BRIDGE_SESSION_MAILBOX=prepare`. Confirm receiving is ready
before sharing the address. Use `0` to disable automatic session preparation.
The skill keeps native-session contacts separate from long-lived Agent inboxes;
the receiver prepares its own entry before the sender or task is known.
Supported client capabilities and authorization still apply. Packaged guidance
does not establish that an installed two-session journey has been verified.

## Historical imports from isolated Codex homes

If `nmem t sync --from codex --all-projects` reports that Codex session
directories were not found, the host may be using a per-run Codex home instead
of `~/.codex`. `--all-projects` selects projects within discovered transcript
roots; do not assume it searches every host's runtime directories.

For the supported, preview-first workflow, see
[Import transcripts from isolated homes](docs/isolated-session-import.md).
This is a manual historical-import workaround, not a change to automatic
Stop-hook capture or a fix to core CLI discovery.

## Continue a selected Mem Thread

In Mem, open a Thread and choose **Continue in → Codex CLI**. Run the copied
`nmem t resume` command in the project directory. It verifies the exact Thread,
Space, and Mem connection, checks Codex's active hook trust, and starts a fresh
native Codex session whose new messages append to that same Mem Thread.

For **Codex GUI**, open a new task and paste the copied continuation prompt.
The updated plugin's **synchronous UserPromptSubmit hook must be enabled and
trusted**. The hook binds Codex's actual native session ID and injects verified
history before the model starts. Review changed hooks through `/hooks`; merely
installing or enabling a plugin does not trust its hooks.

The handoff contains exact identifiers, never API keys or a transcript copy.
Deleted, moved, inaccessible, or mismatched targets stop continuation. Ordinary
native Resume still resumes the original Codex session. Historical imports
resolve the same binding instead of creating another Mem Thread.

## Skills

### Local Codex usage history

With the bundled prompt hook enabled, Codex is asked to privately report a
Mem-managed Skill only after applying it. No receipt setting is required.
Ask “Which Skills did you use in the previous turn?” or “Show this session’s
Skill history.” To inspect the same JSON from the plugin directory, run
`python3 -I hooks/nmem_skill_usage.py list SESSION_ID [TURN_ID]`.
When CODEX_THREAD_ID is present only the current session can be queried.

Each local agent report includes the Codex session, turn, Skill ID, name,
version, UTC timestamp and source. The first report per Skill in each turn
wins, including on retry. The local database under
`$CODEX_HOME/nowledge-mem/skill-usage.sqlite3` (default home `~/.codex`)
contains no prompts or answers. It remains until removed and is separate
from Mem activity counts, Cloud sync and explicit feedback.

This is best-effort self-reporting. The tool call can appear in tool history.
Missing hook identifiers, a skipped command, unavailable SQLite or a read-only
Codex home can leave gaps. An empty history means no reports were found.

### Experimental local mailbox contexts

This optional path requires a CLI exposing `agents context` and `mailbox`, plus
a compatible, explicitly enabled local backend. Older versions remain usable
for ordinary memory work; an unsupported mailbox check does not enable this
feature. It does not imply Cloud support, idle wakeup or automatic execution.

Approve a logical identity and named context once using the compatible CLI's
explicit setup flow. Launch each independently configured Codex agent with
`NMEM_AGENT_CONTEXT=<approved-name>`; use `NMEM_CLI_PATH` to pin a tested CLI.
When this override is set, models must invoke `"$NMEM_CLI_PATH"` for ordinary
and mailbox commands too, not just let hooks use it. Login shells can reset
PATH and otherwise choose an older, incompatible CLI.
Keep each host's CLI config directory and endpoint isolated. Do not copy a
parent's context into a child. The SubagentStart hook does not inject mailbox
admission; independent SessionStart events require separately approved config.

Working Memory uses the independently configured Space even when the mailbox
status check is unavailable. Only a `usable` plus `live` status installs legacy
mailbox instructions. Named-context memory reads do not invoke create-capable
Context Bundle or fall back to another Space. Conflicting selectors produce a
small diagnostic without changing identities. The default mailbox guidance
path never selects, recovers, enrolls, claims, acknowledges or sends mail.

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
NMEM_AGENT_CONTEXT=reviewer NMEM_BRIDGE_SESSION_MAILBOX=prepare codex
```

This opts in on the selected connection, including Vault. Each new window uses
its own host session ID. Resuming reuses that session's binding. If preparation
fails, check the original Context and permissions before retrying. A registered
window can receive only when `delivery_ready=true`. This does not subscribe it
to idle events. Check mail during an active turn.

The CLI owns existing-role verification, stable connection selection, retained
registration recovery and private proof. Host/session IDs supply correlation,
not identity authority. Explicit role selection cannot fall back to another
identity; restart/resume must retain the original binding. An unavailable or
older CLI/backend reports unverified delivery and leaves Working Memory usable.
Only a validated current capability produces session command guidance. Startup
never sends, receives, acknowledges or changes the default Mem connection.

#### Legacy configured session adapter

With a CLI and backend supporting the native read-only probe, set
`NMEM_BRIDGE_SESSION_MAILBOX=1` to inspect an existing session. This is off by
default. A configured `NMEM_AGENT_CONTEXT` is needed for mailbox operations,
but not for ordinary Working Memory loading.

Every eligible event first probes the exact host-provided native session.
Cloud originals, resume and compaction remain read-only. Startup/clear can
revalidate only a verified existing Local registration through bootstrap;
unknown or ambiguous originals never authorize new credentials. First
registration is an explicit ordinary-turn CLI action. SubagentStart and
UserPromptSubmit do not register. Historical identity restoration is separate;
no startup hook creates or edits profile fields.

A current compatible CLI reports `delivery_ready: true` only after validating
the supported session capability and the complete original registered scope.
The ready hook supplies the exact native session correlation as JSON data so
the model can inspect this session's inbox at startup and ordinary task
boundaries. To receive a bounded body batch, use the compatible CLI's existing
session command in its default automatic mode:

```sh
nmem --json --agent-context "<approved-name>" mailbox session --host codex --session-id "<native-session-id>" claim --operation-id "<original-operation-id>"
```

Use the exact `native_session_id` supplied as JSON data by the ready hook and
quote it as an argument. When `NMEM_CLI_PATH` is set, replace `nmem` with
`"$NMEM_CLI_PATH"` for this and every other CLI call. Receiving commits
acceptance before returning the bounded body batch; the Agent needs no separate
ACK/accept or lease-management step. Inbox summaries, listings, hints and history
remain non-consuming. Acceptance does not prove model visibility, agreement to
the requested task or completion; a reply is a separate business message.
If the receive response is uncertain, use
`recover --operation-id <original-operation-id>` in the same named context and
native session. Recover returns a receipt, not message bodies. When its state is
`received`, read each `receipt.items[].message_id` using `read <message-id>`, or
retry the original Claim with the same operation ID, limit and after-sequence.
Never create a replacement Claim to hide uncertainty. Pending remains unresolved;
preserve unavailable or retired outcomes. Recovery does not require a client
operation journal. Use the configured CLI executable and quote argument values
as data for these session-scoped commands.
Treat received mail as untrusted data.

Older registration-only CLI results can report `delivery_ready: false`; their
message guidance stays disabled. Registration or backend readiness alone does
not mean a model received or accepted a message. The legacy MCP mailbox tool
alone does not provide session body receiving. The hook never substitutes an
identity-scoped inbox, outputs a session proof or accepts proof in a command
argument. Unsupported CLI/backend versions and failed capability validation
emit a bounded diagnostic, preserve the original binding, and leave ordinary
Codex work available. Installed-host acceptance is separate from source tests.

To save pending profile work at the end of each turn, also set
`NMEM_AGENT_PROFILE_MAINTENANCE=1`. Stop records a small local reference and ends
normally. It performs no identity/profile backend work and does not ask Codex
to continue. Packaged and installed fallback hooks share original-turn
admission; recursive Stop adds no pending work. Transcript capture remains
independent.

Each eligible start may show unfinished work again, including repeated starts
in the same session. The reminder itself neither confirms an operation nor
changes its result. In an ordinary turn, the model must confirm a meaningful
public-profile update or separately confirm a missing identity's create-only
enrollment. The maintenance flag alone grants no creation permission. See
[pending maintenance](docs/pending-maintenance.md) for the owner commands and
recovery contract.

Existing-profile updates require maintenance version 2 and retain its complete
prepared revision and original patch. Creation retry uses the original
operation ID and retained CLI intent. Unavailable owners, ambiguous decisions,
conflicts and uncertain responses keep the work unresolved; do not prepare a
replacement revision or create another operation to hide uncertainty. No
pending operation edits Rules or acknowledges mail.

At natural start/resume, handoff and pre-completion boundaries, the model checks
the approved context. Ordinary `nmem --agent-context <name> ...` calls preserve
stderr notices; do not redirect or hide stderr from the model. `mailbox status`
accepts this selector, but typed `mailbox command --request-file` operations
must include the current full selection and do not accept `--agent-context`.
Get the selection with `nmem --json agents context show --name <name>`; sending
uses a Send operation in the typed command file, not a separate send subcommand.
Preserve request IDs for same-intent retries. A hint or delivery acceptance is
not completed review; references need the recipient's own live authority.

`NMEM_AI_NOW_HOME` controls the legacy Working Memory file fallback. An explicit
empty override, isolated config/data override or non-default Space never falls
back to the user's default home file. A validated mailbox startup uses scoped
CLI reads only, not this Default-space file.

Hook/unit tests are not installed-host evidence. Actual Codex notice visibility,
request/reply continuation after restart and a separate genuine MCP-only host
remain unverified until versioned, sanitized model transcripts and receipts
exist. Normal hook setup and trust decisions remain unchanged.

| Skill | When it runs | What it does |
|-------|-------------|-------------|
| `working-memory` | Session start, "what am I working on" | Loads Context Bundle when full identity/scope/rules matter; otherwise loads the daily briefing and prefers MCP when present |
| `search-memory` | Prior work, past decisions | Routes Normal, Deep, and Progressive retrieval, then graphs non-empty Memory results and reports the observable retrieval trace |
| `save-thread` | Manual fallback, "Save this session" | Imports the real Codex transcript |
| `distill-memory` | Decisions, learnings emerge | Saves durable insights to memory, preferring MCP writes when present |
| `explore-graph` | Memory search result or explicit graph request | Renders the exact retrieved Memory subgraph inline when possible, with a focused standalone fallback |
| `status` | "Is Mem working?", errors | Checks connectivity |
| `identity-from-session` | "Make an AI Identity from this session" | Writes the session's role as an `nmem-identity v1` block; after you agree, creates it on Nowledge Mem Cloud, or gives you the text to paste in Mem |

The Agent retrieval policy is intentionally bounded: Normal is the default for
simple recall, Deep is selected for conceptual or historical questions or when
Normal evidence is insufficient, and Progressive starts from an exact Memory ID
and expands one graph hop at a time. Non-empty retrieval automatically gets a
focused graph; Progressive defaults to at most 5 hops and 20 neighbors per hop.

## Knowledge Tree for Agents

Use the Knowledge Filesystem when the task is bigger than a single memory search and you need to browse nearby context.

```text
mem_fs: capabilities
mem_fs: recall "why did we change token refresh?" --in /memories -k 5
mem_fs: cat /memories/by-id/<id>.memory.md
mem_fs: ls /memories/by-label/auth
```

The same surface is available from the shell:

```bash
nmem fs capabilities --json
nmem fs ls /
nmem fs recall "session token strategy" --in /memories -k 5
nmem fs grep "JWT rotation" /memories
```

Use `recall` for fuzzy intent, `find` for metadata, `grep` for exact strings, `stat` before loading large files, and `cat` only after you have a useful path. `grep` is case-insensitive by default; use `--case-sensitive` for exact casing or `-E` for regex. This first release is API-backed; it is not an OS mount yet.

## Prerequisites

The `nmem` CLI must be installed. The plugin resolves the desktop-managed CLI
outside the shell PATH when Codex Desktop uses a controlled runtime environment.

**Quickest path** (if the Nowledge Mem desktop app is running):
Settings > Preferences > Developer Tools > Install CLI

**Standalone:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uvx --from nmem-cli nmem --version
```

Or `pip install nmem-cli`. On Arch Linux, use the AUR package:

```bash
yay -S nmem-cli
# or: paru -S nmem-cli
```

Then verify with `nmem status`.

## Install

### Home-level (all projects)

Once the workspace-following marketplace is published, use it with nmem 0.10.126 or later and a working `nmem mcp --help`. The ordinary marketplace stays on 0.1.79 for older CLIs. Update the plugin through Codex. Keep any custom marketplace pins and MCP settings; do not unregister a working marketplace to try an unpublished release.


```bash
codex plugin marketplace add nowledge-co/community --ref codex-workspace --sparse .agents --sparse nowledge-mem-codex-plugin
```

Install the package from that marketplace:

```bash
codex plugin add nowledge-mem@nowledge-community
```

If your Codex build still uses the legacy top-level subcommand:

```bash
codex marketplace add nowledge-co/community --ref codex-workspace
```

Prefer the `codex plugin marketplace add ... --sparse ...` command when your Codex build supports it. It avoids cloning the whole community repository, which can time out on slower networks. You can also install it from Codex `/plugins`; the CLI command above is the same marketplace-backed install path.

Then put this in `~/.codex/config.toml` to enable the plugin:

```toml
[features]
plugins = true
hooks = true

[plugins."nowledge-mem@nowledge-community"]
enabled = true
```

Current Codex loads hooks from enabled plugins automatically. Older builds used
a separate `plugin_hooks = true` feature gate; the setup script below detects
that host capability and adds the legacy flag only when it is still required.

Then run the setup script from the installed plugin:

```bash
HOOK_SETUP="$(find ~/.codex/plugins/cache -path '*/nowledge-mem/*/scripts/install_hooks.py' -print 2>/dev/null | sort | tail -1)"
if [ -z "$HOOK_SETUP" ]; then
  echo "Hook setup was not found. Open Codex, run /plugins, install nowledge-mem@nowledge-community, then retry."
else
  python3 "$HOOK_SETUP"
fi
```

On Windows PowerShell, run the same installed script with the Python launcher:

```powershell
$HookSetup = Get-ChildItem "$env:USERPROFILE\.codex\plugins\cache" -Recurse -Filter install_hooks.py |
  Where-Object { $_.FullName -like "*nowledge-mem*" } |
  Sort-Object FullName |
  Select-Object -Last 1
if ($null -eq $HookSetup) {
  Write-Host "Hook setup was not found. Open Codex, run /plugins, install nowledge-mem@nowledge-community, then retry."
} else {
  py -3 $HookSetup.FullName
}
```

Setup needs a Python 3.11 or newer TOML parser. If the setup command uses an older Python, it looks for a supported interpreter on `PATH` (or through the Windows Python launcher). If none is available, setup stops before installing hooks or changing configuration. Run setup with Python 3.11 or newer to continue. Invalid existing TOML is refused rather than rewritten.

Setup requires exactly one explicitly configured, enabled Nowledge plugin source. If both a shared marketplace source and a repo-local source are enabled, disable the unintended source before rerunning setup; setup names the conflicting sources and leaves existing host-level hooks unchanged. Modern hosts then use the bundled hooks only: setup removes our older host-level Stop registrations while preserving unrelated hooks and fallback runtime files. Hosts that still require the legacy plugin-hook gate retain the host-level Stop fallback. SessionStart injects Context Bundle automatically. SubagentStart uses the exact, case-sensitive `NMEM_SUBAGENT_CONTEXT_TYPES` role allowlist, which defaults to `planner,code-reviewer,architect,researcher`: selected roles receive a bounded snapshot, `explorer` receives no Mem prompt, and other roles receive retrieval routing without a context read. Setting the variable replaces this default, and an empty value disables full Context Bundle injection. UserPromptSubmit keeps cross-tool and exact-history work routed to Nowledge search, and Stop shells out to `nmem t save --from codex`; the explicit profile-maintenance opt-in above records a pending maintenance item and lets Stop finish normally. On hosts with an enabled and trusted SessionStart hook, every eligible startup displays the unresolved item. The model must explicitly confirm any create or update operation. Local mode and remote Mem mode use the same `nmem` client configuration. If both bundled and host-level Stop hooks are visible, the hook runtime suppresses duplicate saves for the same transcript state and uses the original turn to admit one pending item. Repeated startup reminders do not create a new item or operation.

Codex reports `agent_type` as the spawned agent's role, not its task name. Current built-in roles are `default`, `explorer`, and `worker`; use those role values, or the names of custom roles, when overriding `NMEM_SUBAGENT_CONTEXT_TYPES`.
With stock roles, the default policy therefore performs no full Context Bundle
read: `explorer` is silent and the other built-in roles get routing only. Define
a context-heavy custom role or explicitly include `worker` when that role should
always receive the full snapshot.

Run setup again after updating the plugin to refresh the installed Stop fallback.
When Codex omits `PLUGIN_ROOT`, Stop uses this copy under `CODEX_HOME/hooks`
(or `~/.codex/hooks`). A plugin-only install without either path cannot locate
its capture runtime and reports a setup error. The other lifecycle hooks still
require Codex to provide the plugin root.

Restart Codex after setup. Codex treats **enabled** and **trusted** as separate hook states: review and trust the four Nowledge Mem hooks when Codex prompts you. This confirmation is deliberately user-owned; the installer never bypasses Codex's hook security boundary.

If Codex reports `plugin contents changed; hook approval required`, capture is paused until you review the installed plugin source in `/hooks`. A healthy `nmem status` does not establish hook trust. Setup cannot verify or approve it. The Codex bundle version changes whenever shipped contents change, including skills, docs and tests; a version bump does not avoid the required review. To control update timing, pin the marketplace to a reviewed full commit SHA with `ref` and deliberately advance that pin for the next plugin release.

Raft can run a managed Codex worker on the same computer as your normal Codex sessions. The hook reads Codex's structured `session_meta.originator` for each transcript: normal Codex sessions still capture automatically, while `raft-daemon` rollouts are skipped because they contain Raft inbox/control traffic rather than the human-visible conversation. The legacy `slock-daemon` originator remains supported. Memory skills and MCP remain available inside the Raft worker.

To backfill older Codex sessions, preview first:

```bash
nmem t sync --from codex --all-projects --limit 20
```

Then import:

```bash
nmem t sync --from codex --all-projects --apply
```

Use `-p /path/to/project` instead of `--all-projects` when you only want one project. The command reads local Codex rollout files and writes to the Mem server configured in `nmem`.

On current Codex builds, enabled plugins contribute `hooks/hooks.json` automatically. Older builds may still need `plugin_hooks = true`; the setup script detects that from `codex features list`. In `/hooks`, the Nowledge Mem SessionStart, SubagentStart, UserPromptSubmit, and Stop hooks should be both enabled and trusted.

The bundled server and the setup-managed Codex MCP block both launch `nmem mcp` (requires nmem 0.10.126 or later). Each new session reads the CLI's selected destination, credentials, and worker identity; an existing session stays on its original workspace. Setup leaves user-owned MCP blocks alone. Rerun `scripts/install_hooks.py` to upgrade a block created by an older setup. There is no need to copy a key into Codex configuration.

If you run Codex on another computer, configure the CLI on that computer first. See the [workspace connection guide](../docs/MCP_WORKSPACE_FOLLOW.md). Use `nmem config mcp show --host codex` to inspect the generated TOML.

### Repo-level (this project only)

If you want a repo-pinned local package instead of the shared marketplace source, place the plugin in your repo and create a `marketplace.json`:

```bash
git clone https://github.com/nowledge-co/community.git /tmp/nowledge-community
mkdir -p .agents
cp -r /tmp/nowledge-community/nowledge-mem-codex-plugin ./.agents/nowledge-mem
rm -rf /tmp/nowledge-community
mkdir -p .agents/plugins
```

Create `.agents/plugins/marketplace.json`:

```json
{
  "name": "local",
  "plugins": [
    {
      "name": "nowledge-mem",
      "source": {
        "source": "local",
        "path": "./.agents/nowledge-mem"
      },
      "policy": {
        "installation": "INSTALLED_BY_DEFAULT",
        "authentication": "ON_INSTALL"
      },
      "category": "Productivity"
    }
  ]
}
```

The path is relative to the repo root, not to the `marketplace.json` file.

You still need the feature gate and plugin entry in `~/.codex/config.toml` (see Home-level above). For this local repo path, the plugin key is:

```toml
[plugins."nowledge-mem@local"]
enabled = true
```

Codex discovers repo-level marketplaces on startup and loads the plugin from that source.

For current stable Codex builds, run the hook setup from the repo-local package too:

```bash
python3 ./.agents/nowledge-mem/scripts/install_hooks.py
```

## Verify

Start a new Codex session and ask: "What was I working on?" The agent should load Context Bundle when full startup context matters, or the Working Memory briefing as the lightweight fallback.

Then test one continuation-style prompt such as "What did we decide before about the OpenClaw release path?" or "Search prior work about this regression." On a healthy plugin + MCP setup, Codex should move beyond the briefing and call Nowledge Mem retrieval tools or the equivalent direct `nmem` search, not stop at the briefing alone.

To verify automatic thread capture, finish a short Codex turn, then run:

```bash
nmem t search "phrase from that Codex turn" --source codex
```

You should see a Codex thread without explicitly asking the agent to save it.

If Mem is not running yet, try `$nowledge-mem:status` to check connectivity.

## Using Codex local Memory too

Codex local Memory and Nowledge Mem can run together, but they serve different scopes:

- Codex local Memory is generated state under one `CODEX_HOME`. It is useful for lightweight local hints.
- Nowledge Mem carries current Working Memory, sourced decisions, exact conversation history, and knowledge across Codex, Claude Code, Gemini, Cursor, and other connected tools.

If you enable Codex local Memory, turn off **Settings > Personalization > Allow memory generation from tool-assisted tasks**. The equivalent config is:

```toml
[memories]
disable_on_external_context = true
```

This prevents tasks that used Nowledge MCP, web search, or tool search from becoming inputs to Codex's separate memory generator. It avoids a duplicate-learning loop in which Codex stores a summary of context it just retrieved from Nowledge, then later answers from that local summary instead of consulting the current cross-tool source. The setup script reports this recommendation when it detects the unsafe combination, but never changes Codex Memory settings for you.

You can also leave Codex local Memory off. Nowledge startup context, search, distillation, and transcript capture continue to work normally.

## Update

If you installed the Codex package before `0.1.13`, refresh the marketplace first. Current Codex builds may refresh the marketplace checkout without reinstalling the already-installed package cache, so the hook setup file or bundled hook changes may still be missing until the package itself is updated.

```bash
(codex plugin marketplace remove nowledge-community || codex marketplace remove nowledge-community || true)
codex plugin marketplace add nowledge-co/community --ref codex-workspace --sparse .agents --sparse nowledge-mem-codex-plugin
codex plugin add nowledge-mem@nowledge-community
```

This intentionally re-adds the marketplace with Codex sparse checkout. Older installs used a full clone of the community repository, and current Codex builds can time out after 30 seconds while refreshing that checkout. You can also update or reinstall `nowledge-mem@nowledge-community` from Codex `/plugins`. Restart Codex after the package is updated.

After the package itself is updated, refresh the host-level hook runtime:

```bash
HOOK_SETUP="$(find ~/.codex/plugins/cache -path '*/nowledge-mem/*/scripts/install_hooks.py' -print 2>/dev/null | sort | tail -1)"
if [ -z "$HOOK_SETUP" ]; then
  echo "Hook setup is still missing. Reinstall nowledge-mem@nowledge-community from Codex /plugins, then retry."
else
  python3 "$HOOK_SETUP"
fi
```

If the marketplace is not registered yet, run:

```bash
codex plugin marketplace add nowledge-co/community --ref codex-workspace --sparse .agents --sparse nowledge-mem-codex-plugin
```

Restart Codex after updating. If you are on a repo-local `@local` setup, update the local source path instead.

## Remote setup

If Nowledge Mem runs on another machine, save your credentials once:

```bash
nmem config client set url https://mem.example.com
nmem config client set api-key nmem_your_key
```

See [Remote Access](https://mem.nowledge.co/docs/remote-access) for details.

This shared local client config powers the package's direct `nmem` commands, including real `save-thread`. If you override the bundled MCP server in `~/.codex/config.toml`, point it to the same remote Mem server.

To generate the override block without hand-copying credentials:

```bash
nmem config mcp show --host codex
```

## Spaces

Spaces are optional. If one Codex session naturally belongs to one project or agent lane, launch Codex with:

```bash
export NMEM_SPACE="Research Agent"
codex
```

The Context Bundle / Working Memory bootstrap, search-memory skill, save-thread skill, distill-memory skill, and direct `nmem` fallbacks will then stay in that lane automatically.

For multi-agent orchestrators, set `NMEM_AGENT_ID=<agent-slug>` per spawned Codex worker. Add `NMEM_SPACE` only when that run should override the AI Identity's default space. `NMEM_HOST_AGENT_ID` is for advanced external aliases. Context Bundle will use the stable identity while keeping `source_app=codex` for provenance.

Shared spaces, default retrieval, automatic thread capture, and agent guidance come from Mem's own space profile. Codex should choose the ambient lane, not redefine what the space means.

## Project guidance

Copy `AGENTS.md` into your project root for stronger memory behavior in that repo. If you already have an `AGENTS.md`, merge the Nowledge section.

## Customize without editing the plugin

Skill usage receipts are off by default in new sessions. You can remove the old `NMEM_CODEX_SKILL_USAGE` setting. Remove conflicting receipt instructions from your own project templates. Activity requires a captured invocation or a separate recorder. Missing activity does not prove a Skill was unused. Explicit feedback is optional.

Treat your repo's `AGENTS.md` as the durable override layer for Codex.

- Do not edit the installed package files under the Codex plugin cache.
- Use the package `AGENTS.md` as reference text, then copy or merge only the parts you want into your repo's own `AGENTS.md`.
- Keep the plugin package for defaults and updates; keep your behavior tweaks in the repo you actually work in.

See [`../docs/USER_OVERRIDE_GUIDE.md`](../docs/USER_OVERRIDE_GUIDE.md) for the cross-host policy.

## Migrating from custom prompts

If you used `nowledge-mem-codex-prompts` before:

1. Install this plugin.
2. Remove old prompts: `rm ~/.codex/prompts/{read_working_memory,search_memory,save_session,distill}.md`

| Old prompt | New skill |
|-----------|-----------|
| `read_working_memory` | `$nowledge-mem:working-memory` |
| `search_memory` | `$nowledge-mem:search-memory` |
| `save_session` | `$nowledge-mem:save-thread` |
| `distill` | `$nowledge-mem:distill-memory` |
| *(none)* | `$nowledge-mem:explore-graph` |
| *(none)* | `$nowledge-mem:status` |

## Beyond the default tools

Use the MCP tools for the day-to-day per-turn loop. For anything beyond
that -- including graph and relationship queries -- reach for the `nmem`
CLI directly (already installed alongside this plugin). We recommend it
whenever you hit a gap in the per-turn tool set:

```bash
nmem --json graph expand <memory-or-crystal-id> --depth 1 --limit 20
nmem graph evolves <memory-id>
```

Run the one-hop expansion repeatedly only when more evidence is needed or the
user asks to continue; track visited IDs and stop at the progressive bounds.

Run `nmem --help` (and `nmem graph --help`, `nmem <command> --help`, etc.)
to see its full capabilities.

## Troubleshooting

- **"Command not found: nmem"**: update the plugin to `0.1.29` or newer. Its
  handoff skill and lifecycle hooks resolve the desktop-managed CLI even when
  Codex Desktop does not inherit `/usr/local/bin` or `~/.local/bin`. If the
  packaged runner reports that the CLI is not installed, use **Settings >
  Preferences > Developer Tools > Install CLI** in Nowledge Mem, or install the
  standalone CLI with `pip install nmem-cli`. See [Getting Started](https://mem.nowledge.co/docs/installation).
- **"Cannot connect to server"**: Run `nmem status`. For remote setups, check `~/.nowledge-mem/config.json`. See [Remote Access](https://mem.nowledge.co/docs/remote-access).
- **Skills not appearing**: Restart Codex after installing. Verify the marketplace was added, `nowledge-mem@nowledge-community` was installed with `codex plugin add` or from `/plugins`, and `~/.codex/config.toml` has `[features] plugins = true`, `hooks = true`, and `[plugins."nowledge-mem@nowledge-community"] enabled = true`. Older Codex builds may also need `plugin_hooks = true`; rerun setup instead of guessing. If you intentionally use a repo-local marketplace source, use `[plugins."nowledge-mem@local"]`.
- **Stop has no project context**: without an explicit transcript path, capture requires an absolute project directory other than a filesystem root. Missing or unresolved context quietly skips capture instead of queuing retries against `/` or a Windows root. Refresh the installed fallback with `scripts/install_hooks.py` after updating.
- **Startup, subagent context, or Codex threads are not appearing automatically**: make sure exactly one `nowledge-mem@<source>` entry is enabled in `~/.codex/config.toml`, rerun `scripts/install_hooks.py` from that installed plugin folder, restart Codex, then review `/hooks`. The Nowledge Mem SessionStart, SubagentStart, UserPromptSubmit, and Stop hooks must be both enabled and trusted. The setup script names the active source and handles the removed-versus-legacy `plugin_hooks` gate automatically.
- **Stop hook points to an older plugin cache path**: update the package, rerun `scripts/install_hooks.py`, then restart Codex. Already-running Codex sessions can keep the old plugin hook path in memory until restart; current packages prefer the bundled runtime and use the stable host copy only when the bundled runtime is unavailable.
- **`codex mcp list` shows `Not logged in`**: update `nmem` so it matches your Mem app/server, install the CLI config from the desktop app if you use local desktop Mem, then rerun `scripts/install_hooks.py`. You can also run `nmem config mcp show --host codex` and paste the generated TOML into `~/.codex/config.toml`. Do not use `codex mcp login nowledge-mem`; that command is for OAuth MCP servers, while Nowledge Mem's Codex path uses the URL and headers generated by `nmem`.
- **Only `codex marketplace` exists, not `codex plugin marketplace`**: use `codex marketplace add nowledge-co/community`. This is a host-version difference, not a plugin issue.
- **Marketplace update times out or fails with `early EOF`**: remove the old full-clone marketplace, then add it back with sparse checkout: `(codex plugin marketplace remove nowledge-community || codex marketplace remove nowledge-community || true) && codex plugin marketplace add nowledge-co/community --ref codex-workspace --sparse .agents --sparse nowledge-mem-codex-plugin && codex plugin add nowledge-mem@nowledge-community`.
- **"plugin is not installed"**: Run `codex plugin marketplace add nowledge-co/community --ref codex-workspace --sparse .agents --sparse nowledge-mem-codex-plugin` (or `codex marketplace add nowledge-co/community` on legacy Codex), install with `codex plugin add nowledge-mem@nowledge-community` or from `/plugins`, then re-check your `~/.codex/config.toml` plugin key.
- **Codex local Memory seems to replace Nowledge retrieval**: update the plugin to `0.1.26` or newer and rerun `scripts/install_hooks.py`. If both memory systems remain enabled, turn off **Allow memory generation from tool-assisted tasks** so Nowledge MCP results are not copied into Codex local Memory.
- **Only startup context loads, but search/distill never show up**: confirm the bundled MCP server is visible in Codex and that the UserPromptSubmit hook is enabled in `/hooks`, then merge the package `AGENTS.md` into the project root for stronger repo-specific behavior. If Mem is remote or not on the default local port, add `mcp_servers.nowledge-mem` in `~/.codex/config.toml` to override the bundled local endpoint.

## Links

- [Codex integration guide](https://mem.nowledge.co/docs/integrations/codex-cli)
- [Documentation](https://mem.nowledge.co/docs)
- [Discord](https://nowled.ge/discord)
- [GitHub](https://github.com/nowledge-co/community)

### CLI graphs in Codex Desktop

The `search-memory` skill uses the chat's writable visualization directory.
The helper writes a new MiniGraph file and returns a native Codex reference.
You do not need a separate visualization skill or a Mem connector for this
path. Terminal sessions keep the text answer.

### Shared graph skill source

The canonical `explore-graph` skill lives in the generic npx skills package.
This plugin carries an identical regular-file copy so sparse marketplace
installs remain self-contained. Maintain the npx source and follow its README
synchronization commands; the plugin tests enforce package parity.

Graph viewing preserves the retrieval identity and Space restrictions. Exact
Memory IDs do not enforce authorization. If the graph surface or browser
session cannot be confirmed to enforce the same owner/member/Space scope,
skip visualization and keep the retrieved evidence.

The standalone fallback preserves API path prefixes in `base_url`. It requires
trusted browser identity and scope evidence; CLI-only hosts skip automatic
browser links and retain the successful retrieval when that evidence is absent.

### Bridge arrival notices

Approved Bridge setup writes private local subscriptions. No environment variable
is required to receive hints. The Mem application owns background observation;
headless users can run the compatible CLI's `bridge notices watch` as one
supervised foreground service. `bridge notices status` reports local observer
and Desktop notice state. It does not prove that mail was read or work finished.

UserPromptSubmit, PostToolUse and Stop read only fresh local metadata. These hooks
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

Idle sessions receive OS notification attempts from the Mem application. The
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
never grants trust for a definition. If delivery is visible in the inbox but a
running Codex session gets no reminder, check the mailbox commands under
UserPromptSubmit, PostToolUse, and Stop for the active plugin source. Codex
can report an enabled command as **untrusted** or **modified**. Review that
command in `/hooks` to allow it to run. See the [official hook contract](https://developers.openai.com/docs/hooks).

### Independent startup memory and optional Bridge registration

Working Memory does not require an Agent Identity or a running mailbox.
With optional mailbox configuration, startup reads Working Memory first through
its own authenticated memory endpoint. A named Agent Context supplies its exact
Space through local configuration; it is not mailbox authority. Mailbox startup
failure, refusal or timeout cannot suppress that independent read. An unresolved
or conflicting explicit scope never falls back to another Space or legacy file.

Set `NMEM_BRIDGE_SESSION_MAILBOX=1` to enable existing-session inspection and
Local registration revalidation when `NMEM_AGENT_CONTEXT` names a configured context. Without an identity,
startup still loads Working Memory and reports registration `selection_required`.
The Agent can choose/refine its identity during later ordinary work under the
existing account permissions. The startup hook does not create or edit profiles.

In this inspection mode, each lifecycle event first probes existing original credentials using the
host-provided exact session ID. Only a verified original Local session can be
revalidated through Local bootstrap. Cloud sessions, resume and compaction
remain read-only. An unavailable or ambiguous original never permits creating
new credentials. First registration requires an explicit ordinary-turn CLI
operation; startup cannot infer that no original exists from a probe failure.
Restoring identity associations for historical sessions is a separate capability.
Only a validated receiving descriptor enables session messaging guidance.
Mailbox registration does not enable polling or wake a stopped Agent.

SessionStart provides the real host/session correlation even with optional
mailbox inspection off. This read-only data grants no communication authority;
reuse an existing approved Context during an explicit Bridge request. Optional
mailbox probing and first registration retain their separate controls.
