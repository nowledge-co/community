# Changelog

## [0.1.8] - Unreleased

- Use only the native session ID for Bridge operations. Transcript filenames remain available for capture only.

## [0.1.7] - 2026-12-21

- Automatically prepare Cloud Bridge sessions on first prompt via the shared Pi extension without requiring `NMEM_AGENT_CONTEXT`, staying silent on Local backends, offline unverified probes, and unconfigured `feature_disabled` Cloud accounts (#1277).
- Ship a host-specific Bridge skill and require the Pi runtime with bounded collaboration checks.

## [0.1.6] - 2026-11-26

- Update Bridge host/session notice adapters and shared local-cache consumer support. Actual notification availability depends on the host hook and a compatible CLI; native sessions and idle wakeup are unchanged.

## [0.1.5] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.1.4] - 2026-11-12

- Require Pi 0.8.18 with redirect-safe transcript and Space-roster requests.

## [0.1.3] - 2026-11-12

### Fixed

- Declare the exact Space protocol on direct HTTP session synchronization so
  workspaces using current Spaces can accept captured conversations.
- Preserve the selected destination; do not fall back to an unscoped write
  when a configured Space cannot be resolved.

## Unreleased

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.2] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## [0.1.1] - 2026-10-08

- Require Pi 0.8.10 or newer on the compatible 0.8.x line and align runtime version diagnostics.
- Publish through GitHub OIDC trusted publishing with a verified npm artifact.

## [0.1.0] - 2026-09-22

### Added

- Native Step Code package with startup context injection and memory skills.
- Automatic thread synchronization at the settled-agent boundary, with final lifecycle flushes.
- Stable `source_app=step-code` attribution and `nmem t sync --from step-code` historical backfill.
