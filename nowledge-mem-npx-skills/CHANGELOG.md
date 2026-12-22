# Changelog

All notable changes to the Nowledge Mem npx Skills will be documented in this file.

## [0.6.7] - Unreleased

- MCP-only guidance names `read_context_bundle` instead of `read_working_memory` for startup context; the bounded Mem tool list offers only the bundle.

## [0.6.6] - Unreleased

- Use the canonical Claude Code marketplace shorthand in the alternative installation guide.

## [0.6.5] - Unreleased

- Add Dim to the `check-integration` host table with its product-home detection and local-directory install command.
- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.6.4] - 2026-10-13

- Route WorkBuddy diagnostics to desktop marketplace installation, enable/reload and explicit MCP Trust; keep ordinary updates non-destructive.

## [0.6.3] - 2026-10-11

- Detect iCode (Chrys) and route users to its dedicated MCP and startup-hook installer.

## [0.6.2] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

- Updated `check-integration` to route Agent Plugins-compatible clients to the
  Universal Agent Plugin fallback before dropping to direct MCP or generic
  `npx skills`.
- Documented the Antigravity 2.0 / Gemini-family global skills path change:
  global skills should now land in `~/.gemini/config/skills`, not the older
  `~/.gemini/skills` or `~/.gemini/antigravity/skills` locations. Thanks to
  [@abn](https://github.com/abn) for the report and reference setup.
- Clarified Hermes update verification so agents can detect stale local
  provider files and rerun setup against the correct `HERMES_HOME`.

## [0.6.1] - 2026-09-22

### Added

- `explore-graph` as a portable skill for automatic focused graphs after
  successful Memory retrieval, inline MCP Apps, standalone links, and bounded
  progressive expansion.

### Changed

- Search now routes Normal, Deep, and Progressive retrieval while preserving
  the configured identity and active space. Graph failures leave successful
  retrieval usable.
- The npx graph skill is the canonical source for the self-contained Codex and
  Agent Plugins package copies, with package tests checking for drift.

## [0.6.0] - 2026-03-23

### Added

- **status** skill — check connection, server version, CLI version, and mode (local/remote) with `nmem --json status`
- **Autonomous save guidance** in distill-memory — agents are now encouraged to save proactively ("do not wait to be asked") with structured save fields (unit-type, labels, importance)
- **Contextual search signals** in search-memory — implicit recall language, debugging context, and architecture discussion now trigger proactive search
- **check-integration** detection table now references `community/integrations.json` as canonical source, with corrected install commands for all 8 agents

### Changed

- All skills aligned with `community/shared/behavioral-guidance.md` — the single source of truth for behavioral heuristics across all Nowledge Mem integrations

## [0.5.0] - 2026-03-23

### Added

- **check-integration** skill — detects the current agent, verifies nmem setup, and guides native plugin installation for richer features (auto-recall, auto-capture, graph tools)
- All skills now include a "Native Plugin" footer pointing agents to the check-integration skill and the integrations docs page

### Changed

- Skills are now positioned as the universal foundation layer: work in any agent via CLI, complemented by native plugins for platform-specific features

## [0.4.1] - 2026-03-11

### Added

- Restored **save-thread** as a deprecated compatibility skill so previously indexed installs do not break or silently disappear

### Changed

- **save-thread** now clearly redirects generic agent environments to honest handoff semantics instead of pretending to provide real transcript-backed thread import
- README now explains why shared skills cannot guarantee real thread save and when users should prefer native integrations like Gemini CLI or Claude Code

## [0.4.0] - 2026-03-09

### Changed

- **save-handoff** replaces the previous generic `save-thread` skill so the reusable package stays honest across agent runtimes that do not have a real transcript importer
- **read-working-memory** now prefers `nmem --json wm read` and keeps `~/ai-now/memory.md` only as a legacy fallback

## [0.3.0] - 2026-02-26

### Changed

- **search-memory**: add `--unit-type` filter, document `source_thread` field in results for thread provenance
- **distill-memory**: add `--unit-type` and `-l` (labels) flags to options and examples for structured saves

## [0.2.0] - 2026-02-14

### Added

- **read-working-memory** skill - Load daily Working Memory briefing at session start for cross-tool continuity

## [0.1.0] - 2026-01-24

### Added

- Initial release of npx skills format for Vercel `add-skill` CLI
- **search-memory** skill - Semantic search across personal knowledge base
- **save-handoff** skill - Leave resumable handoff summaries in generic agent environments
- **distill-memory** skill - Capture breakthrough moments as memories
- Support for Claude Code, Cursor, OpenCode, Codex, and 20+ agents
- Comprehensive README with installation and usage instructions
