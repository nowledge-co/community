# Changelog

## [0.1.8] - Unreleased

- MCP follows the current Nowledge Mem connection when a new host session starts. Requires nmem 0.10.126 or later with the `mcp` command.

## [0.1.7] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## [0.1.6] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.5] - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## [0.1.4] - Unreleased

- Allow extra time for local Bridge arrival hooks under host load.

## 0.1.3

- Consume local Bridge mailbox notices for actual host sessions and release subscriptions on session end.

## Unreleased

- Automatic CodeBuddy capture now uses the shared durable per-session queue and
  never falls back to synchronous full-session sync in a lifecycle hook.

## [0.1.2] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## 0.1.1 - 2026-07-25

- Keep the CodeBuddy package scoped to CodeBuddy startup context, provenance, documentation, and marketplace loading.
- Move WorkBuddy to its dedicated connector package so both hosts keep independent MCP and transcript identities.
