---
name: save-thread
description: Save the current Codex session so the user can find it later or resume from another tool. Trigger only when the user explicitly asks to save or preserve this conversation, or to save or move it to a named Space.
---

Save the actual Codex session transcript, not a summary, so it can be searched, resumed, or referenced from any connected tool.

MCP retrieval and memory-write tools do not replace this path. Real Codex thread import still goes through `nmem t save --from codex`.

## Command

Run the platform-specific packaged runner under `scripts/`, resolving that path
relative to this `SKILL.md` as required by Codex's skill rules. The runner
locates the installed desktop or standalone CLI even when Codex Desktop uses a
controlled PATH. Do not add a Python or Node launcher; those commands can be
absent from the same controlled PATH.

On macOS and Linux:

```bash
"<skill-dir>/scripts/save_thread.sh" --json t save --from codex -p . -s "Brief summary of what was accomplished"
```

On Windows PowerShell:

```powershell
& "<skill-dir>\scripts\save_thread.ps1" --json t save --from codex -p . -s "Brief summary of what was accomplished"
```

## Workflow

1. Write a concise 1-2 sentence summary of what was accomplished.
2. Replace `<skill-dir>` with the absolute directory containing this `SKILL.md`,
   then run the platform-appropriate command above.
3. Report whether the thread was created or updated, how many messages were stored, and the thread ID.

## Save or move to a Space the user names

For requests such as "save this conversation to the Test Space". Act on this
conversation only. Never create a Space or change a folder's Space.

1. Read the current session ID: `$CODEX_THREAD_ID`. Run every `nmem` command below through the packaged runner. If it is empty, say the session could
   not be identified and stop. Do not pick the newest session instead.
2. Check for the Thread: `nmem --json t show codex-<session-id> -n 1`.
3. If it exists, preview with
   `nmem --json t move codex-<session-id> --to-space "<name>" --dry-run`. If the target is a
   shared Space or the preview shows people who cannot read the Thread today,
   name the Space and ask before continuing. Then move the same Thread:
   `nmem --json t move codex-<session-id> --to-space "<name>" --force`.
   If it is already in that Space, there is nothing to move.
4. If it does not exist, and the target is shared, ask first. Then run
   `nmem --json t save --from codex --session-id <session-id> --space "<name>"`.
5. Read it back: `nmem --json t show codex-<session-id> -n 1 --space "<name>"`. Report the
   Space and message count it returns. Say it was saved only if this succeeds.

To check names and sharing, use `nmem --json spaces list` and
`nmem --json spaces show "<name>"`.

If the name is ambiguous, unknown or not writable, report that cause, change
nothing and ask which Space to use. Do not fall back to Default. Later messages
continue in the chosen Space unless the host sets `NMEM_SPACE`, which still
selects that Space for automatic saves; tell the user when it is set.

## Options

- Specific session: `--session-id <id>`

## Important

This is a **real session import**. It captures the actual Codex transcript, not a summary. The `-s` flag adds searchable metadata; the full conversation is preserved.

Do not replace this with `nmem t create`. Do not fabricate a transcript.

## When to use

- User explicitly asks to save the session.
- Do NOT auto-save without the user's request.

## Links

- [Threads](https://mem.nowledge.co/docs/threads)
