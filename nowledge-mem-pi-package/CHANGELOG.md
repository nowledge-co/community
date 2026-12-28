# Changelog

## [0.8.30] - Unreleased

- Wake once for Bridge mail when manual Pi compaction finishes or is cancelled.

## [0.8.29] - Unreleased

- Coalesce busy Bridge mail until Pi settles. Drop the pending wake on abort, disconnect, session switch or stop.

## [0.8.28] - Unreleased

- Add optional /bridge-wake for the current Pi window using a prepared mailbox and approved sender.

## [0.8.27] - Unreleased

- Use only the native session ID for Bridge operations. Transcript filenames remain available for capture only.

## [0.8.26] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).
- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.8.25] - Unreleased

- Tell Mem when a conversation reaches a boundary (compaction, shutdown, or leaving the session), so a pending automatic Thread review can run soon instead of after the quiet window. The per-turn capture never reports one. Threads continued through a selected-Thread binding keep the quiet window.

## [0.8.24] - Unreleased

- Find Bridge contacts across accessible Spaces before asking for a Space, preserving the approved sender and communication scope.

## [0.8.23] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.8.22] - Unreleased

- Guide bounded original-operation follow-up and local reply-route recovery when supported by the installed CLI. Preserve exact scope and distinguish replies from work acceptance.

## [0.8.20] - 2026-11-25

- Ask Pi to find an agent, send a handoff, or reply to the original message through Nowledge Bridge. The startup inbox reminder remains optional.

## [0.8.19] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.8.18] - 2026-11-12

- Refuse HTTP redirects in live and historical sync, including Space-roster
  reads, so credentials and transcripts stay at the configured backend.

## [0.8.17] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

All notable changes to the Nowledge Mem Pi package will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.16] - 2026-10-30

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.
- Defer automatic Thread sync for a Cindy branch containing a complete
  ambiguous scheduled-run or partner-handoff shape. The native session is
  retained intact; the whole branch, including subsequent messages, remains
  deferred because its mixed text cannot safely be attributed. Literal user
  input matching the same shape also defers. Other unknown or incomplete text
  remains subject to the existing projection; markers do not verify identity.

### Fixed

- Reject selected-Thread continuation after native image-only or other non-text
  turns, independently of text export. Preserve the fresh-session exception for
  recognized text-only Cindy notes and keep attachment bytes out of capture.

- Align Pi automatic capture with the human-text policy in OMP PR #782:
  preserve user/assistant text, commentary, attachment captions and complete long
  messages; exclude tool calls/results, thinking, shell output, custom context
  and internal summaries. Keep native IDs, routing and acknowledged deltas.
- Other hosts and the separate CLI history importer retain their existing
  behavior. Existing saved Threads are not rewritten or cleaned.
- Remove complete recognized Cindy wire notes from user text only when Cindy's
  Pi launcher markers are present: WeChat transport headers, directory grants,
  language/client notes and delimited handoff/rebuild/fork context. Preserve
  display-name speaker attribution in text and metadata, real text, quoted examples,
  unknown/incomplete notes and native message identity across restarts.
- Capture only new dialogue in verified Cindy side chats: use the native fork
  boundary and complete side-chat note to omit inherited main/ancestor messages,
  strip subsequent known notes, and retain native parent lineage in metadata.
  Do not upload inherited-only forks before their first own user turn. Ordinary
  fork capture and existing saved Threads keep their current behavior.
- Do not inherit a selected Mem Thread binding from copied Cindy fork metadata,
  including before the first own user turn. Retain the child's own saved
  continuation markers and the existing fresh-session verification.

## [0.8.15] - 2026-10-29

### Fixed

- Project OMP automatic capture to human dialogue: omit agent-attributed user
  injections, tool calls/results, reasoning, expanded skill bodies, and internal
  summaries. Match the default Codex import: preserve complete human text,
  commentary/final replies, user-invoked skill drafts and attachment captions;
  omit image/file payloads and synthetic placeholders.
- Keep native message identities and acknowledged suffix capture. Previously
  stored threads and the separate CLI history importer are not rewritten.
- Pi and Step Code retain their existing capture policies.

## [0.8.14] - 2026-10-17

- Refresh the embedded core 0.2.0 content manifest for Alma adoption; runtime behavior is unchanged.

## [0.8.13] - 2026-10-16

- Embed shared TypeScript core 0.2.0, including the shared prefix-hashing API.
- Refresh the embedded content manifest for the expanded consumer set.


## [0.8.12] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## [0.8.11] - 2026-10-11

### Changed

- Embed the shared TypeScript plugin core for snapshot deltas, persistence
  acknowledgements, and thread-sync timeouts. Published or copied plugins remain
  self-contained; destination keys, host lifecycle, and recovery stay host-owned.
