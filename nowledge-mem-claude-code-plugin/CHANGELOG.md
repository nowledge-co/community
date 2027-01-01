# Changelog

## [0.7.69] - Unreleased

- Load startup identity and Rules when an AI Identity has no default Space. The Space now resolves as it does without an identity; previously the whole Context Bundle was dropped.

## [0.7.68] - Unreleased

- Retry pending session captures when a session starts or resumes. A detached `nmem t capture-retry --catch-up` resends captures an earlier session left queued and re-captures transcripts that grew after their last save, so a busy queue or a closed window no longer leaves the last turns unsaved. Needs an `nmem` CLI with `capture-retry`; older CLIs skip it and only note the error in the hook's temporary log.

## [0.7.67] - Unreleased

- Avoid queueing Stop and SessionEnd retries for missing Claude Code transcripts when the host explicitly disables session persistence. Ordinary delayed writes and previously queued captures still retry.

## [0.7.66] - Unreleased

- Keep UUID Skill references intact. Stop hooks now leave usage to saved invocation evidence and no longer mark every search match as completed. Explicit feedback remains available.

## [0.7.65] - Unreleased

- Remove the experimental Bridge launcher. Use the original host for notifications and session recovery.

## [0.7.64] - Unreleased

- Launch one Claude Code window with a temporary Bridge event server. Starting turns still requires host approval.
- Opt in to preparing a Vault session mailbox with a named Context at startup. The default remains Cloud-only.

## [0.7.63] - Unreleased

- Stay silent during zero-config automatic Cloud Bridge startup preparation when the connected Cloud account returns `feature_disabled` (preserving diagnostics when `NMEM_AGENT_CONTEXT` is explicitly configured).

## [0.7.62] - Unreleased

- Set `NMEM_NO_PROMPT_REMINDER=1` to stop the `UserPromptSubmit` hook from adding the retrieval reminder to every user message. The `SessionStart` briefing, which carries the same guidance, is unchanged.

## [0.7.61] - Unreleased

- Clarify Bridge push subscriptions, delivery evidence, bounded boundary checks and original-operation recovery. Require an approved communication Space for first native preparation and explain follow-up scope conflicts.

## [0.7.60] - Unreleased

