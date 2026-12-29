# Changelog

## 0.1.7 - Unreleased

- Load the startup snapshot and save Sessions when an AI Identity has no default Space. The Space now resolves as it does without an identity; previously both were skipped without a message.

## 0.1.6 - Unreleased

- Added a credential-free stdio setup for nmem 0.10.126+ without changing existing HTTP installations.

## 0.1.5 - 2026-12-21

- Automatically prepare Cloud Bridge sessions on startup/first prompt via bounded single-shot `bridge session prepare --cloud-only` without requiring `NMEM_AGENT_CONTEXT` (`NMEM_BRIDGE_SESSION_MAILBOX=0` opts out); stay silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).

## 0.1.4 - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## 0.1.3 - Unreleased

- Ask agents to inspect fresh Bridge arrival and reply notices once at the next safe tool boundary in the current turn, before unrelated work or finishing, without polling or automatically executing message contents.

## 0.1.2

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## 0.1.1

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## 0.1.0

- Add the Nowledge Mem plugin for Dim: SessionStart Context Bundle / Working
  Memory with routing guidance, UserPromptSubmit routing text, Mem MCP server,
  five skills, and automatic Thread capture at each completed Stop.
- Capture reads the Session through Dim's `session export` with the daemon's own
  executable (never a `PATH` lookup), imports only operator and completed
  assistant text up to the last turn end with the checkpointed-delta contract
  of `nmem t import`, and re-imports in full when the imported prefix changed.
  State and diagnostics stay nmem-side, in a per-user directory checked before
  every write, with no conversation content; the state keeps the local position
  apart from Mem's acknowledged Thread count, so a full re-import into an
  existing Thread still leaves later Stops sending only the new messages.
- Support Collaboration member Sessions as their own Threads.
- Support Windows through `commandWindows` and a PowerShell launcher.
- Close both pending-marker handoff windows: a Stop delayed before publishing
  its marker retries ownership instead of leaving the final turn uncaptured.
