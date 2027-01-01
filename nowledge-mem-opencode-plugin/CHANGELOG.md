# Changelog

## [0.4.14] - 2027-01-01

- With tool details enabled, code-mode `execute` calls that run Mem tools now keep only their name and status, like direct Mem tool calls. Already-saved messages are not rewritten.

## [0.4.13] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).
- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.4.12] - Unreleased

- Keep restored OpenCode messages from being appended twice after compaction, history replacement, or manual capture. Existing saved copies are left untouched. Incomplete SDK snapshots missing message IDs are rejected without advancing the cursor.

## [0.4.11] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.4.10] - 2026-11-20

- Add an opt-in startup hint for checking the approved Nowledge Bridge Agent mailbox.

## [0.4.9] - 2026-11-12

- Refuse HTTP redirects on transcript and Space-roster requests, preserving
  the configured credential and conversation destination.

## [0.4.8] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

## [0.4.7] - 2026-11-01

- Add the project/server `sessionContext: "off"` option to omit automatic context guidance without disabling explicit tools or capture. The default remains `automatic`.
- Document that this is a guidance preference, not a permission or personal-data isolation boundary, and how OpenCode v2 can disable the whole plugin.


## [0.4.6] - 2026-10-17

- Refresh the embedded core 0.2.0 content manifest for Alma adoption; runtime behavior is unchanged.

## [0.4.5] - 2026-10-16

- Embed shared TypeScript core 0.2.0, including the shared prefix-hashing API.
- Refresh the embedded content manifest for the expanded consumer set.

## [0.4.4] - 2026-10-13

- Return one structured schema-v1 Context Bundle representation to the model,
  formatted as compact single-line JSON. Remove only the duplicate Markdown
  field while preserving configured instructions, rules, exact Space and
  semantic hash. Existing CLI hooks and
  unknown, partial, or Markdown-only responses stay compatible.
- Preserve the original Context Bundle response when any nested field contains
  unsafe integers, numeric overflow, underflow or finite decimal precision loss.
  Compare raw numeric tokens with their serialized decimal values so parsing
  cannot silently round values, turn them into zero or replace them with null.

## [0.4.3] - 2026-10-11

### Changed

- Embed the shared TypeScript plugin core for snapshot deltas, persistence
  acknowledgements, and thread-sync timeouts. Published or copied plugins remain
  self-contained; destination keys, host lifecycle, and recovery stay host-owned.
- Record the embedded core version and content hashes in a generated manifest.

### Fixed

- Reject negative or unsafe persistence acknowledgement counts and invalid
  snapshot cursor counts before advancing capture state.

## [0.4.2] - 2026-10-08

- Publish through GitHub OIDC trusted publishing with npm provenance and a verified tarball receipt. Runtime behavior and the OpenCode 1.x compatibility line are unchanged.

## [0.4.1] - 2026-10-08

### Fixed

- Automatic Thread capture now handles OpenCode 2.x's
  `session.execution.succeeded` event. Legacy idle events remain supported,
  and repeated completion events do not resend acknowledged messages.
- Tool calls in captured Threads now carry structured `tool_activities`
  metadata. By default this retains only tool name and status. Explicitly set
  `NMEM_OPENCODE_CAPTURE_TOOL_DETAILS=true` before first capture to include
  up to 500 characters each of input, output, and error, without redaction;
  `nowledge_mem_*` payloads remain excluded. Already-captured messages are not
  rewritten, including calls that were still running when captured.
- `NMEM_OPENCODE_AUTO_SYNC=false` now disables completion, idle, and
  pre-compaction capture; manual `nowledge_mem_save_thread` remains available.

## [0.4.0] - 2026-09-20

### Changed

- **BREAKING:** Ported the plugin to the OpenCode v2 plugin API. The
  entrypoint is now `Plugin.define({ id, setup(ctx) })`; tools register through
  `ctx.tool.transform`, the system-prompt guidance and pre-compaction flush
  register on `ctx.session.hook`, and idle capture subscribes to
  `ctx.event.subscribe`. Session messages are read from `ctx.session.context`.
  This release requires OpenCode 2.x and `@opencode/plugin` 2.x; OpenCode 1.x
  users should pin `opencode-nowledge-mem@0.3.10`, the last v1-compatible
  release.

### Fixed

- Live capture now preserves OpenCode's mixed-case provider session ID, so it
  converges with `nmem t sync --from opencode` instead of creating a second,
  lowercased Thread.

## [0.3.10] - 2026-08-26

### Fixed

- CLI-backed tools now work in OpenCode Desktop's Node sidecar, where Bun's
  shell helper is unavailable. The fallback launches `nmem` with an exact argv
  array, preserving spaces and special characters without shell parsing. On
  Windows it resolves the Rust executable behind the installed `nmem.cmd`
  wrapper before launching it.

## [0.3.9] - 2026-08-19

### Fixed