- On Windows, Claude Code hooks prefer Python 3.9+ and retain 3.8 as a fallback for basic capture and context. They try `python`, `py -3` and `python3` in order and skip the WindowsApps `python3` Store stub, which made every hook fail with exit code 49 (#1235).
- When no working Python 3.8+ is found, the `Stop` save hook reports that the session was not saved instead of failing silently.

## [0.7.59] - Unreleased

- Claude Desktop Code now shows a MiniGraph after a Cloud CLI memory search finds results. The graph shows the top hits, shared labels and updates between hits in the same Space.

## [0.7.58] - Unreleased

- On Windows, a compatible Nowledge Mem desktop app can finish saving a Grok Build conversation after Grok closes.

## [0.7.57] - Unreleased

- Emit concise guidance only for fresh Bridge arrival and reply notices. Ask for one inspection at the next safe boundary in the current turn, preserving mailbox scope, untrusted-content checks and no-polling behavior.

## [0.7.56] - Unreleased

- Update the shared graph helper for Codex. Claude and Grok still use the same output as before.

## [0.7.55] - Unreleased

- Create the output folder for a memory graph file when it does not exist yet.

## [0.7.54] - Unreleased

- Tell Mem when a conversation reaches a boundary: `PreCompact` and `SessionEnd` captures report `pre_compact` or `session_end`, and the `save-thread` skill and `/save` command report `explicit_save`, so a pending automatic Thread review can run soon instead of after the quiet window. `Stop` runs after every turn and never reports one.
- Stop registering `SubagentStop` for Claude Code. It only re-captured the parent session; side chats are captured by their own session hooks. Grok Build keeps its own `SubagentStop` capture.

## [0.7.53] - Unreleased

- Use single-shot `bridge session prepare --cloud-only` at startup, report exact timeout phases with `prepare_args`, and surface verified session contacts.

## [0.7.52] - Unreleased

- Route direct graph skill calls through the Claude host and connector checks, including skill-only installs without hooks.

- Show the memory graph automatically only in Claude Desktop Code. Terminal sessions keep the text answer and call no graph tool unless you ask to see the graph.
- Move the graph steps into the Claude-only `claude-memory-graph` skill, so Grok Build and the shared `search-memory` skill no longer read them.
- Send Memory IDs only to a Mem connector configured in Claude Code and paired with the CLI, also when you ask for the graph directly. Account-level claude.ai connectors cannot be paired, so the answer stays in text.
- Offer a standalone graph page or link at most once per session unless you ask again.

## [0.7.51] - Unreleased

- Preserve safe Bridge startup failure reasons and distinguish unknown readiness from false.

## [0.7.50] - Unreleased

- Grok Build on Windows can now launch the conversation capture hooks through PowerShell.

## [0.7.49] - Unreleased

- Show the Nowledge Mem graph after a local desktop memory search when the host can display a widget.

## [0.7.48] - Unreleased

- New `identity-from-session` skill: when you ask, the agent writes this session's role as an AI Identity, shows it to you, and creates it on Nowledge Mem Cloud after you agree. With local Mem it gives you the text to paste under New AI Identity.

## [0.7.47] - Unreleased

- Claude Code shows a focused graph after a Memory search returns results. It uses your existing Mem connector for the inline card, or offers a standalone view when it can verify the browser's identity and Space.

## [0.7.46] - Unreleased

- Save or move the current conversation to a Space you name, then read it back. Ask before a move to a shared Space.
- Ask which Space you mean when a name does not match exactly, and say when a requested save did not happen.

## [0.7.45] - Unreleased

- When Bridge declines to register this window, the agent can check its original connection and provide a request ID for support.

## [0.7.44] - Unreleased

- Allow additional time for local Bridge arrival hooks to finish under host load.

## [0.7.43] - Unreleased

- Find Bridge contacts across accessible Spaces before asking for a Space, preserving the approved sender and communication scope.

## [0.7.42] - Unreleased

- Ask a running window to receive reviews under a name. On a connection that supports named sessions, another window can find it in the same Space and reply without exchanging addresses.

## [0.7.41] - Unreleased

- Guide bounded original-operation follow-up and local reply-route recovery when supported by the installed CLI. Preserve exact scope and distinguish replies from work acceptance.

## [0.7.39] - Unreleased

- With a compatible Bridge CLI, your session can open the reply to its own handoff on the next supported turn. Other sessions sharing the same role keep their own conversations.

## [0.7.38] - Unreleased

- Use the canonical `nowledge-co/community` marketplace shorthand for install
  commands and update an existing marketplace registration without adding it
  again. Exercise both commands with a provider-free CLI double.

## [0.7.37] - Unreleased

- Read Bridge arrival hints from protected local caches at UserPromptSubmit, PostToolUse and Stop; no mailbox network call runs inside these hooks.
- Skip the interpreter before launch when Bridge is unconfigured. Close local subscriptions at SessionEnd.
- Keep actual-session routing and independent per-token notification ledgers.

## [0.7.36] - Unreleased

- Pass the checked optional Space selector to automatic named-Context preparation without changing the host environment or the legacy exact Space ID. Preserve matching literal IDs and use the same named Agent/Space matching for independent Working Memory and session inspection.

## [0.7.35] - Unreleased

- Treat an empty or whitespace-only `NMEM_SPACE` as unset during automatic preparation, and trim non-empty selectors while preserving exact named-Context and legacy Space constraints.
- Confirm the actual Cloud backend before automatic native preparation; preserve existing Local mailbox observations and independent Working Memory without new user configuration.
- Prepare the actual native Bridge session automatically when the backend admits the existing connection; preserve explicit opt-out and independent Working Memory loading.
- Keep identity selection, private session proof and receiving readiness separate, and redact failed preparation output.

## [0.7.34] - Unreleased

- For ordinary portable IDs without explicit Space or mailbox selectors,
  validate startup Context Bundles against the stored profile and its pinned
  default Space. On unavailable or older CLIs, fall back only to that Space's
  Working Memory.
- Full bundles require a CLI build supporting `context --no-ensure`; published
  CLI 0.10.113 does not support this option. Explicit Space, host-alias, named
  context and mailbox paths retain their existing Working Memory behavior.
## [0.7.33] - Unreleased

- Continue bounded contact searches across contact pages and Space batches; report unfinished or unavailable coverage instead of a false no-match.
- Expose read-only host correlation on SessionStart independently of the optional mailbox flag; malformed or ambiguous session data grants no capability.
- Use native Bridge session commands with host-supplied argument data, public contacts and server-owned original recovery; failures require inspection before resume.
- Add the packaged Bridge skill for communication requests and exact-session handoffs.

## [0.7.32] - Unreleased

- Load read-only Working Memory independently of optional mailbox availability;
  an Agent Identity is not required for an unconfigured connection's memory read.
- Keep named-context Space selection separate from mailbox delivery admission.
  Startup does not edit identity profiles; refine them during ordinary work.
- Refuse legacy Default memory in raw shell and missing-script fallbacks when
  an explicit named context cannot be resolved.
- Share the exact native-session bootstrap validator across Codex and Claude Code.
  Claude Code can opt in with `NMEM_BRIDGE_SESSION_MAILBOX=1`; registration alone
  grants no receiving capability. Resume only probes the original native session
  without preparing credentials. First registration stays an explicit ordinary-turn action.
- `distill-memory` now says where a Team save lands: with no named Space it goes to
  your personal space ("Only me"), Mem reports the destination, and sharing means
  saving with `--space`. Guidance only; no runtime change.

All notable changes to the Nowledge Mem Claude Code plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.7.31] - Unreleased

