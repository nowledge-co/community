# Nowledge Mem for Pi

Cross-tool memory for Pi. Your decisions, preferences, and procedures persist across sessions and across every AI tool you use.

## Continue a selected Mem Thread

Open a Thread in Mem, choose **Continue in → Pi**, and run the copied
`nmem t resume` command in the project directory. Use an updated `nmem` CLI and
the installed `nowledge-mem-pi` package. The launcher loads the verified extension
explicitly and passes the exact Thread, Space, and Mem connection identifiers.

Pi starts a fresh native session. Its input hook binds that session to the
selected Mem Thread and injects verified history into the system prompt before
the model starts. New messages, restarts, and history sync keep using the same
Mem Thread. Each native session retains its own message IDs and sync cursor.
If the target was deleted, moved, or is inaccessible, continuation stops rather
than creating another Thread. A new Pi session without a handoff remains independent.

The copied handoff contains no API key or conversation transcript. Native
`pi --session` continues to resume a Pi session directly.

## What You Get

Pi gains a native extension plus six skills:

- Completed Pi conversations sync into Nowledge Mem as searchable threads
- Automatic capture keeps user/assistant text, including commentary, attachment
  captions and full long messages. Tool activity, thinking, shell output, custom
  extension context and internal summaries are excluded. Binary attachments are
  not uploaded or replaced with synthetic placeholders. Previously stored Threads
  and the separate `nmem t sync --from pi` history importer are unchanged.
- Context Bundle or Working Memory is injected at Pi startup when available
- Search, thread lookup, and distillation stay available through skills and the `nmem` CLI
- Remote Mem works through `~/.nowledge-mem/config.json` or `NMEM_API_URL` / `NMEM_API_KEY`

| Skill | What it does |
|-------|-------------|
| `read-working-memory` | Loads your daily briefing at session start: focus areas, priorities, recent changes |
| `search-memory` | Searches past decisions, procedures, and preferences when context would help |
| `distill-memory` | Saves decisions, insights, and procedures as durable memories |
| `save-thread` | Creates a curated handoff summary when you explicitly want one |
| `status` | Checks Nowledge Mem server connectivity |

## Cindy-hosted Pi sessions

When Cindy supplies both `CINDY_PI_SESSION_ID` and `CINDY_PI_PERMISSION_FILE`,
automatic capture removes recognized leading wire notes added by Cindy 0.1.121:
WeChat channel headers, directory grants, UI language and client/device notes,
side-chat notes and explicitly delimited handoff, context rebuild and fork records. Empty
internal messages are omitted; the actual question and assistant text remain.
WeChat channel kind, display names and explicit speaker ownership are retained
in message `metadata.cindy_origin`. Group speakers and explicitly non-owner
private senders also retain a short speaker label in the text, using their
display name when available or the verified group/non-owner role otherwise,
because Thread views may omit message metadata. Transport chat/user/device identifiers
from those headers are omitted. The permission file itself is not read.

For Cindy side chats, a native fork header and the first user turn at or after
the session's creation time must identify a complete side-chat note. Capture
then begins at that turn, excluding inherited main/ancestor messages while
preserving new occurrences, native IDs and acknowledged suffixes. Thread
metadata records `pi_side_session` and, when available from the native parent
filename, `pi_parent_session_id`; parent paths and content are not uploaded.
A Cindy fork with no user turn of its own is not captured yet. Ordinary forks
keep their existing full-branch policy; missing or ambiguous fork timestamps
do not cause history to be removed.

Cindy forks also ignore continuation markers copied from an ancestor, including
before their first user turn. Such a marker cannot bind the child to the
parent's selected Mem Thread. A child's own saved marker and explicit Thread
continuation still use the existing verification and fresh-session checks.

Ordinary Pi sessions do not enable this text filter. Unknown or incomplete
notes, quoted/fenced examples and assistant responses are preserved. Matching
is limited to complete known templates at the start of a user message, not
keywords throughout the conversation. Existing saved Threads and the separate
CLI history importer are not rewritten by this filter.

## Prerequisites

1. **Nowledge Mem** desktop app running, or a remote server.
2. **`nmem` CLI** in your PATH:

```bash
pip install nmem-cli    # or: pipx install nmem-cli
# Arch Linux: yay -S nmem-cli  # or: paru -S nmem-cli
nmem status             # verify connection
```

On Windows/Linux with the Nowledge Mem desktop app, `nmem` is already bundled.

## Install

**Via Pi package manager:**

```bash
pi install npm:nowledge-mem-pi
```

**Manual install:**

Copy the `skills/` directory and complete extension into your Pi config.
The App's **Continue in → Pi** launcher requires the package-manager install above.

```bash
# Global skills
cp -r skills/* ~/.pi/agent/skills/
mkdir -p ~/.pi/agent/extensions/nowledge-mem
cp extensions/*.ts ~/.pi/agent/extensions/nowledge-mem/
mv ~/.pi/agent/extensions/nowledge-mem/nowledge-mem.ts ~/.pi/agent/extensions/nowledge-mem/index.ts

# Or project-local skills
cp -r skills/* .pi/skills/
mkdir -p .pi/extensions/nowledge-mem
cp extensions/*.ts .pi/extensions/nowledge-mem/
mv .pi/extensions/nowledge-mem/nowledge-mem.ts .pi/extensions/nowledge-mem/index.ts
```

