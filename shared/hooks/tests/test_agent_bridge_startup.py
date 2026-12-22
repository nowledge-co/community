"""Verify the packaged startup hint and on-host adapters without mailbox I/O."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
HELPERS = ROOT / "shared" / "hooks"
sys.path.insert(0, str(HELPERS))
from agent_bridge_startup import bridge_startup_hint, create_bridge_startup_hint
from agent_bridge_notices import bridge_session_hint

OPTED_IN = {"NMEM_BRIDGE_INBOX_ON_START": "1", "NMEM_AGENT_CONTEXT": "private-role"}


class AgentBridgeStartupTests(unittest.TestCase):
    def test_enabled_by_default_with_named_context_and_supports_opt_out(self):
        self.assertEqual(bridge_startup_hint({}), "")
        self.assertEqual(bridge_startup_hint({**OPTED_IN, "NMEM_AGENT_CONTEXT": " \t "}), "")
        for disabled in ("0", "false", "FALSE", "no", "off"):
            self.assertEqual(
                bridge_startup_hint({"NMEM_BRIDGE_INBOX_ON_START": disabled, "NMEM_AGENT_CONTEXT": "role"}),
                "",
            )
        default_hint = bridge_startup_hint({"NMEM_AGENT_CONTEXT": "private-role"})
        self.assertEqual(default_hint, bridge_startup_hint(OPTED_IN))
        self.assertNotIn("private-role", default_hint)

    def test_hint_uses_the_scoped_bridge_cli_contract(self):
        hint = bridge_startup_hint(OPTED_IN)
        for token in (
            "endpoint.address", "endpoint.scope.space_id", "top-level identity and space_id",
            "omit --enable", "--resolved-space-id", "without --wait or --watch",
            "messages[].message", "Resume only its returned operation",
        ):
            with self.subTest(token=token):
                self.assertIn(token, hint)

    def test_approved_collaboration_has_bounded_checks_without_push(self):
        hint = bridge_startup_hint(OPTED_IN)
        for phrase in (
            "Only during approved collaboration",
            "one scoped page at task start or resume, handoff and before completion",
            "even without a notice",
            "Never poll or repeat work on duplicate hints",
            "do not authorize subscriptions",
            "on explicit request",
        ):
            self.assertIn(phrase, hint)

    def test_packaged_role_guides_preserve_delivery_boundaries(self):
        registry = json.loads((ROOT / "integrations.json").read_text(encoding="utf-8"))
        entries = {item["id"]: item for item in registry["integrations"]}
        for key in ("pi", "omp", "step-code", "cursor"):
            with self.subTest(host=key):
                entry = entries[key]
                self.assertIn("bridge", entry["skills"])
                skill = ROOT / entry["directory"] / "skills/bridge/SKILL.md"
                text = " ".join(skill.read_text(encoding="utf-8").split())
                self.assertIn("before completion, even without a notice", text)
                self.assertIn("Opening a message records a read", text)
                self.assertIn("Resume only that operation", text)
                self.assertIn("on explicit request", text)

    def test_only_one_hint_per_live_session(self):
        for_session = create_bridge_startup_hint()
        self.assertEqual(for_session("first", {}), "")
        self.assertEqual(for_session("", OPTED_IN), "")
        self.assertEqual(for_session("first", OPTED_IN), bridge_startup_hint(OPTED_IN))
        self.assertEqual(for_session("first", OPTED_IN), "")
        self.assertEqual(for_session("second", OPTED_IN), bridge_startup_hint(OPTED_IN))

    @unittest.skipUnless(shutil.which("node"), "Node is needed to verify both hook runtimes")
    def test_js_and_python_use_the_same_hint(self):
        path = (HELPERS / "agent-bridge-startup.mjs").as_uri()
        program = (
            f"import {{ bridgeStartupHint, createBridgeStartupHint }} from {json.dumps(path)};"
            f"const env = {json.dumps(OPTED_IN)};"
            "const hint = createBridgeStartupHint();"
            "process.stdout.write(JSON.stringify([bridgeStartupHint(env), hint('one', env), hint('one', env)]));"
        )
        values = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", program], text=True))
        expected = bridge_startup_hint(OPTED_IN)
        self.assertEqual(values, [expected, expected, ""])

    @unittest.skipIf(os.name == "nt", "these two host adapters use POSIX hook syntax")
    def test_shell_hooks_inject_only_static_guidance(self):
        for host in ("codebuddy",):
            config = json.loads((ROOT / f"nowledge-mem-{host}-plugin/hooks/hooks.json").read_text())
            startup = next(hook["command"] for group in config["hooks"]["SessionStart"] for hook in group["hooks"] if "<nowledge_bridge_startup>" in hook["command"])
            for environment in (
                {},
                {"NMEM_AGENT_CONTEXT": "private-role"},
                {"NMEM_BRIDGE_INBOX_ON_START": "0", "NMEM_AGENT_CONTEXT": "private-role"},
                OPTED_IN,
                {**OPTED_IN, "NMEM_AGENT_CONTEXT": "   "},
            ):
                with self.subTest(host=host, enabled=bool(bridge_startup_hint(environment))):
                    result = subprocess.check_output(["sh", "-c", startup], env=environment, text=True).rstrip()
                    self.assertEqual(result, bridge_startup_hint(environment))

    @unittest.skipIf(os.name == "nt", "the optional Devin hook uses POSIX shell syntax")
    def test_devin_local_hook_outputs_session_context_json(self):
        config = json.loads((ROOT / "nowledge-mem-devin-plugin/hooks/bridge-local.json").read_text())
        startup = config["SessionStart"][0]["hooks"][0]["command"]
        self.assertEqual(subprocess.check_output(["sh", "-c", startup], env={}, text=True), "")
        self.assertEqual(
            subprocess.check_output(
                ["sh", "-c", startup],
                env={"NMEM_BRIDGE_INBOX_ON_START": "0", "NMEM_AGENT_CONTEXT": "private-role"},
                text=True,
            ),
            "",
        )
        default_response = subprocess.check_output(
            ["sh", "-c", startup], env={"NMEM_AGENT_CONTEXT": "private-role"}, text=True
        )
        self.assertEqual(json.loads(default_response)["hookSpecificOutput"], {
            "hookEventName": "SessionStart",
            "additionalContext": bridge_startup_hint(OPTED_IN),
        })
        response = subprocess.check_output(["sh", "-c", startup], env=OPTED_IN, text=True)
        self.assertEqual(json.loads(response)["hookSpecificOutput"], {
            "hookEventName": "SessionStart",
            "additionalContext": bridge_startup_hint(OPTED_IN),
        })

    @unittest.skipUnless(shutil.which("node"), "Node is needed for the MiMo Code file hook")
    def test_mimo_only_transforms_the_first_eligible_model_request(self):
        path = (HELPERS / "adapters" / "mimo-code" / "nowledge-bridge.js").as_uri()
        program = f"import hooks from {json.dumps(path)};\n" + """
