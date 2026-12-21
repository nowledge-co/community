# Changelog

## [0.5.34] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.5.33] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.5.32] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.5.31] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.5.30] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.5.29] - 2026-11-14

- Preserve UTC time, plugin identity, HTTP method, route template, status and validated Cloudflare Ray / Mem Request IDs in direct HTTP failure diagnostics. A missing ID remains absent, including refusals before the application runs.
- Exclude response bodies, raw transport exception text, query strings and dynamic thread IDs from HTTP failure summaries and HTTP-200 negative-acknowledgement warnings. Retain known application error codes and boolean retryability. Pending messages and legacy already-exists recovery are preserved; typed already-exists receipts can also recover by append.
- Redact request-configuration and encoding failures, including malformed URLs and credentials, without losing the pending transcript batch.

## [0.5.28] - 2026-11-14

- Identify roster, transcript import and append requests as NowledgeMem-Hermes instead of Python urllib. This avoids Cloudflare Browser Integrity Check 1010 on Cloud and Access Anywhere without impersonating a browser or changing server security rules.

## [0.5.27] - 2026-11-12

- Refuse HTTP redirects for transcript and Space-roster requests so credentials
  and conversation content stay at the configured backend.

## [0.5.26] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

## [0.5.25] - Unreleased

### Fixed

- Normalize recalled Memory whitespace before display truncation so duplicate filtering cannot suppress the only visible copy of a fact that fits in a matching passage.
- Recall deduplication now compares complete normalized text and evidence dates before display truncation, preserving distinct facts that share a prefix and repeated facts from different dates.

### Changed

- Make memory and conversation-excerpt budgets configurable, including zero to skip a read; startup health and fallback reads share one eight-second deadline.
- Distinguish save/activity dates from occurrence dates, tolerate count-only legacy thread matches, and refuse an unavailable explicitly selected CLI instead of falling back to another executable.
- Per-turn recall now injects whole memories up to a 6,000-character budget instead of five memories cut to 300 characters, so the concrete detail a question asks for (a domain, a path, a port, a count) reaches the model.
- Every recalled item is dated with when the event happened or when its source conversation took place, and the block states today's date, so "how long ago" questions can be answered.
- Recall also includes up to three matching conversation excerpts, quoted around the match from the original message, when a past conversation holds the answer that no memory captured.
- Short questions in Chinese and other scripts without spaces now trigger recall; the old ten-character rule skipped them.
- Recall and session-start reads are bounded to 8 seconds each, so a busy Mem server costs a turn seconds instead of minutes.
- An `nmem` executable set through `NMEM_CLI_PATH` now takes precedence over the first `nmem` on `PATH`, so a stale copy cannot silently serve older output.

## [0.5.24] - 2026-09-18

### Fixed

- Hermes transcript sync now retains unacknowledged session-owned messages after import or append failures and retries them before later deltas. This prevents branch sessions from permanently dropping an earlier turn when a later completed turn or session-end flush succeeds.
- Retry bookkeeping remains per session and preserves delta-only parent-prefix exclusion, so branch and resumed sessions recover missing turns without importing parent history.
- Repeated message sequences no longer truncate retry snapshots. Branch recovery uses the observed parent boundary when available; ambiguous content-only alignment retains pending messages without advancing acknowledgement until it can be resolved.
- The integration registry and release-contract tests now track the provider version together.

## [0.5.23] - 2026-07-12

### Added

- Windows users can now install or update the Hermes provider directly from PowerShell with `setup.ps1`; the native installer uses Hermes' `%LOCALAPPDATA%\hermes` home, validates the complete plugin before publishing files, preserves other active memory providers, and supports the MCP fallback without Git Bash or WSL.

## [0.5.22] - 2026-07-12

### Fixed

- The one-command installer now includes the managed-skill outcome module required by the provider. It also validates the installed Python module closure before reporting success, so an incomplete plugin cannot appear installed and then fail when Hermes loads it.

## [0.5.21] - 2026-07-07

### Fixed

- Managed skill outcome extraction now handles `find_skills` matches that omit an explicit version by defaulting matching skill records to version `1`.
- Managed-skills guidance now explicitly tells agents to call `find_skills` before filesystem or memory searches when looking for skills.

## [0.5.20] - 2026-07-06

### Added

- Hermes transcript sync now scans structured conversation history for Nowledge Mem `find_skills` results and best-effort reports `completed` outcomes through `nmem skills outcome`. Reports are deduplicated per live provider session.

## [0.5.19] - 2026-07-02

### Fixed

- Windows Hermes runs no longer flash a console window for each `nmem` CLI call when Hermes is launched through `pythonw.exe`. The provider now hides the child console for Windows subprocesses while keeping macOS and Linux behavior unchanged.

## [0.5.18] - 2026-06-18

### Changed

