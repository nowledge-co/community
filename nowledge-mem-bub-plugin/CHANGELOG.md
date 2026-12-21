# Changelog

## [0.7.11] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).
- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.7.10] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.7.9] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.7.8] - 2026-11-24

### Fixed

- Install the hook dependency when the plugin is installed on its own, so Bub can load it immediately.

## [0.7.6] - 2026-11-24

### Fixed
- `mem.save` skips a save only when an identical Memory exists. A related
  Memory whose relative search score read 1.0 against Cloud no longer drops
  the save (https://github.com/nowledge-co/mem/issues/11091).

### Changed

- Mark fallback save dates explicitly rather than presenting them as event dates; verify conflicting evidence against its sources.
- Recalled memories are packed by a 6,000-character budget with whole memories instead of 300-character snippets, and each one is dated with when the event happened or when its source conversation took place.

## [0.7.7] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.7.5] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.
- Default thread reads to eight messages when no limit is supplied.
- Preserve matched-message positions so late-thread evidence can be selected without page walking.

## [0.7.4] - 2026-10-08

- Publish verified wheel and sdist through GitHub OIDC trusted publishing. Runtime behavior is unchanged.

## 0.7.3 (2026-07-02)

- Fixed: Windows CLI calls now hide the child console window when Bub invokes `nmem`, avoiding visible `cmd.exe` flashes during memory operations.

## 0.7.2 (2026-06-07)

- Fixed: `mem.save` no longer defaults an omitted memory type to `fact`. When the agent is unsure, Nowledge Mem now classifies the memory type itself.

## 0.7.1 (2026-06-07)

- Changed: `mem.context` and session-context injection now read Context Bundle first, including identity, active scope, active rules, and Working Memory.
- Changed: Working Memory remains the fallback for older `nmem` clients or older servers.
- Changed: bundled guidance now saves durable knowledge proactively instead of asking before every save.

## 0.2.2 (2026-03-23)

- Changed: strengthened autonomous save guidance in system prompt to align with shared behavioral guidance across all Nowledge Mem integrations.
- Changed: updated token budget comment (~50 → ~70 tokens) to match actual guidance length.

## 0.2.0 (2026-03-17)

- Fixed: memory context (Working Memory + recalled knowledge) no longer injected into system prompt, which was breaking LLM prefix cache and causing full KV recomputation every turn. Context now injected via `build_prompt` hook into user prompt space. System prompt stays static and cacheable. Contributed by @frostming.
- Fixed: trailing slash in API URL no longer causes silent 404 — URLs like `https://mem.example.com/` are now normalized at config load time.
- Changed: `system_prompt` hook now returns only static behavioral guidance (identical every turn), preserving prefix cache.
- Changed: memory loading moved from `load_state` hook to private `_load_memory` method called from `build_prompt`.
- Changed: skill directory renamed from `bub_skills/` to `skills/` for consistency.

## 0.1.2 (2026-03-12)

- Fixed: nmem cli argument issue by @ferstar via https://github.com/nowledge-co/community/pull/118

## 0.1.1 (2026-03-12)

- Fixed: broad `NmemError` catch in `save_state` no longer causes double timeout (up to 30s) when nmem is unreachable — only retries on "not found" errors, and caches thread existence after first success
- Fixed: `bub_skills` package now includes `__init__.py` so bub can discover the bundled skill via `importlib`
- Removed: unused `get_memory` method from client

## 0.1.0 (2026-03-12)

Initial release — brings cross-tool knowledge into Bub.

- 9 tools (`mem.search`, `mem.save`, `mem.context`, `mem.connections`, `mem.timeline`, `mem.forget`, `mem.threads`, `mem.thread`, `mem.status`) for searching and saving knowledge across all your AI tools
- Hook-based integration: behavioural guidance via `system_prompt`, optional Working Memory injection via `load_state`, incremental thread capture via `save_state`
- Two modes: default (agent-driven, on-demand) and session context (auto-inject Working Memory + recalled knowledge each turn)
- Conversations in Bub flow into Nowledge Mem so other tools can find them
- Pre-save deduplication check
- Bundled `nowledge-mem` skill for agent self-guidance
- Access Anywhere support via `~/.nowledge-mem/config.json` or `NMEM_API_URL` / `NMEM_API_KEY`