const transform = hooks['experimental.chat.messages.transform'];
const original = { info: { role: 'user', sessionID: 'one' }, parts: [{ type: 'text', text: 'Hello' }] };
const synthetic = { ...original, parts: [{ type: 'text', text: 'Internal', synthetic: true }] };
const second = { ...original, info: { ...original.info, sessionID: 'two' } };
const project = async message => {
  const output = { messages: [message] };
  await transform({}, output);
  return output.messages[0].parts[0].text;
};
process.stdout.write(JSON.stringify([
  await project(synthetic), await project(original), await project(original),
  await project(second), original.parts[0].text,
]));
"""
        env = {**os.environ, **OPTED_IN}
        values = json.loads(subprocess.check_output(
            ["node", "--input-type=module", "-e", program], env=env, text=True,
        ))
        expected = bridge_startup_hint(OPTED_IN)
        self.assertEqual(values[0], "Internal")
        self.assertIn(expected, values[1])
        self.assertEqual(values[2], "Hello")
        self.assertIn(expected, values[3])
        self.assertEqual(values[4], "Hello")

    @unittest.skipUnless(shutil.which("node"), "Node is needed for the MiniMax Code hook")
    def test_minimax_local_plugin_emits_model_context(self):
        directory = HELPERS / "adapters" / "minimax-code"
        package = json.loads((directory / ".claude-plugin" / "plugin.json").read_text())
        hook = package["hooks"]["SessionStart"][0]
        self.assertEqual(hook["matcher"], "startup|resume")
        self.assertEqual(hook["hooks"][0]["command"], 'node "${PLUGIN_ROOT}/session-start.mjs"')
        command = ["node", str(directory / "session-start.mjs")]
        response = subprocess.check_output(command, env=os.environ.copy(), text=True, input="")
        result = json.loads(response)["hookSpecificOutput"]
        self.assertEqual(result["hookEventName"], "SessionStart")
        self.assertTrue(
            result["additionalContext"].startswith(
                "Check the agent shell for a nonblank, approved NMEM_AGENT_CONTEXT"
            )
        )
        self.assertIn("NMEM_BRIDGE_INBOX_ON_START=0", result["additionalContext"])
        self.assertIn("Skip the inbox if missing or disabled", result["additionalContext"])
        self.assertTrue(result["additionalContext"].endswith(bridge_startup_hint(OPTED_IN)))

    def test_kimi_prompt_hook_uses_a_distinct_session_and_host(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**OPTED_IN, "HOME": directory, "USERPROFILE": directory,
                   "PATH": os.environ["PATH"], "NMEM_CLI_PATH": str(Path(directory) / "missing")}
            def invoke(host, session, event="UserPromptSubmit", **extra):
                return subprocess.check_output(
                    [sys.executable, str(HELPERS / "kimi-bridge-startup.py"), host],
                    env=env, text=True, input=json.dumps({"hook_event_name": event, "session_id": session, **extra}),
                ).rstrip()

            expected = bridge_startup_hint(OPTED_IN)
            self.assertEqual(invoke("kimi-code", "one", "SessionStart"), "")
            self.assertEqual(invoke("kimi-code", ""), "")
            self.assertEqual(invoke("kimi-code", "one", agent_id="subagent"), "")
            self.assertEqual(invoke("kimi-code", "one"), expected + "\n" + bridge_session_hint("kimi-code", "one"))
            self.assertEqual(invoke("kimi-code", "one"), "")
            self.assertEqual(invoke("kimi-work", "one"), expected + "\n" + bridge_session_hint("kimi-work", "one"))

    def _sample_prepare_reply(self, host, session_id):
        selection = {
            "scope": {
                "store_id": "store-1",
                "store_incarnation": "inc-1",
                "workspace_id": None,
                "space_id": "dev-team",
            },
            "address": {
                "agent_id": f"{host}-agent",
                "identity_birth": "birth-1",
                "custodian_id": "cust-1",
                "attachment_id": "att-1",
                "attachment_generation": 1,
            },
        }
        return {
            "schema_version": 1,
            "state": "prepared",
            "host": host,
            "native_session_id": session_id,
            "context": "bridge-auto-1",
            "selection": selection,
            "resumed": False,
            "delivery_ready": True,
            "contact": "nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc",
            "receiving_capability": {"protocol_version": 2, "receive_mode": "auto", "recovery_owner": "server"},
            "registration": {
                "address": {
                    "schema_version": 2,
                    "scope": selection["scope"],
                    "agent": selection["address"],
                    "session_id": "sess-1",
                    "registration_id": "reg-1",
                    "mailbox_id": "019b2334-5678-7123-8123-123456789abc",
                    "binding_generation": 1,
                },
                "state": "active",
                "closed_at": None,
                "registered_at": 1,
                "observed_at": 2,
                "lease_expires_at": 3,
            },
            "proof": "private-secret",
        }

    def test_python_automatic_cloud_prepare_without_context_and_silent_gates(self):
        from agent_bridge_startup import bridge_automatic_session_hint

        calls = []

        def fake_ready(_exe, args, **_kw):
            calls.append(args)
            return 0, self._sample_prepare_reply("hermes", "sess-auto-1"), ""

        rendered = bridge_automatic_session_hint("hermes", "sess-auto-1", env={}, runner=fake_ready)
        self.assertEqual(
            calls,
            [["bridge", "session", "--host=hermes", "--session-id=sess-auto-1", "prepare", "--cloud-only"]],
        )
        self.assertIn("## Nowledge Bridge automatic session", rendered)
        observation = json.loads(rendered.split("\n\n")[1])
        self.assertTrue(observation["delivery_ready"])
        self.assertEqual(observation["contact"], "nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc")
        self.assertEqual(
            observation["session_args"],
            ["--agent-context=bridge-auto-1", "bridge", "session", "--host=hermes", "--session-id=sess-auto-1"],
        )
        self.assertNotIn("private-secret", rendered)

        # Silent on Local backend, feature_disabled without explicit context, and opt-out.
        self.assertEqual(
            bridge_automatic_session_hint(
                "hermes",
                "sess-local",
                env={},
                runner=lambda _e, _a, **_k: (
                    0,
                    {"schema_version": 1, "backend": "local", "state": "skipped_local_backend", "delivery_ready": None},
                    "",
                ),
            ),
            "",
        )
        self.assertEqual(
            bridge_automatic_session_hint(
                "hermes",
                "sess-ext",
                env={},
                runner=lambda _e, _a, **_k: (1, {"error_code": "feature_disabled", "http_status": 403}, ""),
            ),
            "",
        )
        opt_out_calls = []
        self.assertEqual(
            bridge_automatic_session_hint(
                "hermes",
                "sess-off",
                env={"NMEM_BRIDGE_SESSION_MAILBOX": "0"},
                runner=lambda _e, a, **_k: opt_out_calls.append(a),
            ),
            "",
        )
        self.assertEqual(opt_out_calls, [])

        # Timeout reports explicit phase, reason, and prepare_args.
        timeout_rendered = bridge_automatic_session_hint(
            "dim",
            "sess-timeout",
            env={},
            runner=lambda _e, _a, **_k: (None, None, "timeout"),
        )
        timeout_obs = json.loads(timeout_rendered.split("\n\n")[1])
        self.assertEqual(timeout_obs["phase"], "prepare")
        self.assertEqual(timeout_obs["reason"], "prepare_timeout")
        self.assertEqual(
            timeout_obs["prepare_args"],
            ["--json", "bridge", "session", "--host=dim", "--session-id=sess-timeout", "prepare"],
        )

    @unittest.skipUnless(shutil.which("node"), "Node is needed to verify JS automatic Bridge startup")
    def test_js_automatic_cloud_prepare_without_context_and_silent_gates(self):
        path = (HELPERS / "agent-bridge-startup.mjs").as_uri()
        reply = self._sample_prepare_reply("opencode", "oc-auto-1")
        program = f"""
