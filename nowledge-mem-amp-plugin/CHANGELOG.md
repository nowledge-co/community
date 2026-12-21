# Changelog

## [0.1.13] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.1.12] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.11] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.1.10] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.1.9] - 2026-11-12

- Refuse HTTP redirects on transcript and Space-roster requests so neither
  credentials nor conversation bodies reach a redirected destination.

## [0.1.8] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.


## [0.1.7] - 2026-10-17

- Refresh the embedded core 0.2.0 content manifest for Alma adoption; runtime behavior is unchanged.

## [0.1.6] - 2026-10-16

- Embed shared TypeScript core 0.2.0, including the shared prefix-hashing API.
- Refresh the embedded content manifest for the expanded consumer set.

## [0.1.5] - 2026-10-11

### Changed

- Embed the shared TypeScript plugin core for snapshot deltas, persistence
  acknowledgements, and thread-sync timeouts. Published or copied plugins remain
  self-contained; destination keys, host lifecycle, and recovery stay host-owned.
- Record the embedded core version and content hashes in a generated manifest.

### Fixed

- Reject negative or unsafe persistence acknowledgement counts and invalid
  snapshot cursor counts before advancing capture state.

## [0.1.4] - 2026-08-19

### Fixed

- Automatic session capture now uploads acknowledged suffixes instead of
  resending the complete local snapshot after every turn.
- Suffix appends require the paired Mem checkpoint contract
  (`expected_message_count`, a content-bound idempotency key, and
  `append_mode: "checkpointed"`) before the local cursor advances.
- Same-length and earlier-prefix replacements reset to a full replay; HTTP 400
  `Thread not found` recreates the complete snapshot.
- Destination-lane cursor state is isolated by API URL, credentials, space, and
  identity so two spaces never share a checkpoint.
- Automatic capture honors `NMEM_SYNC_TIMEOUT_MS` with the same 1-second to
  30-minute bounds as the Pi and OpenCode connectors. Explicit manual saves keep
  their existing two-minute timeout.
- Graceful plugin shutdown now waits for active captures and flushes any
  completed turn still queued behind the debounce timer.

## [0.1.3] - 2026-08-19

### Fixed

- Stop writing `connector loaded`/`connector disposed` lifecycle messages to the
  plugin's stderr by default. Amp's host logs any plugin stderr output as WARN
  (`Plugin stderr`), which surfaced these routine messages as log noise. The
  lifecycle messages now require `NMEM_AMP_DEBUG` to be set to any recognized
  truthy value (`1`/`true`/`on`/`yes`).

## [0.1.2] - 2026-08-12

### Fixed

- Capture automatic `agent.end` turns from Amp's event payload instead of
  reading the full thread transcript on every turn.
- Preserve all pending incremental turn batches while debounce or another
  capture is in flight.
- Read Amp transcripts from the start in pages so captures include messages
  beyond the SDK's default trailing page during manual full-session saves.
- Append to canonical threads when the server reports an existing thread as
  either `409 Conflict` or an explicit `422` already-exists response.
- Allow up to two minutes for large thread uploads before timing out.

## [0.1.1] - 2026-08-10

### Fixed

- Restored the Amp-discoverable root plugin entry at `plugins/nowledge-mem.ts`
  during install and update. Existing `0.1.0` installs may have copied the
  bundle without the root entry, so Amp could miss the plugin.
- Hardened install rollback so failed updates preserve the previous entry,
  bundle, and skill, and failed first installs do not leave a partial Amp
  plugin behind.

## [0.1.0] - 2026-08-08

### Added

- Amp plugin connecting to the Nowledge Mem knowledge graph, loaded via Amp's `@ampcode/plugin` plugin system.
- Ten registered tools (`nowledge_mem_*`): Context Bundle, Working Memory, search, save, update, thread search, save thread, save handoff, graph expand, status.
- Automatic session capture on the Amp `agent.end` event: reads the full transcript through Amp's thread API and posts it to Nowledge Mem's thread API over HTTP, with debounce, in-flight coalescing, and signature-based deduplication.
- Context Bundle bootstrap on the Amp `agent.start` event: injects a compact startup context as a hidden message so the agent starts every turn aware of its identity, space, rules, and Working Memory. Fail-open; disable with `NMEM_AMP_BOOTSTRAP=0`.
- Knowledge graph expansion tool (`nowledge_mem_graph_expand`): returns the neighbourhood of a memory with directed, labelled edges, backed by `nmem graph expand`.
- Three command-palette entries: `nowledge-mem:status`, `nowledge-mem:save-thread`, `nowledge-mem:search`.
- Amp-native skill (`nowledge-mem`) carrying behavioral guidance.
- `scripts/install.sh` for one-step install and update into `~/.config/amp/plugins/` and `~/.config/amp/skills/`.
- Local and remote Nowledge Mem support via shared `~/.nowledge-mem/config.json` and `NMEM_*` environment variables.
- Ambient space and AI Identity support through `NMEM_SPACE`, `NMEM_AGENT_ID`, and `NMEM_HOST_AGENT_ID`.
- Full TypeScript type annotations, docstrings on public members, and a Vitest unit-test suite with 100% line and branch coverage.

### Changed

- Message converter tightened to Amp's documented `Thread*Block` union (`text`, `thinking`, `tool_use`, `tool_result`); removed speculative part types (`file`, `patch`, structural markers) that the Amp SDK does not define.
