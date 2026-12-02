---
name: save-thread
description: Save the real Claude Code or Grok Build session messages only when the user explicitly requests it. Also use it to save or move the current conversation to a Space the user names. Use nmem t save to import the recorded session, not a summary-only checkpoint.
---

# Save Thread

## When to Save

**Only when user explicitly says:**
"Save this session" | "Checkpoint this" | "Record conversation" | "Save this conversation to the Test Space"

Never auto-save or suggest.

## Tool Usage

Use `nmem t save` to import the current session. Use `claude-code` in Claude Code and `grok` in Grok Build:

```bash
# Save current session for current project
nmem t save --from claude-code
# In Grok Build:
nmem t save --from grok

# Save with custom summary
nmem t save --from claude-code -s "Brief summary of what was accomplished"
# In Grok Build:
nmem t save --from grok -s "Brief summary of what was accomplished"

# Save all sessions for current project
nmem t save --from claude-code -m all
# In Grok Build:
nmem t save --from grok -m all

# Save for specific project path
nmem t save --from claude-code -p /path/to/project
# In Grok Build:
nmem t save --from grok -p /path/to/project
```

**Options:**
- `--from`: Source app (`claude-code` for Claude Code, `grok` for Grok Build)
- `-s, --summary`: Optional brief summary (recommended)
- `-m, --mode`: `current` (default, latest session) or `all` (all sessions)
- `-p, --project`: Project directory path (defaults to current directory)
- `--truncate`: Truncate large tool results (>10KB)

**Behavior:**
- Auto-detects sessions from `~/.claude/projects/` for Claude Code or `~/.grok/sessions/` for Grok Build
- Idempotent: Re-running appends only new messages
- Thread ID: Auto-generated as `claude-code-{session_id}` or `grok-{session_id}`

## Save or move to a Space the user names

For requests such as "save this conversation to the Test Space". Act on this
conversation only. Never create a Space or change a folder's Space.

1. Read the current session ID: `$CLAUDE_CODE_SESSION_ID` in Claude Code. In Grok Build, use the session ID the host provides, `--from grok` and `grok-<session-id>`. If it is empty, say the session could
   not be identified and stop. Do not pick the newest session instead.
2. Check for the Thread: `nmem --json t show claude-code-<session-id> -n 1`.
3. If it exists, preview with
   `nmem --json t move claude-code-<session-id> --to-space "<name>" --dry-run`. If the target is a
   shared Space or the preview shows people who cannot read the Thread today,
   name the Space and ask before continuing. Then move the same Thread:
   `nmem --json t move claude-code-<session-id> --to-space "<name>" --force`.
   If it is already in that Space, there is nothing to move.
4. If it does not exist, and the target is shared, ask first. Then run
   `nmem --json t save --from claude-code --session-id <session-id> --space "<name>"`.
5. Read it back: `nmem --json t show claude-code-<session-id> -n 1 --space "<name>"`. Report the
   Space and message count it returns. Say it was saved only if this succeeds.

To check names and sharing, use `nmem --json spaces list` and
`nmem --json spaces show "<name>"`.

If the name is ambiguous, unknown or not writable, report that cause, change
nothing and ask which Space to use. Do not fall back to Default. Later messages
continue in the chosen Space unless the host sets `NMEM_SPACE`, which still
selects that Space for automatic saves; tell the user when it is set.

## Thread vs Memory

Thread = real session messages | Memory = distilled insights (different purposes, can do both)

## Response

```
✓ Thread saved
Summary: {summary}
Messages: {count}
Thread ID: claude-code-{session_id} or grok-{session_id}
```

## Troubleshooting

If `nmem` is not in PATH: `pip install nmem-cli`, or on Arch Linux `yay -S nmem-cli` / `paru -S nmem-cli`

For remote servers: run `nmem config client set url https://...` and `nmem config client set api-key ...` once on this machine.

Run `/status` to check server connection.