- Record the embedded core version and content hashes in a generated manifest.

### Fixed

- Reject negative or unsafe persistence acknowledgement counts and invalid
  snapshot cursor counts before advancing capture state.

## [0.8.10] - 2026-10-08

- Publish through GitHub OIDC trusted publishing with npm provenance and a verified artifact receipt; align runtime version diagnostics. Capture behavior is unchanged.

## [0.8.9] - 2026-09-22

### Added

- Allow compatible hosts to select `agent_settled` as the automatic capture
  boundary while Pi and OMP keep their existing `agent_end` behavior.

## [0.8.8] - 2026-09-15

### Added

- Continue an explicitly selected Mem Thread in a fresh Pi session with verified context before the first agent turn.
- Persist the exact native-session binding across restarts and append new occurrences to the same Thread with replay-safe capture and source attribution.

### Fixed

- Automatic Pi and OMP sync now uploads only the suffix after a verified
  acknowledged message anchor. Failed writes retry the same suffix and branch
  compaction resets to a safe deduplicating replay.

## [0.8.7] - 2026-08-18

### Fixed

- Allow slow thread writes to finish with a 120-second default timeout instead of aborting them after 30 seconds.
- Support `NMEM_SYNC_TIMEOUT_MS` for slower remote or busy servers, with safe timer bounds and later-lifecycle reconciliation instead of ambiguous immediate retries.
- Restrict the legacy `/remote-api` path fallback to explicit route-mismatch responses so timeouts and transport failures cannot replay an ambiguous write immediately.

## [0.8.6] - 2026-08-13

### Fixed

- Respect explicit `--space-id` arguments on `nmem` calls instead of adding the ambient `--space` on top of them.

## [0.8.5] - 2026-07-23

### Fixed

- Restore startup Context and Working Memory reads on native Windows by preserving the fully quoted `nmem.cmd` command line across Node and `cmd.exe`.

## [0.8.4] - 2026-07-22

### Fixed

- Give background thread writes enough time to finish when Mem is busy, without delaying startup context reads.
- Append only after the server confirms that a thread already exists. A timed-out create is now left for the next lifecycle sync instead of being amplified into a second ambiguous write.
- Preserve the newest conversation payload when another completed turn arrives during an in-flight sync.
- Keep automatic diagnostics out of Pi's interactive editor by default. Set `NMEM_PLUGIN_DEBUG=1` when raw extension diagnostics are needed.

## [0.8.3] - 2026-07-08

### Changed

- Keep Pi behavior unchanged while allowing the shared extension runtime to be reused by the dedicated OMP package with `source_app=omp`.

## [0.8.2] - 2026-06-30

### Added

- Inject Context Bundle at Pi session startup through the native `before_agent_start` hook, with Working Memory fallback for older or unavailable clients.
- Refresh startup context after Pi compaction so long sessions keep the latest AI Context without re-reading on every turn.

### Changed

- Keep the startup guidance compact and aligned with the shared Nowledge Mem guidance instead of duplicating full skill instructions inside the extension.
- Restrict the legacy `~/ai-now/memory.md` fallback to default local mode so explicit spaces, AI Identities, and remote servers do not receive stale Default-space context.

## [0.8.1] - 2026-06-10

### Fixed

- Exposed `nowledge-mem-pi-sync` as the package binary so older `nmem` installs can still backfill historical Pi sessions.

## [0.8.0] - 2026-06-10

### Added

- Added a native Pi extension that automatically syncs completed Pi sessions into Nowledge Mem threads.
- Session capture is idempotent: the plugin writes stable Pi entry IDs and appends only new transcript messages.
- Added final flushes for session switches, compaction, and shutdown so `/new`, resume, and exit keep thread history complete.
- Added `nowledge-mem-pi-sync`, a preview-first historical import command for older Pi session files.

## [0.7.1] - 2026-06-07

### Changed

- Behavioral guidance now starts with Context Bundle and falls back to Working Memory for older clients.
- Added explicit multi-agent AI Identity and space rules for `NMEM_AGENT_ID`, `NMEM_HOST_AGENT_ID`, and `NMEM_SPACE`.

## [0.1.0] - 2026-03-31

### Added

- Initial release with five skills:
  - `read-working-memory`: Daily briefing with focus areas, priorities, and recent changes
  - `search-memory`: Semantic search across memories and past conversations
  - `distill-memory`: Save decisions, procedures, and insights as durable memories
  - `save-thread`: Structured handoff summaries for session continuity
  - `status`: Server connectivity check
- Behavioral guidance companion (`AGENTS.md`)
- Pi package manifest for `pi install npm:nowledge-mem-pi`