## Verify

Start a Pi session and check connectivity:

```
> check my Nowledge Mem status
```

Pi should run `nmem --json status` and report the server connection.

Then have a short Pi exchange and check recent threads:

```bash
nmem t list --source pi -n 5
```

To confirm startup context injection, start a new Pi session and ask what Nowledge Mem context was provided. Pi should reference the injected Context Bundle or Working Memory without needing to run the `read-working-memory` skill again.

## Import Older Pi Sessions

The extension keeps new Pi conversations synced automatically. To backfill sessions that happened before you installed the package, run the history sync command.

Preview first. This scans Pi session files and makes no changes:

```bash
nmem t sync --from pi --limit 20
```

Import after the preview looks right:

```bash
nmem t sync --from pi --apply
```

The command uses the same local or remote Mem configuration as the extension: `~/.nowledge-mem/config.json`, `NMEM_API_URL`, `NMEM_API_KEY`, and optional `NMEM_SPACE`. It is safe to rerun: thread IDs come from Pi session IDs, and messages use stable Pi entry IDs with backend deduplication.

Useful options:

```bash
nmem t sync --from pi --session-dir ~/.pi/agent/sessions --limit 20
nmem t sync --from pi --space work --apply
nmem t sync --from pi --space-id sp_work_ab12cd34 --apply
```

When you pass `--session-dir`, only that directory is scanned. Without it, the command uses Pi's standard session locations.

If your installed `nmem` does not have `t sync` yet, use the package fallback:

```bash
npx -p nowledge-mem-pi nowledge-mem-pi-sync --apply
```

## Update

For a user-wide npm installation, update only the Mem extension. This ignores
project-local settings. Running `pi update` alone updates Pi itself.

```bash
pi update --extension npm:nowledge-mem-pi --no-approve
```

## Project Guidance

For behavioral guidance that shapes how Pi uses these skills (when to search, when to save, retrieval routing), see [AGENTS.md](AGENTS.md). Place it alongside your project configuration so Pi follows it automatically.

## Customize without editing the package

Use your project's own `AGENTS.md` as the override layer for Pi.

- Keep the package skills as shipped defaults
- Copy or merge the package `AGENTS.md` into your project config area
- Do not patch installed package files under the Pi package cache

That keeps your custom behavior durable across package updates.

## Troubleshooting

**nmem not found:** Install with `pip install nmem-cli`, `pipx install nmem-cli`, or on Arch Linux `yay -S nmem-cli` / `paru -S nmem-cli`.

**Server not running:** Start the Nowledge Mem desktop app, or run `nmem serve` on your server.

**Remote setup:** Create `~/.nowledge-mem/config.json` with `{"apiUrl": "...", "apiKey": "..."}`, or set `NMEM_API_URL` and `NMEM_API_KEY` environment variables. The extension uses the same config for automatic thread sync.

**Check status:** Ask Pi to run the `status` skill, or run `nmem status` directly.

**Extension diagnostics:** Automatic sync failures retry on a later lifecycle event without writing raw diagnostics into Pi's interactive editor. Set `NMEM_PLUGIN_DEBUG=1` before starting Pi when troubleshooting the extension itself.

**Slow thread sync:** Thread writes allow 120 seconds by default. If a remote or heavily loaded Mem server needs a different budget, set `NMEM_SYNC_TIMEOUT_MS` before starting Pi. Values are interpreted as milliseconds and bounded between 1 second and 30 minutes. A timeout is not retried immediately because the server may have completed the write after the client stopped waiting; the next lifecycle sync safely reconciles the transcript using stable message IDs.

## Links

- [Documentation](https://mem.nowledge.co/docs/integrations/pi)
- [All Connectors](https://mem.nowledge.co/docs/integrations)
- [GitHub](https://github.com/nowledge-co/community)

---

Made with care by [Nowledge Labs](https://nowledge-labs.ai)

## Bridge mailbox

Ask Pi “Use Nowledge Bridge to ask my release agent to review this change.” Pi can find the recipient, send from your approved mailbox and reply to the original message. You can also ask it to check for replies.

Set `NMEM_AGENT_CONTEXT` to an approved Cloud Context in the agent process to enable the startup inbox reminder by default (set `NMEM_BRIDGE_INBOX_ON_START=0` to disable). The hook asks the current session to check one inbox page through `nmem bridge` for the exact Space. The agent uses the same CLI and Context to discover contacts, send, open, and reply.

### Wake this Pi window for Bridge mail

Ordinary installs keep checking notices on turns. To opt in, launch Pi with a
named `NMEM_AGENT_CONTEXT`, `NMEM_BRIDGE_SESSION_MAILBOX=prepare`, and
`NMEM_BRIDGE_WAKE_FROM` set to the exact Bridge contact you approve. Use a
native `nmem` executable with Bridge Events support (set `NMEM_CLI_PATH` if
necessary). Run `/bridge-wake` and wait for the active confirmation. This can
start a model turn and incur usage. Only a fixed new-mail notice enters Pi.
While Pi is busy, new mail waits for one inbox check when Pi settles,
including after manual compaction finishes or is cancelled. Aborting
the run discards that pending wake. You can still check your inbox manually.
Mail does not authorize a reply. Use `/bridge-wake off` to stop. Switching
sessions or quitting also stops listening. After a disconnect check your
inbox before restarting. Use only one listener per window.
