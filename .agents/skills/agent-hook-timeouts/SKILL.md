---
name: agent-hook-timeouts
description: Assess or change agent integration hook timeouts, including host event limits, installed behavior, and timeout regression coverage.
---

# Agent hook timeouts

Use this when designing, reviewing, or changing a host integration's hook timeout or related execution budget.

- Preserve current Bridge notice timeouts unless the user explicitly requests a change. A timeout failure alone is a reason to investigate, not authorization to tune every host.
- Identify the exact host, event, installed version, time unit, and all execution paths, including packaged hooks and generated or legacy installers. Do not apply one host's limits to another.
- For Codex `SessionEnd`, the host maximum is **3 seconds**; larger values are clamped and can warn on plugin load. The correction and regression coverage are documented in [community PR #1122](https://github.com/nowledge-co/community/pull/1122). Verify current host documentation or implementation before relying on this limit, as host versions can change.
- Before proposing a new deadline, distinguish observed end-to-end hook wall time from remote service latency, include process startup and cleanup, and leave headroom below the host cap. Report missing or censored measurements rather than inventing a percentile. A longer timeout is a ceiling, not a fixed delay, but can extend blocking when a hook stalls.
- Check the nested subprocess deadlines against the outer host budget and retain fail-safe behavior. For cache-only notice hooks, preserve the no-network contract. If useful work cannot reliably complete within the host cap, investigate reducing or moving work instead of exceeding the cap.
- Protect affected events and registration paths with behavioral or contract coverage, including generated installer output and unrelated user hooks where applicable. Check existing CI; separately verify loading the packaged plugin in an isolated host profile and report installed-host acceptance independently from source and CI.
- Follow the integration registry and release contract for shipped changes; account for each actual distribution channel. Do not modify active user configuration merely to run a test.