- Stream optional skill-outcome scans with bounded record size, reference state and time instead of retaining the full transcript. Keep one active capture worker per session through OS-owned execution custody, including stale lease recovery, and bound aggregate reporting time.

## [0.7.30] - Unreleased

- Use one read-only CLI pending probe for compatibility and explicitly opted-in native Local/Cloud mailboxes. Keep exact host/session binding, bounded scan completeness, and fail open on unsupported versions without mailbox fallback.

## [0.7.29] - Unreleased

### Added

- In Claude Code, check an explicitly approved compatibility mailbox at normal Stop and remind
  the Agent once about a new pending state. The bounded check never consumes or
  acknowledges mail; recursive Stop, stale bindings and unavailable services
  end normally. Set `NMEM_NO_MAILBOX_NOTICE=1` to disable reminders.
- Coordinate duplicate reminders through a private bounded cache. Experimental
  session modes without a qualified read-only probe never fall back to an older
  identity inbox.
- In Claude Code on WSL, skip Windows CLI executables before probing; this Stop
  check requires a CLI native to the host OS.

## [Unreleased]

### Fixed

- Claude Desktop lists Nowledge Mem in the `nowledge-community` marketplace
  again. The marketplace entry pointed at its own repository through a
  `git-subdir` source, which Claude Desktop treats as an external plugin and
  hides, so the marketplace synced but showed no available plugins. The entry
  now uses the relative path `./nowledge-mem-claude-code-plugin`. Run
  `claude plugin marketplace update nowledge-community` to pick it up; there is
  no need to remove or re-add the marketplace.

## [0.7.28] - 2026-10-22

### Fixed

- Capture recovery commands keep the `nmem` the hook actually ran. The
  suggested `nmem --json t save ...` and `capture-status` commands began with a
  bare `nmem`, so a CLI configured through `NMEM_CLI_PATH` (or one with spaces
  in its path) was not runnable, and a different `nmem` earlier on `PATH` would
  have run instead. They now start with the configured executable, quoted for
  the host platform.
- A stalled or failed capture no longer says "no Thread was saved". The queue
  can stall after the Thread was saved and only its acknowledgement was lost,
  so the hook now reports the observed queue status, says it is not known
  whether a Thread was saved, and points at `nmem t list` and the queue status.

## [0.7.27] - 2026-10-21

### Fixed

- Grok Build sessions started in a subdirectory of a Git repository are
  captured again. Grok reports the repository root as the workspace but files
  the session under the directory it was started in; capture now looks there
  first.
- A capture is reported as saved only after `nmem` confirms the thread.
  Previously the hook treated "queued" as "saved", so a later failure left no
  trace. Failures now record the session, the queue status, and the exact
  `nmem --json t save ...` command that shows the error, and the latest result
  is kept in `last-capture.json` in the plugin data directory.
