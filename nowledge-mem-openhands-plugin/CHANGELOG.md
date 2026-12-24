# Changelog

## [0.1.11] - Unreleased

- Check a Windows queue lock without sending Ctrl+C to a running process.
- Run all three hooks under Windows cmd without requiring a Unix null device.

## [0.1.10] - Unreleased

- Added a credential-free stdio setup for nmem 0.10.126+ without changing existing HTTP installations.

## [0.1.9] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.1.8] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.7] - Unreleased

- Run hook Python in isolated mode so a project file named like a standard-library module (`re.py`, `json.py`) is never executed by hooks, and no `__pycache__/` is written into the project.

## [0.1.6] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.1.5] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.1.4] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.1.3] - 2026-11-12

- Refuse HTTP redirects on authenticated API and Space-roster requests.

## [0.1.2] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

All notable changes to the `nowledge-mem-openhands-plugin` are documented in this file.

## Unreleased

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.1] - 2026-10-23

### Fixed
- Robust session-first prompt context injection in `hooks/nmem-context.py` resolving session identifiers across `session_id`, `sessionId`, `conversation_id`, and `conversationId`, preventing repeated context bundle injection across conversational turns.
- Deterministic workspace directory fallback with a short (30 minute) window when no conversation ID is available; documented as a best-effort limitation in the README.
- Injection markers are stored only under the Nowledge Mem config directory (`NMEM_CLI_CONFIG_DIR/plugins/openhands/sessions`, else `~/.nowledge-mem/plugins/openhands/sessions`, else a per-user temp directory). Nothing is written to `NMEM_APP_DATA`, the workspace, or the OpenHands conversation folder.
- An ordinary `Stop` (`reason="agent_finished"`, fired after every agent turn) no longer clears the injection marker, so later turns of the same conversation get guidance only. Markers expire by TTL (24 hours for explicit conversation IDs) and markers older than 7 days are pruned opportunistically.
- Added `NMEM_PROMPT_GUIDANCE_ONLY` override allowing environments to bypass full context bundle injection in favor of lightweight routing reminders.
- Context injection marking deferred until successful context retrieval to avoid starving sessions during transient backend daemon startup.

## [0.1.0] - 2026-09-28

### Added
- Initial release of the OpenHands plugin for Nowledge Mem.
- OpenHands plugin manifest (`.plugin/plugin.json`).
- OpenHands lifecycle hooks configuration (`hooks/hooks.json`):
  - `UserPromptSubmit`: Dynamic Context Bundle and Working Memory startup context injection.
  - `PostToolUse`: File tracking and artifact monitoring.
  - `Stop`: Conversation session synchronization and graceful completion capture.
- Bundled Python hook runtime (`hooks/nmem_shared.py`, `hooks/nmem-context.py`, `hooks/nmem-post-tool.py`, `hooks/nmem-stop.py`).
- Bounded native HTTP REST transport with fallback to `nmem` CLI.
- Standard OpenHands MCP configuration (`.mcp.json` and `mcp.json`).
- Seven canonical Nowledge Mem agent skills:
  - `read-working-memory`
  - `search-memory`
  - `distill-memory`
  - `save-handoff`
  - `save-thread`
  - `status`
  - `check-integration`
- Multi-agent orchestration support aligning with OpenHands, Raft, Multica, and Paseo workflows (`NMEM_AGENT_ID`, `NMEM_SPACE`).
- Rules and documentation in `README.md`, `AGENTS.md`, and `rules/nowledge-mem.md`.

### Fixed
- Session-first prompt context injection in `hooks/nmem-context.py` to prevent redundant context bundle injection across conversational turns.
- Strict cross-layer credential pairing in `get_effective_config` preventing workspace endpoints from borrowing plugin-root API keys.
- Send `space_id` parameter to `/context/bundle` endpoint to ensure requested memory space is honored by the backend.
- Bind offline session replay to the exact target URL and credential identity, preventing cross-destination transcript replays without persisting API keys.
- Keep only native event paths and routing metadata in a private, atomic outbox; replay outside the queue writer lock and preserve newer observations.
- Declare `X-Nmem-Space-Protocol: exact-v1` in static and generated MCP configurations.
- Added `--json` flag and verified response success flags in CLI thread import fallback.
- Enhanced OpenHands conversation event discovery across custom persistence directories and non-dashed UUIDs.
- Updated SDK setup guide with remote MCP auth headers, explicit persistence directory configuration, and `OPENHANDS_PLUGIN_ROOT` path binding.
- Enforce cross-host credential isolation in `get_effective_config` so global API keys are never paired with mismatched workspace URLs.
- Robust candidate path resolution in `hooks/hooks.json` across `OPENHANDS_PLUGIN_ROOT`, project plugin directories (`.openhands/plugins`, `.agents/plugins`, `.plugins`), user installed directories, and local execution paths.
- Thread import payload metadata routing (`space_id` and `agent_id`) to ensure correct space assignment during HTTP imports.
- Added `cwd` parameter to `run_nmem_command` ensuring CLI fallbacks execute reliably without argument errors.
- Non-destructive `sync_mcp_config_file` merging that preserves pre-existing MCP servers in `.openhands/mcp.json`.
- Failure preservation in offline queue during import errors and fail-closed timeout handling in `FileLock`.
- Synchronous bounded queue draining in `nmem-stop.py` before hook exit.
- Variable expansion support (`${NMEM_API_URL:-...}`) in `.mcp.json` and `mcp.json`.
