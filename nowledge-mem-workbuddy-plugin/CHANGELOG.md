# Changelog

## [0.2.7] - Unreleased

- MCP follows the current Nowledge Mem connection when a new host session starts. Requires nmem 0.10.126 or later with the `mcp` command.

## [0.2.6] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.2.5] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.2.4] - Unreleased

- Show the memory graph in the chat after a Memory search, when Mem offers the graph tool. Otherwise the answer stays text.

## [0.2.3] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.2.2] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## 0.2.1 - 2026-10-13

- Lead desktop installation with Plugins -> +, explicit enable/reload and MCP Trust checks instead of assuming slash commands register components in every WorkBuddy desktop release.
- Keep ordinary updates non-destructive; reserve removal/re-add for an explicitly diagnosed wrong-marketplace migration.
- Declare exact Spaces semantics on the bundled MCP connection and document native desktop connector overrides.
- Distinguish full-plugin lifecycle capture from the skill + MCP manual fallback.

- Treat `NMEM_CLI_PATH` as an explicit override. If it points to a missing
  executable, WorkBuddy hooks now fail open and log the missing CLI instead of
  silently falling back to a different system `nmem`.
- Automatic main-agent and subagent capture now uses the shared durable queue
  and never falls back to synchronous full-session import inside the hook.

## 0.2.0 - 2026-07-25

- Give WorkBuddy its own connector package and MCP identity instead of inheriting CodeBuddy provenance.
- Distribute WorkBuddy through its host-specific raw marketplace manifest and a sparse `git-subdir` checkout, avoiding WorkBuddy's `.codebuddy-plugin`-first repository-root resolution.
- Load current Nowledge context at session start and add a quiet memory-routing hint before prompts.
- Capture main-agent and subagent transcripts at `PreCompact`, `Stop`, `SubagentStop`, and `SessionEnd`, using WorkBuddy's separate `agent_id` so subagent messages cannot collide with the parent thread.
- Use WorkBuddy's managed Node runtime and resolve the desktop or standalone `nmem` CLI without relying on Python or a login-shell PATH.
- Bound startup context and fallback reads inside WorkBuddy's hook deadline.
- Keep WorkBuddy responsive when Mem is unavailable; hook failures are logged and never block the session.
