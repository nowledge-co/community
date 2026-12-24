# Agent compatibility

Use Node 24 and Python 3.12 in a disposable environment. Run from this directory
on Linux or macOS. These checks execute code from the checkout, including Codex
hooks with trust prompts bypassed for one invocation. Use a trusted checkout or
an isolated runner without secrets. A temporary home isolates settings but does
not sandbox arbitrary code.

```sh
npm ci --ignore-scripts --no-audit
npm rebuild @opencode/cli @anthropic-ai/claude-code --offline
python smoke.py claude
python smoke.py codex
python smoke.py opencode
python -m pip install -r requirements.txt
python smoke.py openhands
(cd dsh && npm ci --ignore-scripts --no-audit && node node_modules/pnpm/install.js)
sh dsh/smoke.sh
```

- Claude Code loads the checkout via `--plugin-dir` with tools disabled.
  Its SessionStart hook must inject the fixture bundle into a local Messages request.
- DeepSeek Harness uses its own locked CLI and mock server. The plugin's
  installed-host tests pack and install the bundle, run a synthetic tool turn
  in the host sandbox and check Bridge context and clean transcript capture.
  A local MCP server exercises tool and resource discovery, Space routing
  and connection recovery. Its dependencies match the plugin's test fixtures.
  Keep both DSH package versions aligned. If installation rejects an upgrade,
  check the plugin peer ranges and test the new host before changing support.
- Codex installs the local marketplace plugin and runs an ephemeral turn.
  The loopback Responses server checks the first request for memory returned by
  the fixture CLI. The temporary MCP URL points to the same fixture and returns
  404. This check does not exercise the MCP transport.
- OpenCode loads a directory adapter around the committed distribution bundle
  in a standalone CLI. The adapter forwards registrations to the host and
  invokes context, search and handoff callbacks with fixture inputs.
  It does not simulate an entire model turn or idle transcript capture.
- OpenHands installs the plugin and passes its hooks to the SDK's HookManager.
  A loopback Mem endpoint serves a bundle on the first turn. Later turns check
  lightweight guidance and disabled injection. The existing OpenHands workflow
  also checks the baseline SDK in a separate environment.

Dependabot checks the test manifests daily. Review the CLI and SDK updates and
the compatibility jobs before merging. Keep the OpenHands baseline independent.
No release manifest, model key or live Mem account is needed.

## One compatibility workflow

`integration-watch.yml` requests 00:17 Singapore time (16:17 UTC on the
previous date; GitHub may delay or skip schedules). Use Run workflow for an
extra snapshot. Dependabot proposes lock updates; it does not schedule
host tests. The same runner and fixtures serve both paths:

* On pull requests, test the proposed locks for affected hosts only. A
  shared harness change selects all six. A shared npm lock-only change
  selects its three consumers. No latest discovery, platform sweep, or
  historical report is needed on a PR. A subsequent push to main does not
  repeat the PR; the daily run covers main, including direct pushes.
* Scheduled and manual runs exercise the whole inventory. Pi and DSH, like
  other npm hosts, need only one run when **every direct host dependency**
  matches the lock by version and integrity. The report marks this as
  `same artifact` (`reused_control`); the locked receipt must exist and
  pass. An unhashed pip pin cannot establish this equality.

### Daily and manual evidence

* Freeze once: read every integration ID, query the sources in watch.py,
  and record exact direct versions, npm integrity or PyPI wheel hashes.
  DSH's mock follows the CLI version, not its independent latest tag.
  GitHub-only observations record a release ID. The seven npm/PyPI channel
  checks compare published versions with the registry, not installability.
  Neither ClawHub nor desktop-only stores are certified by these checks.
* Six Linux hosts run daily even without a version change. Pi loads the
  extension with the actual SDK and checks lifecycle handlers and bridge-wake.
  Other hosts exercise the fixtures above. Both lanes use this checkout's
  plugin, not necessarily the currently installed public package. Direct
  versions are frozen; new transitive dependencies, pip dependencies and
  runner images may move. A latest-only smoke failure is a lead, not proof.
* Linux, macOS and Windows separately exercise fixture contracts. See job
  logs for skips. Metadata-only and unprobed rows do not count as host passes.
  Add a reviewed source to OBSERVE or a probe and pinned control to HOSTS.
  Do not construct shell commands from integration install instructions.
* Inspect the job summary and 30-day integration-report artifact, including
  failed runs. A failed freeze has no report. Scheduled runs compare with
  the last completed scheduled snapshot when available. Re-run **all** jobs
  for a fresh plan; do not mix receipts. Triage with the
  [maintainer skill](../../.agents/skills/integration-watch/SKILL.md).
  No agent credentials or automatic issue, merge or release permissions.

Replay from the repository root in **separate clean Linux runners** with
Node 24, Python 3.12 and no credentials. Download frozen-releases from the
same scheduled/manual run to obtain plan.json (or generate a new snapshot with
`python tests/agent_compat/watch.py`). The probe replaces node_modules and
can install Python packages; temporary HOME is not a security sandbox.

```sh
python tests/agent_compat/probe.py codex-cli locked
# In a second fresh checkout at the same SHA, with the same plan.json:
python tests/agent_compat/probe.py codex-cli latest
```

Offline monitor tests: `python -m unittest discover -s tests/agent_compat -p test_watch.py`.