- Automatic session checkpoints now isolate cursor state by destination
  lane (API URL, API key, space, and AI Identity), not just the ambient
  space id. Switching server, key, or identity no longer reuses another
  lane's acknowledged suffix.

## [0.3.8] - 2026-08-19

### Fixed

- Idle capture now uploads only the suffix after the last acknowledged
  OpenCode message ID. Exact snapshots are no-ops and compacted sessions reset
  to a deduplicating replay.
- Automatic idle and pre-compaction thread sync now allow 120 seconds by default
  and honor bounded `NMEM_SYNC_TIMEOUT_MS` overrides for slow remote servers.

## [0.3.7] - 2026-08-13

### Fixed

- Added per-call `space` and `space_id` arguments to the OpenCode tools that read, search, save, update, or capture scoped knowledge. When a user asks for a named Space, OpenCode can now route that single tool call there instead of falling back to the ambient default.
- Treat explicit `--space-id` the same as explicit `--space` when deciding whether to apply the ambient Space.

## [0.3.6] - 2026-08-10

### Fixed

- The compaction hook now injects the post-compaction Nowledge Mem reminder through OpenCode's required `output.context` array, preserving the host's default compaction prompt.
- Published the OpenCode plugin with a precompiled JavaScript entry point while keeping the TypeScript source in the package. This avoids a Windows Desktop loading gap where the package can be present in OpenCode's cache but the plugin never registers tools or idle-capture hooks.

## [0.3.5] - 2026-07-08

### Added

- OpenCode sessions now auto-sync after the host reports `session.status=idle`, with compatibility for the older `session.idle` event. The plugin reads the current session through OpenCode's SDK and creates or appends the Mem thread with stable `opencode-<sessionID>` IDs, per-message `external_id`s, dedupe, ambient space, and source metadata.
- The compaction hook now flushes the live OpenCode thread before adding the post-compaction Mem reminder, so long sessions preserve the pre-compaction transcript.

### Changed

- `nowledge_mem_save_thread` now shares the same capture path as automatic sync instead of maintaining a separate upload implementation.
- `nowledge_mem_save` now stamps memories with `--source opencode`, aligning manual memory saves with OpenCode thread provenance.

## [0.3.4] - 2026-06-06

### Fixed

- Context Bundle, Working Memory, memory, and thread CLI calls now honor the same ambient space as HTTP-backed session saves. If OpenCode is launched with `NMEM_SPACE` / `NMEM_SPACE_ID`, or the shared Mem client config has `space`, the plugin keeps startup context, recall, saves, and thread capture in one lane.

## [0.3.3] - 2026-05-02

### Fixed

- `nowledge_mem_save_thread` now supports the current OpenCode SDK response shape for `session.messages`, so full-session capture works again instead of falling back to handoff summaries.

## [0.3.2] - 2026-04-27

### Fixed

- **Remote session save now uses shared client config**: `nowledge_mem_save_thread` reads `~/.nowledge-mem/config.json` for `apiUrl`, `apiKey`, and optional `space`, matching the `nmem` CLI paths used by memory search and handoff commands. Environment variables still take priority for temporary overrides.
- **Remote auth is proxy-safe**: HTTP thread save now sends both `Authorization: Bearer ...` and `X-NMEM-API-Key`.

## [0.3.1] - 2026-04-10

### Changed

- Clarified OpenCode's ambient space model. `NMEM_SPACE` chooses one human-facing lane for Working Memory, search, save, and session-save flows, while shared spaces, default retrieval, and agent guidance remain in Mem's shared `/spaces` profile.

## [0.3.0] - 2026-04-02

### Added

- `nowledge_mem_save_thread` tool: captures the full session via OpenCode's SDK client and posts to Nowledge Mem's thread API over HTTP. Idempotent (create-or-append with deduplication). Handles large sessions without shell argument limits.
- HTTP transport layer (`nmemApi`) for thread operations alongside existing CLI transport for memory operations.
- Message extraction from OpenCode's SDK format (TextPart, ToolPart, ReasoningPart) to Nowledge Mem's thread message format with external IDs for deduplication.

### Changed

- `save_handoff` source changed from `generic-agent` to `opencode`.
- Session capture documentation rewritten to describe three-layer capture: background auto-sync, plugin full capture, and plugin proactive save.
- Behavioral guidance updated with `save_thread` usage instructions.

## [0.2.0] - 2026-04-02

### Added

- Compaction resilience hook (`experimental.session.compacting`): injects Working Memory reminder after context compaction so the agent stays aware of Nowledge Mem tools across long sessions.
- "How session capture works" documentation explaining the difference between background auto-sync (Claude Code) and plugin-driven proactive capture (OpenCode).

## [0.1.0] - 2026-04-01

### Added

- OpenCode plugin connecting to the Nowledge Mem knowledge graph.
- Seven registered tools: Working Memory, search, save, update, thread search, save handoff, status.
- Behavioral guidance injected into system prompt via `experimental.chat.system.transform`.
- All tools backed by `nmem` CLI for consistent behavior across integrations.
