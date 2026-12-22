# Changelog

## [0.2.12] - Unreleased

- MCP follows the current Nowledge Mem connection when a new host session starts. Requires nmem 0.10.126 or later with the `mcp` command.

## [0.2.11] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.2.10] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.2.9] - Unreleased

- Show the memory graph in the chat after a Memory search, when Cursor can render it and Mem offers the graph tool. Otherwise the answer stays text.

## [0.2.8] - Unreleased

- Allow extra time for local Bridge arrival hooks under host load.

## [0.2.7] - Unreleased

- Find Bridge contacts across accessible Spaces before asking for a Space, preserving the approved sender and communication scope.

## 0.2.6

- Consume local Bridge mailbox notices for actual host sessions and release subscriptions on session end.

## [0.2.5] - Unreleased

- Guide bounded original-operation follow-up and local reply-route recovery when supported by the installed CLI. Preserve exact scope and distinguish replies from work acceptance.

## Unreleased

## [0.2.3] - 2026-11-20

- Added Agent mailbox messaging and an opt-in startup inbox check through Nowledge Bridge.
- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.2.2] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## [0.2.1] - 2026-08-27

### Fixed

- Pointed all Cursor MCP guidance at `read_context_bundle`, the briefing tool
  served by the desktop MCP surface, instead of the Cloud-only legacy
  `read_working_memory` compatibility name.

- Fixed automatic session startup and stop capture when Cursor runs plugin
  hooks from a project directory instead of the installed plugin directory.

### Changed

- Stop capture now hands the exact conversation transcript to the shared
  durable queue instead of waiting for the full importer in the hook process.

## [0.2.0] - 2026-08-08

### Added

- Added a bounded `stop` hook that imports the exact current Cursor Agent transcript with `nmem t save --from cursor`.
- Added atomic duplicate suppression, delayed retries for transcript flush races, and fail-open hook output so capture never blocks Cursor.
- Added a real `save-thread` skill as an explicit/manual fallback to automatic capture.
- Added shared `nmem` discovery for restricted hook environments, including `NMEM_CLI_PATH` and common desktop CLI install locations.

### Changed

- Refactored `sessionStart` to share CLI resolution, enforce one total execution budget, and emit only Cursor's documented `additional_context` output.
- Reclassified the integration as `mcp+hook` with automatic local transcript capture while keeping `save-handoff` as a distinct summary-only operation.

## [0.1.6] - 2026-06-06

### Improved

- The `sessionStart` hook now loads Context Bundle when available, then falls back to Working Memory and the legacy local file. Cursor receives identity, active scope, active rules, and current priorities on newer Nowledge Mem installs without breaking older `nmem` clients.

## [0.1.5] - 2026-05-20

### Fixed

- Added the required top-level `version` field to `hooks/hooks.json` so current Cursor plugin loaders accept the hook configuration.

## [0.1.4] - 2026-04-08

### Fixed

- Changed the Cursor plugin package id from `nowledge-mem` to `nowledge-mem-cursor` so local installs do not collide with Cursor's imported Claude-oriented `nowledge-mem` package surface.
- Updated the local install path to `~/.cursor/plugins/local/nowledge-mem-cursor` and tightened the release validator so this collision cannot silently regress.

## [0.1.3] - 2026-04-08

### Added

- Added a Cursor `sessionStart` hook that injects Working Memory into new sessions when `nmem` is available, with a graceful no-op fallback when it is not.

### Changed

- Switched the package guidance from "optional CLI for handoffs" to "recommended CLI for Working Memory bootstrap and handoffs" so the docs match the real best path.
- Updated the rule and Working Memory skill so Cursor does not immediately duplicate a fresh session-start Working Memory injection with another `read_working_memory` call.
- Extended the validator to require the new hook files and keep the session-start contract present for marketplace review.
- Hardened the session-start hook so unreadable legacy files fail soft and Windows installs can bootstrap through `nmem.cmd` instead of silently skipping Working Memory.
- Documented Cursor's local plugin installation path so users can install the package directly from `~/.cursor/plugins/local/` before Marketplace acceptance.
- Added troubleshooting for stale imported `nowledge-mem` packages so local Cursor testing does not silently load the older Claude-oriented package surface.

## [0.1.2] - 2026-04-08

### Changed

- Strengthened proactive search guidance from conditional to assertive ("Search proactively... Do not wait for the user to ask")
- Renamed "Writing Rules" to "Autonomous Save" with explicit "Do not wait for the user to ask" directive

## [0.1.1] - 2026-03-09

### Added

- Repository-level `.cursor-plugin/marketplace.json` for official Cursor Marketplace submission from the multi-integration `community` repository
- Local validator for plugin structure, MCP config, rule semantics, and marketplace manifest wiring
- Release guide for Cursor Marketplace submission and manual IDE validation

### Changed

- Tightened marketplace-facing plugin metadata with a docs-specific homepage, package-specific repository URL, explicit keywords, a display name, and an in-package logo asset
- Clarified the rule contract so `save-handoff` is named explicitly and `save-thread` remains unavailable until Cursor has a real Nowledge live session importer
- Clarified the README around local validation and release workflow

## [0.1.0] - 2026-03-09

### Added

- Initial Cursor plugin package for Nowledge Mem
- Cursor plugin manifest with `.cursor-plugin/plugin.json`
- Bundled `.mcp.json` for local Nowledge Mem MCP connectivity
- Always-on Cursor rule for Working Memory, routed recall, distillation, and handoff semantics
- Four skills: `read-working-memory`, `search-memory`, `distill-memory`, and `save-handoff`
- Explicit design constraint that keeps `save-thread` unavailable until Cursor has a real Nowledge live session importer