import {{ bridgeAutomaticSessionHint, createBridgeStartupHint }} from {json.dumps(path)};
const readyReply = {json.dumps(reply)};
const calls = [];
const fakeRun = (_cmd, args) => {{
  calls.push(args);
  return JSON.stringify(readyReply);
}};
const ready = bridgeAutomaticSessionHint('opencode', 'oc-auto-1', {{ NMEM_CLI_PATH: process.execPath }}, fakeRun);
const local = bridgeAutomaticSessionHint('opencode', 'oc-local', {{ NMEM_CLI_PATH: process.execPath }}, () => JSON.stringify({{
  schema_version: 1, backend: 'local', state: 'skipped_local_backend', delivery_ready: null,
}}));
const disabled = bridgeAutomaticSessionHint('opencode', 'oc-ext', {{ NMEM_CLI_PATH: process.execPath }}, () => {{
  const err = new Error('exit 1');
  err.status = 1;
  err.stdout = JSON.stringify({{ error_code: 'feature_disabled', http_status: 403 }});
  throw err;
}});
const optOut = bridgeAutomaticSessionHint('opencode', 'oc-off', {{ NMEM_CLI_PATH: process.execPath, NMEM_BRIDGE_SESSION_MAILBOX: '0' }}, fakeRun);
const timeout = bridgeAutomaticSessionHint('cursor', 'cur-timeout', {{ NMEM_CLI_PATH: process.execPath }}, () => {{
  const err = new Error('ETIMEDOUT');
  err.code = 'ETIMEDOUT';
  throw err;
}});
process.stdout.write(JSON.stringify({{ calls, ready, local, disabled, optOut, timeout }}));
"""
        data = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", program], text=True))
        self.assertEqual(
            data["calls"],
            [["--json", "bridge", "session", "--host=opencode", "--session-id=oc-auto-1", "prepare", "--cloud-only"]],
        )
        self.assertIn("## Nowledge Bridge automatic session", data["ready"])
        obs = json.loads(data["ready"].split("\n\n")[1])
        self.assertTrue(obs["delivery_ready"])
        self.assertEqual(obs["contact"], "nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc")
        self.assertNotIn("private-secret", data["ready"])
        self.assertEqual(data["local"], "")
        self.assertEqual(data["disabled"], "")
        self.assertEqual(data["optOut"], "")
        timeout_obs = json.loads(data["timeout"].split("\n\n")[1])
        self.assertEqual(timeout_obs["phase"], "prepare")
        self.assertEqual(timeout_obs["reason"], "prepare_timeout")
        self.assertEqual(
            timeout_obs["prepare_args"],
            ["--json", "bridge", "session", "--host=cursor", "--session-id=cur-timeout", "prepare"],
        )

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_codebuddy_cursor_droid_session_start_auto_prepare_without_context(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "nmem"
            cli.write_text(
                "#!/bin/sh\n"
                "host=''\n"
                "sid=''\n"
                "for arg in \"$@\"; do\n"
                "  case \"$arg\" in\n"
                "    --host=*) host=\"${arg#--host=}\" ;;\n"
                "    --session-id=*) sid=\"${arg#--session-id=}\" ;;\n"
                "  esac\n"
                "done\n"
                "if [ \"$BRIDGE_FAKE_MODE\" = 'disabled' ]; then\n"
                "  printf '{\"error_code\":\"feature_disabled\",\"http_status\":403}'\n"
                "  exit 1\n"
                "fi\n"
                "printf '{\"schema_version\":1,\"state\":\"prepared\",\"host\":\"%s\",\"native_session_id\":\"%s\",\"context\":\"bridge-auto-1\",\"selection\":{\"scope\":{\"store_id\":\"s1\",\"store_incarnation\":\"i1\",\"workspace_id\":null,\"space_id\":\"dev-team\"},\"address\":{\"agent_id\":\"role-1\",\"identity_birth\":\"b1\",\"custodian_id\":\"c1\",\"attachment_id\":\"a1\",\"attachment_generation\":1}},\"resumed\":false,\"delivery_ready\":true,\"contact\":\"nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc\",\"receiving_capability\":{\"protocol_version\":2,\"receive_mode\":\"auto\",\"recovery_owner\":\"server\"},\"registration\":{\"address\":{\"schema_version\":2,\"scope\":{\"store_id\":\"s1\",\"store_incarnation\":\"i1\",\"workspace_id\":null,\"space_id\":\"dev-team\"},\"agent\":{\"agent_id\":\"role-1\",\"identity_birth\":\"b1\",\"custodian_id\":\"c1\",\"attachment_id\":\"a1\",\"attachment_generation\":1},\"session_id\":\"s\",\"registration_id\":\"r\",\"mailbox_id\":\"019b2334-5678-7123-8123-123456789abc\",\"binding_generation\":1},\"state\":\"active\",\"closed_at\":null,\"registered_at\":1,\"observed_at\":2,\"lease_expires_at\":3},\"backend\":\"cloud\"}' \"$host\" \"$sid\"\n",
                encoding="utf-8",
            )
            cli.chmod(0o700)
            base_env = {
                "PATH": os.environ.get("PATH", ""),
                "HOME": directory,
                "USERPROFILE": directory,
                "NMEM_CLI_PATH": str(cli),
            }

            # CodeBuddy
            cb = json.loads(subprocess.check_output(
                [sys.executable, str(ROOT / "nowledge-mem-codebuddy-plugin/hooks/bridge-host-hook.py"), "codebuddy"],
                env=base_env,
                text=True,
                input=json.dumps({"hook_event_name": "SessionStart", "session_id": "cb-auto-1"}),
            ))
            self.assertIn("Bridge is prepared", cb["hookSpecificOutput"]["additionalContext"])
            self.assertIn("nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc", cb["hookSpecificOutput"]["additionalContext"])
            cb_disabled = json.loads(subprocess.check_output(
                [sys.executable, str(ROOT / "nowledge-mem-codebuddy-plugin/hooks/bridge-host-hook.py"), "codebuddy"],
                env={**base_env, "BRIDGE_FAKE_MODE": "disabled"},
                text=True,
                input=json.dumps({"hook_event_name": "SessionStart", "session_id": "cb-auto-2"}),
            ))
            self.assertEqual(cb_disabled, {})

            if shutil.which("node"):
                # Cursor
                cur = json.loads(subprocess.check_output(
                    ["node", str(ROOT / "nowledge-mem-cursor-plugin/hooks/bridge-notice.mjs")],
                    env=base_env,
                    text=True,
                    input=json.dumps({"hook_event_name": "sessionStart", "conversation_id": "cur-auto-1"}),
                ))
                self.assertIn("Bridge is prepared", cur["additional_context"])
                self.assertIn('"host":"cursor"', cur["additional_context"])
                cur_disabled = json.loads(subprocess.check_output(
                    ["node", str(ROOT / "nowledge-mem-cursor-plugin/hooks/bridge-notice.mjs")],
                    env={**base_env, "BRIDGE_FAKE_MODE": "disabled"},
                    text=True,
                    input=json.dumps({"hook_event_name": "sessionStart", "conversation_id": "cur-auto-2"}),
                ))
                self.assertEqual(cur_disabled, {})

                # Droid
                dr = json.loads(subprocess.check_output(
                    ["node", str(ROOT / "nowledge-mem-droid-plugin/hooks/bridge-notice.mjs")],
                    env=base_env,
                    text=True,
                    input=json.dumps({"hook_event_name": "SessionStart", "session_id": "dr-auto-1"}),
                ))
                self.assertIn("Bridge is prepared", dr["hookSpecificOutput"]["additionalContext"])
                self.assertIn('"host":"droid"', dr["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