- Disabled automatic capture is reported as disabled instead of "no flushed
  transcript found".
- On native Windows, capture through an `nmem.cmd` shim now runs. The save
  hook passed the shim to `cmd.exe` as a quoted argument list, which `cmd.exe`
  could not parse; it now uses the same verbatim command as the context hook.

## [0.7.26] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## [0.7.25] - 2026-10-10

### Improved

- Keep the intentional CLI-first integration while requiring a targeted memory
  or thread search for continuation, review, regression, release, connector,
  prior-decision, cross-tool, and exact-history work.
- Show a startup loading message and a truthful user-visible read receipt;
  keep retrieval guidance available even when the CLI or server is unavailable.
- Keep the per-prompt reminder to the routing decision (about 350
  characters); the full retrieval guidance is injected at startup and after
  compaction rather than repeated on every turn.
- Align Search Memory with progressive thread retrieval, Deep Search,
  current-repository verification, and failure versus empty-result handling.

### Fixed

- Bound Context Bundle and Working Memory fallback by one 10-second deadline.
  Reject failed CLI commands even when they print JSON content, and report an
  oversized startup response as `response_too_large` rather than invalid.
- Preserve explicit Space and identity boundaries during fallback instead of
  silently reading the default Space or its legacy local file.
- Honor NMEM_CLI_PATH and retain Windows shim support and Grok's
  passive-hook no-op behavior.
- Escape Windows batch shim arguments through both parsing stages, use native
  test CLI fixtures and PATH separators, and explicitly encode raw context
  and registry reads as UTF-8 on Windows.
- Resolve the read loader beside both POSIX and native Windows script paths.
- Emit one structured hook response after compaction, keeping the checkpoint
  inside model context rather than appending plaintext to JSON.

## [0.7.24] - 2026-08-21

### Fixed

- Automatic Claude-compatible thread capture now durably enqueues the exact
  session and returns without waiting for a complete transcript import.
- Grok Build no longer performs Context Bundle reads from passive
  `SessionStart` or `SubagentStart` hooks whose stdout the host discards. The
  plugin now documents model-invoked `read-working-memory` as Grok's context
  path and adds trust and hook-registration verification for session capture.

## [0.7.23] - 2026-08-10

### Fixed

- Grok Build hook routing now also recognizes the Claude-compatible plugin
  environment when `CLAUDE_PLUGIN_ROOT` points inside `~/.grok/`. This prevents
  Context Bundle reads and automatic thread capture from falling back to
  `claude-code` on Grok installs that run shared hooks through the compatibility
  plugin layer.

## [0.7.22] - 2026-08-08

### Added

- Claude Code `SubagentStart` now selects full context, routing-only, or no-op
  behavior from `agent_type`. Full Context Bundle injection defaults to the
  exact `Plan,code-reviewer,architect,researcher` allowlist and can be replaced
  with `NMEM_SUBAGENT_CONTEXT_TYPES`.

### Improved

- Subagent bootstrap context is capped at 4 KiB, fails open when Mem is
  unavailable, preserves the configured Nowledge AI Identity, and explicitly
  avoids distilling speculative intermediate findings. `Explore` skips the Mem
  prompt by default; other unlisted types receive routing without a context
  read.

## [0.7.21] - 2026-08-06

### Fixed

- Grok Build capture now also runs on `SessionEnd` and `SubagentStop`, using the same detached, idempotent save worker as `Stop`. This gives remote Grok sessions a final sync opportunity on process exit and captures subagent sessions without blocking Grok's gate hooks.

## [0.7.20] - 2026-08-06

### Fixed

- Session capture now resolves the project root from `CLAUDE_PROJECT_DIR` (then `GROK_WORKSPACE_ROOT`) before falling back to the hook payload `cwd`. The payload `cwd` samples the directory at hook time, so a mid-session `cd` into a subdirectory made the save fail with "session directory not found" / "No valid conversation sessions found" while exiting 0 (686 silent failures observed on 0.7.18 and earlier, 162 more in the 0.7.19 background log).

## [0.7.19] - 2026-07-27

### Fixed

