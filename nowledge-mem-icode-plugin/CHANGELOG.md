# Changelog

## [0.1.5] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.1.4] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.3] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.1.2] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## Unreleased

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.1] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## 0.1.0

- Initial iCode (Chrys) integration.
- Installer merges the `nowledge-mem` MCP server into an agent profile
  (`tools.mcp`, HTTP transport, progressive disclosure), installs the
  `user_prompt_submit` Context Bundle hook into `~/.chrys/hooks/hooks.yaml`,
  and copies the shared skills into `~/.agents/skills`.
- Honest capability set: working memory, search, distill, guided recall, and
  status via MCP + hook; no automatic thread capture (no registered iCode
  transcript parser yet — `save-handoff` skill instead).
- Idempotent install with timestamped backups and `--remove` manifest.
- Require a saved agent profile; preview mode makes no writes. Install with uv-provided PyYAML on macOS, Linux, or Windows.
- Preserve foreign/user-edited skills and configuration, track ownership across updates, and restore forced-replacement backups on removal.
- Require matching remote endpoint credentials; support the CLI config-directory override and cap context/fallback calls at eight seconds total.
- Run focused installer/hook regression tests on Linux, macOS, and Windows in CI.
