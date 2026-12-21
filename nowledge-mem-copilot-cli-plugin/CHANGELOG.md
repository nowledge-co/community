# Changelog

## [0.1.12] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.1.11] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.10] - Unreleased

- Run hook Python in isolated mode so a project file named like a standard-library module (`re.py`, `json.py`) is never executed by hooks, and no `__pycache__/` is written into the project.

## [0.1.9] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.1.8] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

All notable changes to the Nowledge Mem Copilot CLI plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.7] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.1.6] - 2026-10-17

### Fixed

- Keep capture hooks compatible with Python 3.9 by deferring type annotations during startup.
- Use the active `COPILOT_HOME` for capture state, diagnostics, and compatibility hook lookup. Relative paths stay literal; an explicitly empty override is rejected.
- Install all three compatibility runtime files together, retain capture state, and recover an interrupted replacement before another installation.
- Refresh the existing marketplace and update the source-qualified plugin without adding the marketplace again.

## [0.1.5] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## [0.1.4] - 2026-07-02

### Fixed

- Windows capture hooks now hide the child console window when running `nmem`, so Copilot CLI session saves do not flash `cmd.exe` windows.

## [0.1.3] - 2026-06-06

### Improved

- Session-start and post-compaction hooks now load Context Bundle when available, then fall back to Working Memory and the legacy local file. Copilot receives identity, active scope, active rules, and current priorities on newer Nowledge Mem installs without breaking older `nmem` clients.

## [0.1.2] - 2026-05-20

### Fixed

- Fixed Windows `nmem.cmd` hook invocation by passing the command and arguments to `cmd.exe` as argv entries, avoiding double command-line quoting.

## [0.1.1] - 2026-04-27

### Added

- **PreCompact capture** — captures the current Copilot transcript before context compaction, not only after model turns
- **SessionEnd capture backstop** — runs the same idempotent capture path when Copilot exits or clears a session

### Fixed

- **Marketplace install compatibility** — session capture now runs from packaged files in `hooks/`, so Copilot marketplace installs no longer depend on a missing `scripts/` directory
- **Stop hook fallback chain** — capture prefers the packaged runtime under `COPILOT_PLUGIN_ROOT/hooks/`, then falls back to `~/.copilot/nowledge-mem-hooks/` for older installs
- **Hook payload compatibility** — capture now accepts both camelCase and snake_case Copilot hook payloads, so newer Copilot CLI builds continue passing session and transcript identifiers correctly
- **Boundary capture reliability** — PreCompact and SessionEnd captures now run even when the latest turn paused on `ask_user`
- **Docs and release guidance** — no longer tell users to run a marketplace path that Copilot does not install
- **Capture runtime maintenance** — `scripts/` launchers now delegate to the packaged `hooks/` runtime instead of carrying a second copy that can drift

## [0.1.0] - 2026-04-21

### Added

- **Initial release** of the Nowledge Mem plugin for GitHub Copilot CLI
- **SessionStart hook** — loads Working Memory via `nmem --json wm read` on startup, resume, and clear; re-loads with checkpoint prompt on compaction
- **UserPromptSubmit hook** — per-turn behavioral nudge with search/save syntax (~35 tokens)
- **Stop hook** — Python-based session capture script reads transcript events, filters secrets, creates threads via `nmem t import`, auto-distills valuable sessions
- **4 skills**: read-working-memory, search-memory, distill-memory, save-thread
- **Skill-only surface** — no separate command docs are shipped for Copilot CLI, which avoids duplicated command/skill entries
- **Session capture script** (`copilot-stop-save.py`):
  - Stable per-session thread ID: `copilot-{session_id}`
  - Secret filtering (6 redaction patterns + 10 skip patterns)
  - Incomplete turn detection (questions, background tasks, ask_user)
  - File locking for concurrent session safety
  - Auto-distill with guardrails (cooldown, content hash dedup, minimum thresholds)
- **Idempotent installer** (`install-hooks.sh`) — compatibility fallback that copies capture scripts to `~/.copilot/nowledge-mem-hooks/`
- **Cross-platform support** — Windows `nmem.cmd` fallback in hooks, Python runtime as primary
- **Space support** via `NMEM_SPACE` environment variable
- Registered in `integrations.json` as `copilot-cli` with `plugin-capture` thread save method