- Claude Code and Grok Build now save threads after each response in the background, so long sessions and temporary server failures no longer pause the conversation. Pre-compaction saves remain synchronous to protect context before it is discarded.

## [0.7.18] - 2026-07-09

### Fixed

- Space routing guidance now matches the hook behavior: Claude Code and Grok Build never infer a Mem space from the current folder or git repository. The plugin uses the default space unless the user explicitly sets `NMEM_SPACE` or names an existing space in a command.

## [0.7.17] - 2026-07-07

### Fixed

- Managed skill outcome extraction now handles `find_skills` matches that omit an explicit version by defaulting matching skill records to version `1`.
- Claude Code managed-skills guidance now explicitly prioritizes `find_skills` before filesystem or memory searches when looking for skills.

## [0.7.16] - 2026-07-06

### Added

- Stop and PreCompact hooks now scan successfully saved transcripts for structured Nowledge Mem `find_skills` results and best-effort report `completed` outcomes with `nmem skills outcome`. Reports are deduplicated per transcript/skill/version so repeated hooks do not over-count the same skill use.
- Claude Code and Grok Build prompt nudges now mention managed skills: for recurring procedural work, check `find_skills` / `nmem skills match`, follow the matching `SKILL.md`, and report the outcome afterward.

## [0.7.15] - 2026-07-02

### Fixed

- Windows lifecycle hooks now hide the child console window when running `nmem`, so Claude Code and Grok Build session capture no longer flashes a `cmd.exe` window during Stop or PreCompact.

## [0.7.14] - 2026-07-01

### Fixed

- **Session capture no longer times out on large conversations.** The Stop and PreCompact save hooks used to cap each capture attempt at 8 seconds. On the current native (Rust) `nmem` CLI, saving a long conversation is a fresh process that parses the full transcript and writes it to the backend, which regularly needs more than 8 seconds. Every attempt then hit the cap and the hook reported "no flushed transcript found" even though nothing was actually wrong, so repeated saves appeared to silently fail. Capture now gives each attempt real time to finish and bounds the whole retry loop under the hook's overall limit, so long sessions save on the first try. Retries still ride out a backend that is briefly not ready right after a session starts.

## [0.7.13] - 2026-07-01

### Fixed

- **Never derive a Nowledge Mem space from the project folder.** The SessionStart read hook and the Stop/PreCompact save hook used to infer a space name from the git repo basename (`cwd`) and pass `--space <repo>` automatically. Because Nowledge Mem surfaces any space id observed on a saved thread, this made captured threads spawn repo-named spaces the user never created (e.g. just reading an open-source project auto-created a "space"). Space is a user-owned concept: the hooks now select a lane **only** from an explicit `$NMEM_SPACE`. With no `$NMEM_SPACE` set, reads and thread saves target the default space, exactly as if spaces were never enabled. Set `NMEM_SPACE="<existing space>"` to opt a session into a lane.

## [0.7.12] - 2026-06-18

### Fixed

- Grok Build hook routing now also treats `GROK_PLUGIN_ROOT` as a Grok Build runtime signal. This keeps Context Bundle reads and automatic transcript capture labeled as Grok Build even on hook launches that only expose the plugin root.

## [0.7.11] - 2026-06-18

### Added

- Added Grok Build-aware hook routing. When Grok Build runs the plugin through its Claude-compatible plugin layer, Context Bundle reads now use `--source-app grok` and automatic capture uses `nmem t save --from grok`.

### Fixed

- Grok Build sessions no longer get mislabeled as Claude Code sessions when the shared hook package is loaded by Grok Build.

## [0.7.10] - 2026-05-20

### Changed

- Updated the Claude Code marketplace listing to use the repository subdirectory source, so marketplace installs fetch only the Claude Code plugin package instead of exposing sparse repository root files.

## [0.7.9] - 2026-05-12

### Changed

- SessionStart and compact Working Memory reload now share one hook script instead of duplicating the same shell pipeline in `hooks.json`. Behavior is unchanged: project-space Working Memory is tried first when a space resolves, then default-space `nmem wm read`, then `~/ai-now/memory.md`.
- Added regression coverage for the read hook's git-space resolution, `NMEM_SPACE` override, default-space fallback, and local file fallback.
- The `~/ai-now/memory.md` fallback remains available even if Claude Code launches a hook without `CLAUDE_PLUGIN_ROOT`.

