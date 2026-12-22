# Changelog

## [0.1.8] - Unreleased

- Use nmem stdio for the local MCP connection (nmem 0.10.126+).

## [0.1.7] - Unreleased

- Clarify when to check approved Bridge mail without a notice and how to avoid repeating work after duplicate hints.

## [0.1.6] - 2026-11-24

- Add opt-in startup guidance for the approved Bridge Agent mailbox in Devin CLI.

## [0.1.5] - Unreleased

- Use the canonical Claude Code marketplace shorthand in the bundled host guide.

## [0.1.4] - Unreleased

- Add Dim to the `check-integration` host table with its product-home detection and local-directory install command.
- `distill-memory` now says where a Team save lands: with no named Space it goes to your personal space ("Only me"), Mem reports the destination, and sharing means saving with `--space`. Guidance only; no runtime change.

## [0.1.3] - 2026-10-13

- Route WorkBuddy diagnostics to desktop marketplace installation, enable/reload and explicit MCP Trust; keep ordinary updates non-destructive.

## [0.1.2] - 2026-10-11

### Fixed

- Search first, inspect at most one small targeted thread range per question, and report evidence gaps rather than walking offsets.
- Preserve explicit target ranges, progressive graph exploration and existing session capture.

## 0.1.1

- Run lifecycle hooks on Windows. Devin runs hooks in a POSIX shell, which
  cannot find the Desktop's `nmem.cmd` by the bare name `nmem`, so every hook
  exited 127. The hooks now fall back to `nmem.cmd` when `nmem` does not
  resolve. Until the next Nowledge Mem release, whose CLI answers failed
  hooks with an empty JSON response, Devin may still report that a failed
  hook's output could not be parsed.

## 0.1.0

- Add the native Devin manifest, credential-free local MCP connection, and
  namespaced memory skills.
- Capture exact local sessions after turns, compaction, and session end through
  Devin lifecycle hooks and `nmem t sync --from devin --hook-stdin`.
- Support local CLI/Desktop message-tree import and enterprise Cloud v3
  synchronization while keeping child sessions as separate Threads.