- The setup script now prints the installed provider version and the thread import endpoint from the files it actually wrote. This makes stale local Hermes runtime copies easy to spot after an update.
- Reinstall coverage now verifies that a stale `client.py` is overwritten by the current runtime copy.

## [0.5.17] - 2026-06-17

### Fixed

- Restored Hermes automatic thread capture on current lifecycle builds. The provider now accepts Hermes' full `messages` payload during completed-turn sync, uses it for transcript deltas, and keeps the session-boundary flush as a catch-up path when a turn write was missed.
- Final session flushes no longer skip delta-only sessions outright. For resume, branch, compression, or existing-thread cases, the provider aligns against messages it already wrote and appends only the missing tail, avoiding parent-history duplication while still recovering missed messages.
- The `post_llm_call` compatibility fallback now forwards Hermes `conversation_history` into the same transcript-sync path instead of reducing the write to only the latest user/assistant strings.

## [0.5.16] - 2026-06-11

### Fixed

- **Windows support for `setup.sh`.** The installer now resolves `HERMES_HOME` from `%LOCALAPPDATA%\hermes` (matching Hermes' own `_get_platform_default_hermes_home()`) when the environment variable is unset and the script is running under git-bash / MSYS / Cygwin. Previously it always fell back to `~/.hermes`, which silently wrote the plugin and `memory.provider` config to a path Hermes never reads on Windows — leaving installs that looked successful but never activated.
- **Python launcher detection.** Replaced the hard-coded `python3` call with a `python3 → python → py -3` fallback chain so the config-rewrite helper runs on standard python.org Windows installs (which only ship `python.exe`) as well as Linux/macOS. Fails with a clear error if no Python 3 is found instead of silently leaving `memory.provider` unset.
- **Soft preflight for `nmem` on the current shell PATH.** Emits a platform-specific warning (Windows / macOS / Linux) when the CLI is not visible, while making clear Hermes still finds it via `shutil.which` (PATHEXT-aware) so the plugin works regardless. Helps users on Windows notice the common case where the desktop installer added `nmem.cmd` to user PATH but the current git-bash session predates the install.
- **Windows `.cmd` invocation hardening.** Batch-shim calls now reject `%VAR%`-style arguments before `cmd.exe` can expand environment variables, use the canonical system `cmd.exe`, and keep ordinary percent text such as `100% done` intact.
- **Config save safety.** The provider now refuses to overwrite an unreadable or corrupt `nowledge-mem.json` and logs the read failure instead of silently replacing the file.
- Echoes the resolved Hermes home at startup so users can confirm the installer targeted the right directory before files are written.
- **Hermes transcript timestamps.** Preserves timestamp fields from Hermes lifecycle messages, including Unix seconds and milliseconds from `state.db`, and forwards them to Mem as local-time ISO timestamps with an explicit offset. This keeps auto-analyzed Hermes threads aligned with the user's system timezone instead of displaying UTC wall time.

### Changed

- Updated Hermes release guidance after upstream closed new in-tree memory providers. The Nowledge Mem Hermes integration now treats the standalone community package as the canonical release path, with upstream limited to an optional docs listing.

## [0.5.15] - 2026-05-14

### Fixed

- Fixed Hermes thread sync after `/new`, `/reset`, and other in-process session switches. The provider now tracks transcript delta counters per Hermes `session_id` and implements Hermes' `on_session_switch` lifecycle, so the first completed turn in a new session imports a new Mem thread instead of incorrectly trying to append to a thread that does not exist yet.
- Completed-turn sync now keeps the active Hermes session id instead of restoring the previous id after each write. This makes `sync_turn` and the session-boundary final flush agree on which Mem thread is current.
- Session switches that keep lineage, such as branch or compression, no longer reuse the previous session's counter for a new Hermes `session_id`. The provider treats those as per-turn delta sync until it has a safe full-transcript baseline.

## [0.5.14] - 2026-05-10

### Added

- `nmem_search` now exposes `min_importance`, forwarding it to `nmem m search --importance` so Hermes can filter out lower-priority memories during recall.

## [0.5.13] - 2026-05-02

### Fixed

- Added a `post_llm_call` compatibility fallback for Hermes builds that load memory providers through the general plugin hook path before the native provider lifecycle is available. One-shot `hermes chat -q` sessions now still sync completed turns as Mem threads.
- Thread appends now pass the resolved Mem space as an explicit append guard, matching import behavior.
- Initial turn sync is now idempotent when a fallback hook and native provider both see the same completed turn.

## [0.5.12] - 2026-05-02

### Fixed

- Hermes now syncs completed turns through the provider `sync_turn` lifecycle instead of relying only on end-of-session shutdown. This makes thread capture work for one-shot `hermes chat -q` sessions and keeps `on_session_end` as a final flush for longer sessions.

## [0.5.11] - 2026-04-27

### Fixed

- Clarified the provider transport boundary: memory operations use `nmem`, while long transcript payloads use the Mem API directly.
- Reduced lifecycle wording around compression and gateway cleanup to match the current Hermes host behavior.
- Remote transcript upload retry keeps Mem API keys in headers only. The provider still retries a misconfigured `/remote-api` path at the root endpoint, but no longer puts `nmem_api_key` into request URLs.

## [0.5.10] - 2026-04-27

### Fixed

- MCP fallback setup now writes the exact local endpoint with the trailing slash (`http://127.0.0.1:14242/mcp/`), matching the current Mem server and remote-access docs.

## [0.5.9] - 2026-04-15

### Added

- Hermes sessions now capture cleaned `user` / `assistant` transcript turns into Mem threads at real session boundaries through the native provider hook. The first flush imports the transcript; later flushes in the same live Hermes session append only the delta.
- The plugin manifest now declares `on_session_end`, so Hermes can trigger thread capture through its normal session-boundary lifecycle.

### Fixed

- Transcript persistence is now failure-safe inside the provider. Malformed transcript items are skipped, import/append failures stay non-fatal, and the provider only advances its local delta pointer after a successful write.
- Transcript payloads are sent through the Mem HTTP API instead of a single CLI argument, so long Hermes sessions do not hit OS argument-length limits.

## [0.5.8] - 2026-04-14

### Fixed

- `setup.sh` now repairs an existing `memory:` block when `provider` is missing or set to an empty string. Earlier builds installed the plugin files correctly but still exited with code `1`, which left users with a half-successful setup until they edited `config.yaml` by hand.
- The installer still refuses to overwrite a different non-empty `memory.provider` silently. It now explains that conflict directly instead of treating every non-ready `memory:` block as the same generic failure.

### Fixed

- Invalid `timeout` values in `~/.hermes/nowledge-mem.json` no longer crash the provider. Hermes now falls back to the default timeout and keeps the provider available.
- An explicit empty `space` in Hermes config now stays on `Default` instead of falling through to ambient `NMEM_SPACE`.
- Hermes CLI calls now honor that explicit Default-space choice end to end. Earlier builds still inherited `NMEM_SPACE` from the host process even after config resolved `space: ""`.
- Hermes' subprocess routing tests now cover both sides of the contract: explicit empty clears inherited lane env, and explicit non-empty space propagates the chosen lane.
- Hermes no longer synthesizes identity-derived lanes when the host never provided a real `agent_identity`.
- Invalid non-string `space` values in Hermes config now fall through to `space_by_identity`, `space_template`, and ambient env resolution instead of silently blocking the rest of the precedence chain.

### Changed

- The fallback `NMEM_SPACE` example now shows the real launcher form (`NMEM_SPACE="Research Agent" hermes`) so users can run it directly.

## [0.5.7] - 2026-04-10

### Fixed

- Provider-level lane resolution now matches the shared contract: Hermes config wins over ambient `NMEM_SPACE`, instead of the environment silently overriding the provider's configured lane.

### Changed

- Added `space_by_identity` for exact Hermes identity → space mapping, alongside the existing fixed `space` and derived `space_template` options.

## [0.5.6] - 2026-04-10

### Changed

- Clarified Hermes' space model around the provider-level lane. `NMEM_SPACE`, `space`, and `space_template` all choose the ambient space by human-facing name, while shared-space retrieval, default retrieval mode, and agent guidance remain owned by Mem's shared `/spaces` profile.

## [0.5.5] - 2026-04-08

### Fixed

- Restored compatibility with Hermes releases that expose `tools.registry` without the newer `tool_result` helper. The provider now prefers Hermes' built-in JSON helpers when available and falls back to the same payload shape when they are not.
- Fixed native tool registration for plugin mode. The provider now exposes its `nmem_*` tool schemas before initialization, which prevents Hermes from advertising the tools and then falling back to its built-in `memory` store with `Unknown tool` errors.
- Native `nmem_save` writes now pass `source=hermes` instead of inheriting the CLI default, so memories render in Nowledge Mem with Hermes attribution rather than generic `cli`.

## [0.5.4] - 2026-04-08

### Fixed

- Fixed native tool calls when Hermes passes list-shaped arguments for `labels`, `filter_labels`, or `memory_ids`. Earlier builds assumed comma-separated strings and could fail immediately on valid save or search requests.
- Normalized provider tool responses so Hermes gets structured `success: false` errors instead of an untyped immediate tool failure.

## [0.5.3] - 2026-04-08

### Changed

- Clarified the release path: official Hermes distribution means upstreaming the provider into `NousResearch/hermes-agent`, not waiting for a separate marketplace surface.
- Tightened the release notes and install guidance so the native provider is presented as the primary path, with MCP kept as a fallback rather than the main story.

## [0.5.2] - 2026-04-07

### Fixed

- **Thread message limit was silently capped at 10.** The plugin default limit of 50 was only sent to the CLI when explicitly overridden. Since the CLI's own default is 10, all default `thread_messages` calls returned 10 messages while the plugin told the LLM it was requesting 50. The `-n` flag is now always passed.

## [0.5.1] - 2026-04-07

### Fixed

- **Install path**: `setup.sh` now installs to `~/.hermes/plugins/nowledge-mem/` instead of `~/.hermes/plugins/memory/nowledge-mem/`. Hermes scans direct children of `plugins/`, so the nested `memory/` directory was invisible to the plugin loader.
- **Python imports**: changed bare imports (`from provider import ...`, `from client import ...`) to relative imports (`from .provider`, `from .client`). Hermes loads plugins via `importlib` with namespaced modules, which requires relative imports within the package.

## [0.5.0] - 2026-04-04

### Added

- **Native memory provider plugin** for Hermes v0.7.0+. Implements the `MemoryProvider` ABC with lifecycle hooks that replace behavioral guidance with deterministic behavior.
- **Automatic Working Memory injection** via `system_prompt_block()`. No manual `read_working_memory` tool call needed.
- **Per-turn proactive recall** via `prefetch()`. Relevant memories are searched and injected as context before every LLM call, without relying on SOUL.md guidance compliance.
- **User profile mirroring** via `on_memory_write()`. When Hermes writes a user fact to its built-in USER.md, the fact is also saved to Nowledge Mem for cross-tool availability.
- **Compression awareness** via `on_pre_compress()`. The provider returns a recovery hint for Hermes builds that consume provider compression output.
- **6 native tools** with clean `nmem_` prefix (e.g. `nmem_search` instead of `mcp_nowledge_mem_memory_search`). Graph tools (neighbors, evolves, labels) deferred until `nmem` CLI adds those commands.
- **`hermes memory setup` integration** via `get_config_schema()` and `save_config()`.
- **CLI-first client** (`client.py`) using only stdlib. Memory operations shell out to `nmem`, while long transcript payloads can use the Mem API directly.
- **Upsert by ID** on `nmem_save`: pass a stable `id` to create-or-update in one call. Eliminates the search-then-update dance for agents that track their own memory keys.

### Changed

- `setup.sh` now supports `--plugin` (default) and `--mcp` flags for choosing install mode.
- README rewritten for dual install paths: plugin (recommended) vs MCP-only (alternative).

## [0.4.0] - 2026-04-02

### Fixed

- **Behavioral guidance placement**: `~/HERMES.md` is not found by Hermes when working inside a git repository (the file walk stops at the git root). Changed primary placement to `~/.hermes/SOUL.md`, which is loaded on every session regardless of working directory.

### Changed

- `setup.sh` is now self-contained: downloads AGENTS.md from GitHub, no repo clone required. Run with `bash <(curl -sL ...)`.
- `setup.sh` now handles both MCP config and behavioral guidance in one command.
- All docs (README, website EN/ZH) updated to lead with one-command setup.
- Troubleshooting section documents the `~/HERMES.md` git repository limitation.

## [0.3.0] - 2026-04-01

### Added

- Setup script (`setup.sh`) that safely creates or appends behavioral guidance.
- "Hermes memory vs Nowledge Mem" section in README explaining when to use each system.
- "Recalls but never saves" troubleshooting entry with fix.

### Changed

- Behavioral guidance setup is now documented as a **required** step, not optional. This is the most common setup issue: without guidance, Hermes has tools but no instruction on when to use them proactively.
- AGENTS.md now explicitly addresses the dual-memory-system question: Hermes built-in memory for tool-specific facts, Nowledge Mem for cross-tool knowledge.
- `thread_persist` guidance now includes transparency note about transcript completeness.

## [0.2.0] - 2026-04-01

### Changed

- Behavioral guidance rewritten for general-purpose use (research, writing, planning), not just coding.
- README now explains global (`~/HERMES.md`) and project-level guidance with merge-not-overwrite instructions.
- MCP tool prefix (`mcp_nowledge_mem_`) documented in AGENTS.md header for clarity.
- Graph exploration tools (`memory_neighbors`, `memory_evolves_chain`) highlighted in README.

### Fixed

- All MCP URLs changed from `localhost` to `127.0.0.1`.
- `integrations.json`: `graphExploration` corrected to `true`, `threadSave.method` corrected to `mcp-tool`.

## [0.1.0] - 2026-03-31

### Added

- MCP-based integration connecting Hermes Agent to the Nowledge Mem knowledge graph.
- Full MCP tool access: memory search, add, update, delete, Working Memory, thread operations.
- Behavioral guidance (`AGENTS.md`) for project-level memory behavior in Hermes sessions.
- Remote access configuration for multi-machine setups.
