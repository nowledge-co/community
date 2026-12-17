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
