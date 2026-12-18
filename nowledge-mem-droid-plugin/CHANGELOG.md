# Changelog

## [0.1.7] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.6] - Unreleased

- Run lifecycle context hooks on Windows and Unix hosts.
- Require Node.js 20 or newer on Droid's PATH for all automatic lifecycle hooks; check `node --version` before updating.

## [0.1.5] - Unreleased

- Allow extra time for local Bridge arrival hooks under host load.

## 0.1.4

- Consume local Bridge mailbox notices for actual host sessions and release subscriptions on session end.

## Unreleased

- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.3] - 2026-11-20

- Add an opt-in model-facing reminder to check the approved Nowledge Bridge Agent mailbox.

## [0.1.2] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## 0.1.1

- Session-start and compaction hooks now load Context Bundle when available, then fall back to Working Memory and the legacy local file. Droid receives identity, active scope, active rules, and current priorities on newer Nowledge Mem installs while older `nmem` clients keep working.

## 0.1.0

- Initial Droid plugin package for Nowledge Mem
- Native Factory marketplace packaging inside the `community` repository
- Working Memory bootstrap hooks for startup, resume, clear, and compaction
- Routed recall, distillation, and status commands through `nmem`
- Honest `save-handoff` semantics with no fake `save-thread` claim