## [0.7.8] - 2026-05-07

### Changed

- **`SessionStart` Working Memory now resolves a per-project `--space` from the session cwd.** Resolution order: `$NMEM_SPACE` env var → lowercased basename of the directory that holds the git common-dir (so worktrees share the main repo's space). When a `--space` resolves and the target space exists with non-empty Working Memory, that lane is injected; otherwise the hook falls back to the legacy default-space `nmem wm read`, then to `~/ai-now/memory.md`. Non-git directories do not pass `--space`, preserving the existing default-space behavior. Implements the "real ambient lane" pass-through described in `docs/PLUGIN_DEVELOPMENT_GUIDE.md` ("Space-aware execution") for Claude Code, where the session cwd + git context is the natural project lane.
- Same resolution applied to the `compact` matcher so post-compaction Working Memory reload uses the same project lane.
- **`Stop` and `PreCompact` thread capture now passes `--space` to `nmem t save`** using the same cwd-derived resolution. Without this, captured Claude Code threads land in the default space, so the desktop app's per-space daily distill (`~/ai-now/spaces/sp_<key>_<id>/memory.md`) cannot route them — every project's activity collapses back into the global daily Working Memory at `~/ai-now/memory.md`. Tagging threads at save time lets the existing per-space distill machinery actually fire on a per-project basis.

### Notes for users

- **Backward compatible.** If you have not enabled spaces (`nmem spaces enable`) or have not created a space whose name matches your repo basename, behavior is unchanged: the hook silently falls through to default-space `nmem wm read` and `nmem t save` runs without `--space` (no resolution, no tag).
- **To opt in:** `nmem spaces enable && nmem spaces create "<your-repo-basename>" --icon code`. From then on `nmem wm read --space "<repo>"`, the SessionStart hook, and the Stop/PreCompact thread save will all target that lane.
- **Override:** export `NMEM_SPACE=...` in your shell to force a specific space name regardless of cwd, for both Working Memory injection and thread save.

## [0.7.7] - 2026-05-02

### Fixed

- Stop capture now resolves macOS symlinked project paths before calling `nmem`, so Claude Code sessions launched from `/private/var/...` temp workspaces map back to the transcript directory Claude actually writes.
- Release E2E now covers Claude Code, Codex, OpenClaw, Hermes, and OpenCode live thread capture against an isolated Mem backend.

## [0.7.6] - 2026-05-02

### Fixed

- Stop capture now uses a bounded foreground hook instead of async fire-and-forget capture, so Claude Code has time to flush the transcript before `nmem t save` runs.
- Stop capture now treats an empty `nmem` result as retryable. The hook stays idempotent with the desktop watcher and PreCompact capture, but no longer reports success before a real thread was imported.
- Hook capture falls back to the legacy non-JSON `nmem t save` command when an older `nmem` build does not support the global `--json` flag.

## [0.7.5] - 2026-04-27

### Fixed

- Hooks now use `python3` or `python`, whichever is available, instead of assuming a `python3` binary exists.
- Stop and PreCompact capture now preserve WSL bridge installs where only Windows `nmem.cmd` is available, including WSL project paths passed to `nmem`.
- Stop and PreCompact capture now accept both `session_id` and `sessionId` hook payload keys, so current Claude Code payloads still avoid latest-session guessing.

## [0.7.4] - 2026-04-27

### Fixed

- Added a `PreCompact` hook that runs `nmem t save --from claude-code` before manual or automatic Claude Code compaction, so the full local transcript is captured before context is compressed.
- Stop and PreCompact capture now pass Claude's hook `session_id` and `cwd` into `nmem`, avoiding "latest session" guessing when multiple Claude Code sessions are active in the same project.

## [0.7.3] - 2026-04-08

### Changed

- Strengthened per-turn behavioral nudge from passive syntax hint to assertive guidance ("Search proactively when past knowledge would help", "Save decisions and learnings autonomously")

## [0.7.2] - 2026-03-18

### Fixed

- **Slash commands `/search-memory`, `/save-thread`, `/distill-memory` now work.** Skill names had spaces (e.g. `Search Memory`) which Claude Code parsed as command "Search" + args "Memory", causing "Unknown skill" errors. Names now use hyphens matching all other plugins.

## [0.7.1] - 2026-03-09

### Changed

- Clarified the plugin's remote-mode contract so the Stop hook is documented as local client-side transcript capture through `nmem t save --from claude-code`, not server-side filesystem access
- Tightened README wording to match the unified Nowledge memory lifecycle: Working Memory, routed recall, real thread save, distillation, and honest handoff semantics

## [0.7.0] - 2026-03-04

### Added

- **Stop hook** for automatic session capture — runs `nmem t save --from claude-code` asynchronously after every response. Essential for remote mode where the desktop app file watcher cannot reach session files. Idempotent for local mode.
- **UserPromptSubmit hook** — per-turn behavioral nudge that injects search/save syntax as context Claude can see. Lightweight (~35 tokens) but significantly improves memory adoption.
- **`/status` command** — check Nowledge Mem server connection, API URL, and database status

### Changed

- **Plugin structure fixed** — `plugin.json` moved to `.claude-plugin/plugin.json` per Claude Code plugin spec. Ensures correct namespacing (`/nowledge-mem:search`, not `/nowledge-mem-claude-code-plugin:search`).
- **SessionStart hooks now use `nmem wm read`** — fetches Working Memory via API (works for both local and remote), with fallback to `cat ~/ai-now/memory.md` for local-only setups
- **SessionStart matcher broadened** — now covers `startup|resume|clear` (was `startup` only). Users resuming sessions or clearing context now get fresh Working Memory.
- **Stop hook uses `async: true`** — proper Claude Code background execution instead of shell `&`
- **Remote mode simplified** — config file (`~/.nowledge-mem/config.json`) replaces environment variable export. Set once, works everywhere.
- **Trimmed skill token overhead** — replaced verbose troubleshooting sections with concise guidance and `/status` reference
- **README rewritten** — concise, accurate, reflects v0.7.0 capabilities
- **marketplace.json version synced** — was stuck at 0.5.0, now 0.7.0

### Fixed

- **Working Memory fallback on server error** — when `nmem wm read` returns error JSON (e.g. connection refused), the python pipe now correctly exits non-zero, allowing fallback to `cat ~/ai-now/memory.md`

## [0.6.1] - 2026-02-28

### Fixed

- Fixed hooks.json format to comply with Claude Code plugin specification
  - Added top-level "hooks" wrapper key as required by plugin system
  - Added description field for hook documentation
  - Resolves validation error: "expected record, received undefined"
  - Fixes compatibility with Claude Code 2.1.51+

## [0.6.0] - 2026-02-14

### Added

- **read-working-memory** skill — loads daily Working Memory briefing (`~/ai-now/memory.md`) at session start for cross-tool continuity
- **Lifecycle hooks** (`hooks/hooks.json`):
  - `SessionStart` (startup) — injects Working Memory context on new sessions
  - `SessionStart` (compact) — re-injects Working Memory after compaction and prompts agent to checkpoint progress via `nmem m add`
- Four skills total: search-memory, read-working-memory, distill-memory, save-thread

### Changed

- Version bump to 0.6.0 to align with Nowledge Mem v0.6 release

## [0.4.1] - 2025-10-23

### Added

- **Agent Skills**: Three autonomous skills for memory and thread management
  - `search-memory`: Autonomously search personal memories when context is needed
  - `distill-memory`: Recognize and capture valuable insights from conversations
  - `save-thread`: Save complete conversation threads on user request
- **MCP Server Integration**: Automatic configuration of Nowledge Mem MCP server
  - `memory_search`: Semantic + BM25 hybrid search with confidence scoring
  - `memory_add`: Create memories with labels and importance
  - `memory_update`: Update existing memories by ID
  - `list_memory_labels`: Browse available labels
  - `thread_persist`: Save Claude Code sessions (current or all)
- **Optimized Descriptions**: Reduced MCP overhead by ~40% while maintaining clarity
- **Comprehensive Documentation**: Installation, usage, troubleshooting, and best practices

### Changed

- MCP tool descriptions optimized for token efficiency
- Skills compressed to minimal token cost while preserving guidance quality

### Fixed

- N/A (initial release)
