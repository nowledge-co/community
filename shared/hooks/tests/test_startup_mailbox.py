"""Cross-host startup memory and optional session registration contracts."""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]


class StartupMailboxTests(unittest.TestCase):
    def test_host_correlation_rejects_ambiguous_or_malformed_identity_data(self):
        spec = importlib.util.spec_from_file_location("host_correlation_test", ROOT / "shared/hooks/nmem_startup.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        valid = {"hook_event_name":"SessionStart", "source":"startup", "session_id":"actual-session"}
        changes = [{"sessionId":"different-session"}, {"session_id":""}, {"session_id":"bad\0id"},
                   {"session_id":"x" * 1025}, {"session_id":False}, {"session_id":"\ud800"},
                   {"source":[]}, {"source":"unknown"}, {"hook_event_name":"SubagentStart"},
                   {"hook_event_name":"UserPromptSubmit"}]
        for host in ("codex", "claude-code"):
            for change in changes:
                with self.subTest(host=host, change=repr(change)):
                    self.assertEqual(helper.render_host_session_context(valid | change, host), "")
            data = valid | {"session_id":"-actual$(never-run)", "proof":"private-secret"}
            rendered = helper.render_host_session_context(data,host)
            value = json.loads(rendered.split("\n\n")[1])
            self.assertEqual(value["host_args"][-1], "--session-id=-actual$(never-run)")
            self.assertNotIn("private-secret", rendered)

    def test_default_startup_exposes_host_correlation_without_enabling_a_mailbox(self):
        for host in ("codex", "claude-code"):
            sources = ("startup", "resume", "compact", "clear", "fork")
            for source in sources:
                for named in (True, False):
                    with self.subTest(host=host, source=source, named=named):
                        package = "nowledge-mem-codex-plugin" if host == "codex" else "nowledge-mem-claude-code-plugin"
                        hooks = json.loads((ROOT / package / "hooks/hooks.json").read_text())
                        self.assertTrue(any(re.search(group.get("matcher", ".*"), source)
                                            for group in hooks["hooks"]["SessionStart"]),
                                        "the host must actually admit this lifecycle source")
                        context, calls = self.invoke(host, native=False, named=named, source=source)
                        self.assertIn("independent working memory", context)
                        section = context.split("## Nowledge Bridge host session\n\n", 1)[1]
                        observation = json.loads(section.split("\n\n", 1)[0])
                        self.assertEqual(observation, {"host":host,"native_session_id":"exact-native",
                            "host_args":[f"--host={host}","--session-id=exact-native"]})
                        self.assertFalse(any("probe" in args or "session-bootstrap" in args
                                             or "prepare" in args or "claim" in args for args in calls))

    def test_native_bridge_skill_survives_standalone_codex_and_claude_packaging(self):
        registry = json.loads((ROOT / "integrations.json").read_text(encoding="utf-8"))
        for identity, directory, manifest_path in [
            ("codex-cli", "nowledge-mem-codex-plugin", ".codex-plugin/plugin.json"),
            ("claude-code", "nowledge-mem-claude-code-plugin", ".claude-plugin/plugin.json"),
        ]:
            with self.subTest(host=identity), tempfile.TemporaryDirectory() as temporary:
                installed = Path(temporary) / "package"
                shutil.copytree(ROOT / directory, installed, symlinks=True)
                manifest = json.loads((installed / manifest_path).read_text(encoding="utf-8"))
                integration = next(item for item in registry["integrations"] if item["id"] == identity)
                if identity == "codex-cli":
                    self.assertEqual(integration["version"], "0.1.79")
                    self.assertEqual(integration["followWorkspaceRelease"]["version"], manifest["version"])
                else:
                    self.assertEqual(integration["version"], manifest["version"])
                self.assertIn("bridge", integration["skills"])
                skill = installed / manifest.get("skills", "skills") / "bridge/SKILL.md"
                self.assertTrue(skill.is_file(), "the installed host needs the advertised skill")
                self.assertFalse(skill.is_symlink())
                references = re.findall(r"\[[^\]]+\]\((references/[^)]+)\)", skill.read_text(encoding="utf-8"))
                self.assertTrue(references)
                for target in references:
                    reference = skill.parent / target
                    self.assertTrue(reference.is_file())
                    self.assertFalse(reference.is_symlink())
                    reference.resolve().relative_to(installed.resolve())
                    content = reference.read_text(encoding="utf-8")
                    self.assertNotIn("/Users/", content)
                    self.assertNotIn("nowledge-co/mem/", content)

    def test_cloud_session_guidance_preserves_host_arguments_without_startup_effects(self):
        for host in ("codex", "claude-code"):
            for source in ("startup", "resume", "compact"):
                with self.subTest(host=host, source=source):
                    context, calls = self.invoke(host, source=source, original_kind="cloud-session")
                    self.assertIn("independent working memory", context)
                    section = context.split("## Nowledge Bridge original session\n\n", 1)[1]
                    observation = json.loads(section.split("\n\n", 1)[0])
                    self.assertEqual(observation["host"], host)
                    self.assertEqual(observation["native_session_id"], "exact-native")
                    self.assertEqual(observation["session_args"], [
                        "--agent-context=reviewer", "bridge", "session", f"--host={host}",
                        "--session-id=exact-native",
                    ])
                    self.assertNotIn("delivery_ready", observation)
                    self.assertFalse(any("session-bootstrap" in args or "prepare" in args
                                         or "claim" in args or "send" in args for args in calls))

    def test_automatic_startup_runs_after_working_memory_without_manual_context(self):
        for host in ("codex", "claude-code"):
            for source in ("startup", "resume", "compact"):
                for failure in ("ready", "timeout", "disabled"):
                    with self.subTest(host=host, source=source, failure=failure):
                        context, calls = self.invoke(host, named=False, native=False,
                            automatic=True, source=source, failure=failure)
                        self.assertIn("independent working memory", context)
                        automatic = [i for i,args in enumerate(calls) if args[:2] == ["bridge","session"]]
                        memory = [i for i,args in enumerate(calls) if args[:2] == ["wm","read"]]
                        self.assertTrue(automatic)
                        self.assertTrue(memory)
                        self.assertLess(memory[0], automatic[0])
                        command = calls[automatic[0]]
                        self.assertEqual(command, ["bridge","session",f"--host={host}",
                            "--session-id=exact-native","prepare","--cloud-only"])
                        self.assertNotIn(["status"], calls)
                        observation = json.loads(context.split("## Nowledge Bridge automatic session\n\n",1)[1].split("\n\n",1)[0])
                        self.assertEqual(observation["delivery_ready"], True if failure == "ready" else None)
                        if failure == "timeout":
                            self.assertEqual(observation["phase"], "prepare")
                            self.assertEqual(observation["reason"], "prepare_timeout")
                        self.assertNotIn("private-secret", context)
                        self.assertFalse(any(args[:2] in (["bridge","setup"],["agents","register"])
                                             for args in calls))

    def test_automatic_named_context_normalizes_optional_space_selector(self):
        for host in ("codex", "claude-code"):
            for space in (None, "", " \t ", "team-space", " \tteam-space\n"):
                for legacy in (None, "team-space"):
                    with self.subTest(host=host, space=space, legacy=legacy):
                        context, calls = self.invoke(
                            host, named=True, native=False, automatic=True,
                            explicit_space=space, legacy_space=legacy, failure="ready",
                            check_prepare_space_environment=True,
                        )
                        memory = ["wm", "read", "--space-id", "team-space"]
                        prepare = [
                            "--agent-context=reviewer", "bridge", "session",
                            f"--host={host}", "--session-id=exact-native", "prepare",
                            "--expected-context-revision=" + "a" * 64, "--cloud-only",
                        ]
                        self.assertIn("independent working memory", context)
                        self.assertEqual(calls.count(prepare), 1)
                        self.assertNotIn(["status"], calls)
                        self.assertLess(calls.index(memory), calls.index(prepare))
                        section = context.split("## Nowledge Bridge automatic session\n\n", 1)[1]
                        observation = json.loads(section.split("\n\n", 1)[0])
                        self.assertTrue(observation["delivery_ready"])
                        self.assertEqual(observation["name"], "reviewer")

    def test_automatic_named_context_preserves_matching_literal_space_id(self):
        for host in ("codex", "claude-code"):
            for space in (" team-space ", "", " \t "):
                with self.subTest(host=host, space=space):
                    def literal_space(selection):
                        selection["scope"]["space_id"] = space
                    context, calls = self.invoke(
                        host, named=True, native=False, automatic=True,
                        explicit_space=space, legacy_space=space, identity="Reviewer",
                        mutate=literal_space, check_prepare_space_environment=True,
                        failure="ready",
                    )
                    self.assertIn("independent working memory", context)
                    memory = ["wm", "read", "--space-id", space]
                    self.assertIn(memory, calls)
                    self.assertNotIn(["status"], calls)
                    prepare_indices = [i for i, args in enumerate(calls) if "prepare" in args]
                    self.assertEqual(len(prepare_indices), 1)
                    self.assertLess(calls.index(memory), prepare_indices[0])
                    legacy_context, legacy_calls = self.invoke(
                        host, named=True, native=True, explicit_space=space,
                        legacy_space=space, identity="Reviewer", mutate=literal_space,
                        original_kind="cloud-session", failure="ready",
                    )
                    self.assertIn("independent working memory", legacy_context)
                    self.assertIn(memory, legacy_calls)
                    self.assertTrue(any("probe" in args for args in legacy_calls))
                    self.assertFalse(any("session-bootstrap" in args for args in legacy_calls))
                    section = context.split("## Nowledge Bridge automatic session\n\n", 1)[1]
                    self.assertTrue(json.loads(section.split("\n\n", 1)[0])["delivery_ready"])

    def test_automatic_named_context_refuses_conflicting_space_selectors(self):
        cases = (
            {"explicit_space": "other-space"},
            {"explicit_space": " other-space "},
            {"legacy_space": "other-space"},
            {"legacy_space": ""},
            {"legacy_space": " team-space "},
            {"explicit_space": " team-space ", "legacy_space": "other-space"},
        )
        for host in ("codex", "claude-code"):
            for selectors in cases:
                with self.subTest(host=host, selectors=selectors):
                    context, calls = self.invoke(
                        host, named=True, native=False, automatic=True,
                        failure="ready", **selectors,
                    )
                    self.assertNotIn(["status"], calls)
                    self.assertFalse(any("prepare" in args for args in calls))
                    self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))
                    self.assertNotIn('"delivery_ready": true', context)

    def test_prepare_named_session(self):
        for host in ("codex", "claude-code"):
            for source in ("startup", "resume"):
                with self.subTest(host=host, source=source):
                    text, calls = self.invoke(host, prepare_named=True, failure="ready", source=source, backend="local")
                    self.assertIn("independent working memory", text)
                    self.assertEqual([a for a in calls if "prepare" in a], [[
                        "--agent-context=reviewer", "bridge", "session", "--host=" + host,
                        "--session-id=exact-native", "prepare", "--expected-context-revision=" + "a"*64]])
                    self.assertIn('"delivery_ready": true', text)
                    self.assertIn("does not subscribe", text)
                    self.assertNotIn("private-secret", text)
            text, calls = self.invoke(host, prepare_named=True, backend="local", failure="timeout")
            self.assertNotIn("prepare_args", text)
            self.assertIn("independent working memory", text)
            for options in ({"named": False}, {"conflict": True}, {"selection_available": False}, {"host_agent_id": "other"}):
                text, calls = self.invoke(host, prepare_named=True, backend="local", **options)
                self.assertFalse(any("prepare" in a for a in calls))
                self.assertNotIn('"delivery_ready": true', text)

    def test_automatic_backend_discovery_preserves_existing_local_mailbox(self):
        for legacy_cli in (False, True):
            for host in ("codex", "claude-code"):
                for backend in ("local", "cloud", None, {}, False, "remote"):
                    with self.subTest(legacy_cli=legacy_cli, host=host, backend=backend):
                        context, calls = self.invoke(host, named=backend == "local", native=False,
                            automatic=None, backend=backend, failure="ready", source="resume",
                            legacy_cloud_only=legacy_cli)
                        self.assertIn("independent working memory", context)
                        prepared = [args for args in calls if "prepare" in args and "--cloud-only" not in args] if legacy_cli else [args for args in calls if "prepare" in args]
                        if legacy_cli:
                            self.assertIn(["status"], calls)
                            self.assertEqual(bool(prepared), backend == "cloud")
                        else:
                            self.assertNotIn(["status"], calls)
                            self.assertEqual(len(prepared), 1)
                        if backend == "local":
                            self.assertNotIn("## Nowledge Bridge automatic session", context)
                            if host == "codex":
                                self.assertIn("Local mailbox observation", context)
                                self.assertIn("pre-completion", context)
                                self.assertIn(["--agent-context", "reviewer", "mailbox", "status"], calls)
                        elif backend == "cloud":
                            self.assertEqual(len(prepared), 1)
                            self.assertIn('"delivery_ready": true', context)

    def test_automatic_known_cloud_failure_never_uses_available_local_mailbox(self):
        for host in ("codex", "claude-code"):
            for failure in ("timeout", "malformed", "exception", "other_bad_arg"):
                with self.subTest(host=host, failure=failure):
                    context, calls = self.invoke(host, named=True, native=False,
                        automatic=None, backend="cloud", failure=failure, legacy_mailbox_ready=True)
                    self.assertIn("independent working memory", context)
                    self.assertNotIn(["status"], calls)
                    self.assertEqual(sum("prepare" in args for args in calls), 1)
                    self.assertFalse(any("mailbox" in args for args in calls))
                    self.assertNotIn("Local mailbox observation", context)
                    self.assertNotIn("pre-completion", context)
                    self.assertIn('"delivery_ready": null', context)
                    if failure == "timeout":
                        self.assertIn('"reason": "prepare_timeout"', context)
                        self.assertIn('"prepare_args":', context)
                    elif failure == "malformed":
                        self.assertIn('"reason": "invalid_prepare_response"', context)
                    elif failure == "other_bad_arg":
                        self.assertIn('"reason": "cli_command_failed"', context)

    def test_automatic_session_refuses_mismatched_or_unproven_readiness(self):
        spec=importlib.util.spec_from_file_location("automatic_bridge_test",ROOT/"shared/hooks/nmem_startup.py")
        helper=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        selection={"scope":{"store_id":"store","store_incarnation":"incarnation","workspace_id":None,"space_id":"team-space"},
            "address":{"agent_id":"ducter","identity_birth":"birth","custodian_id":"member","attachment_id":"attachment","attachment_generation":1}}
        address={"schema_version":2,"scope":selection["scope"],"agent":selection["address"],
            "session_id":"allocated","registration_id":"registration","mailbox_id":"mailbox","binding_generation":1}
        reply={"schema_version":1,"state":"prepared","host":"codex","native_session_id":"actual", "context":"auto-context",
            "selection":selection,"resumed":False,"delivery_ready":True,
            "receiving_capability":{"protocol_version":2,"receive_mode":"auto","recovery_owner":"server"},
            "registration":{"address":address,"state":"active","closed_at":None,"registered_at":1,"observed_at":2,"lease_expires_at":3},
            "proof":"private-secret"}
        payload={"hook_event_name":"SessionStart","source":"startup","session_id":"actual"}
        def observe(value):
            return helper.automatic_session_observation(payload,host="codex",find_nmem=lambda:"nmem",
                run_result=lambda _n,args,**kw:(0,{"backend":"cloud"}) if args == ["status"] else (0,value),validate_selection=helper.valid_selection)
        with mock.patch.dict(os.environ,{},clear=True):
            self.assertTrue(observe(reply)["delivery_ready"])
            self.assertNotIn("private-secret", helper.render_automatic_session_context(observe(reply)))
            for change in ({"host":"claude-code"},{"native_session_id":"other"},{"schema_version":True},
                           {"receiving_capability":None},{"delivery_ready":1},{"state":"active"},
                           {"selection":None},{"context":"bad context"},{"error_code":"cloud_bridge_setup_connection_revoked"}):
                with self.subTest(change=change):
                    self.assertFalse(observe(reply | change)["delivery_ready"])
            with mock.patch.dict(os.environ,{"NMEM_AGENT_ID":"other"}):
                self.assertFalse(observe(reply)["delivery_ready"])
            with mock.patch.dict(os.environ,{"NMEM_BRIDGE_SESSION_MAILBOX":"0"}):
                self.assertFalse(observe(reply)["delivery_ready"])

    def test_registration_refusal_keeps_safe_evidence_for_the_actual_window(self):
        spec = importlib.util.spec_from_file_location("startup_refusal", ROOT / "shared/hooks/nmem_startup.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        correlation = "12345678-1234-1234-1234-123456789abc"
        with mock.patch.dict(os.environ, {}, clear=True):
            for host in ("claude-code", "codex"):
                for request_id in (correlation, "private-secret"):
                    def run(_cli, args, **kwargs):
                        if args == ["status"]:
                            return 0, {"backend": "cloud"}
                        return 1, {"error_code": "cloud_session_registration_unavailable", "http_status": 403,
                                   "request_id": request_id, "inspect_args": ["private-secret"]}
                    result = helper.automatic_session_observation({"source": "resume", "session_id": "actual"},
                        host=host, find_nmem=lambda: "nmem", run_result=run, validate_selection=helper.valid_selection)
                    self.assertEqual(result["inspect_args"], ["--json", "bridge", "session",
                                     f"--host={host}", "--session-id=actual", "status"])
                    rendered = helper.render_automatic_session_context(result)
                    self.assertEqual(correlation in rendered, request_id == correlation)
                    self.assertNotIn("private-secret", rendered)
                    self.assertFalse(result["delivery_ready"])

    def test_automatic_restored_context_requires_complete_approved_alias_projection(self):
        spec = importlib.util.spec_from_file_location("automatic_alias_projection", ROOT / "shared/hooks/nmem_startup.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        selection = {"scope": {"store_id": "store", "store_incarnation": "incarnation", "workspace_id": None, "space_id": "team-space"},
                     "address": {"agent_id": "ducter", "identity_birth": "birth", "custodian_id": "member", "attachment_id": "attachment", "attachment_generation": 1}}
        expected = {"name": "approved-alias", "configured": True, "selection": selection, "revision": "a" * 64}
        address = {"schema_version": 2, "scope": selection["scope"], "agent": selection["address"], "session_id": "private-run",
                   "registration_id": "registration", "mailbox_id": "mailbox", "binding_generation": 1}
        reply = {"schema_version": 1, "state": "prepared", "host": "codex", "native_session_id": "actual",
                 "context": "bridge-original", "selection": selection, "approved_context": expected,
                 "resumed": True, "delivery_ready": True,
                 "receiving_capability": {"protocol_version": 2, "receive_mode": "auto", "recovery_owner": "server"},
                 "registration": {"address": address, "state": "active", "closed_at": None, "registered_at": 1, "observed_at": 2, "lease_expires_at": 3}}
        payload = {"hook_event_name": "SessionStart", "source": "resume", "session_id": "actual"}
        def observe(value):
            return helper.automatic_session_observation(payload, host="codex", find_nmem=lambda: "nmem",
                run_result=lambda _n,args,**kw:(0,{"backend":"cloud"}) if args == ["status"] else (0,value), validate_selection=helper.valid_selection, expected_context=expected)
        with mock.patch.dict(os.environ, {"NMEM_AGENT_CONTEXT": "approved-alias"}, clear=True):
            result = observe(reply)
            self.assertTrue(result["delivery_ready"])
            self.assertEqual(result["session_args"][0], "--agent-context=bridge-original")
            for mutation in (None, expected | {"revision": "b" * 64}, expected | {"configured": False},
                             expected | {"name": "other"}, expected | {"selection": None}):
                self.assertFalse(observe(reply | {"approved_context": mutation})["delivery_ready"])

    def test_automatic_named_context_pins_revision_before_effects(self):
        spec=importlib.util.spec_from_file_location("automatic_context_pin",ROOT/"shared/hooks/nmem_startup.py")
        helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
        selection={"scope":{"store_id":"store","store_incarnation":"incarnation","workspace_id":None,"space_id":"team-space"},
            "address":{"agent_id":"ducter","identity_birth":"birth","custodian_id":"member","attachment_id":"attachment","attachment_generation":1}}
        expected={"name":"ducter-context","configured":True,"selection":selection,"revision":"a"*64}
        payload={"hook_event_name":"SessionStart","source":"startup","session_id":"actual"}
        calls=[]
        def prepare(nmem,args,**kwargs):
            calls.append(args)
            if args == ["status"]:
                return 0,{"backend":"cloud"}
            return 1,{"error_code":"cloud_bridge_setup_unavailable"}
        with mock.patch.dict(os.environ,{"NMEM_AGENT_CONTEXT":"ducter-context","NMEM_AGENT_ID":"ducter"},clear=True):
            helper.automatic_session_observation(payload,host="codex",find_nmem=lambda:"nmem",run_result=prepare,
                validate_selection=helper.valid_selection,expected_context=expected)
            self.assertEqual(calls,[["--agent-context=ducter-context","bridge","session","--host=codex",
                "--session-id=actual","prepare","--expected-context-revision="+"a"*64,"--cloud-only"]])
            calls.clear()
            for change in ({"revision":None},{"revision":"old"},{"configured":False},{"selection":None}):
                helper.automatic_session_observation(payload,host="codex",find_nmem=lambda:"nmem",run_result=prepare,
                    validate_selection=helper.valid_selection,expected_context=expected|change)
                self.assertEqual(calls,[])
            with mock.patch.dict(os.environ,{"NMEM_AGENT_ID":"another-role"}):
                helper.automatic_session_observation(payload,host="codex",find_nmem=lambda:"nmem",run_result=prepare,
                    validate_selection=helper.valid_selection,expected_context=expected)
                self.assertEqual(calls,[])

    def test_automatic_feature_disabled_stays_silent_without_explicit_context(self):
        spec = importlib.util.spec_from_file_location("automatic_feature_disabled", ROOT / "shared/hooks/nmem_startup.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        payload = {"hook_event_name": "SessionStart", "source": "startup", "session_id": "actual"}

        def run(_cli, args, **kwargs):
            if args == ["status"]:
                return 0, {"backend": "cloud"}
            return 1, {"error_code": "feature_disabled", "http_status": 403}

        with mock.patch.dict(os.environ, {}, clear=True):
            for host in ("codex", "claude-code"):
                obs = helper.automatic_session_observation(
                    payload, host=host, find_nmem=lambda: "nmem", run_result=run, validate_selection=helper.valid_selection
                )
                self.assertEqual(obs["error_code"], "feature_disabled")
                self.assertEqual(helper.render_automatic_session_context(obs), "")
            obs_named = {
                "state": "unverified",
                "name": "approved-role",
                "error_code": "feature_disabled",
                "http_status": 403,
                "reason": "cli_command_failed",
                "delivery_ready": None,
            }
            rendered = helper.render_automatic_session_context(obs_named)
            self.assertIn("feature_disabled", rendered)
            self.assertIn("approved-role", rendered)

    def invoke(
        self, host, *, named=True, failure="disabled", source="startup",
        conflict=False, native=True, mutate=None, switch=False, identity=None,
        explicit_space=None, legacy_space=None, host_agent_id=None, mailbox_opt_in=False,
        check_prepare_space_environment=False,
        event="SessionStart", pending_reference=None,
        original_kind=None, pending=True, memory_available=True, cli_available=True,
        selection_available=True, agent_type="researcher", bundle_mode="old_cli", automatic=False, backend="cloud", legacy_mailbox_ready=False, legacy_cloud_only=False, prepare_named=False,
        default_space="team-space",
    ):
        folder = ROOT / ("nowledge-mem-codex-plugin/hooks" if host == "codex" else "nowledge-mem-claude-code-plugin/scripts")
        script = folder / ("nmem-context.py" if host == "codex" else "nmem-hook-context.py")
        selection = {"scope": {"store_id": "store", "store_incarnation": "incarnation", "workspace_id": None, "space_id": "team-space"},
                     "address": {"agent_id": "reviewer", "identity_birth": "birth", "custodian_id": "owner", "attachment_id": "attachment", "attachment_generation": 1}}
        if mutate:
            mutate(selection)
        calls = []
        shows = 0
        def run(argv, **kwargs):
            nonlocal shows
            args = argv[2:]
            calls.append(args)
            bridge_args = args[1:] if args and args[0].startswith("--agent-context=") else args
            if args == ["status"]:
                reply = {"backend":backend}
            elif args[:1] == ["context"]:
                if bundle_mode == "old_cli":
                    return subprocess.CompletedProcess(argv, 2, "", "error: unexpected argument '--no-ensure'")
                if bundle_mode == "unavailable":
                    return subprocess.CompletedProcess(argv, 1, '{"error":"service_unavailable"}', "")
                requested_agent = args[args.index("--agent-id") + 1]
                requested_space = args[args.index("--space-id") + 1] if "--space-id" in args else ""
                # Without a Space, Local resolves Default. Cloud may name none.
                requested_space = requested_space or (None if bundle_mode == "workspace_stored" else "default")
                if bundle_mode == "derived":
                    reply = {"agent_profile": {"agent_id": requested_agent, "source": "derived:default"},
                             "active_space": {"primary_space_id": requested_space}, "rendered_markdown": "must not leak"}
                elif bundle_mode == "workspace_stored":
                    reply = {"agent_profile": {"agent_id": requested_agent, "source": "workspace-settings:agentProfiles"},
                             "active_space": {"primary_space_id": requested_space}, "rendered_markdown": "profile briefing"}
                elif bundle_mode == "wrong_agent":
                    reply = {"agent_profile": {"agent_id": "other-agent", "source": "app-settings:agentProfiles"},
                             "active_space": {"primary_space_id": requested_space}, "rendered_markdown": "must not leak"}
                elif bundle_mode == "mismatch":
                    reply = {"agent_profile": {"agent_id": requested_agent, "source": "app-settings:agentProfiles"},
                             "active_space": {"primary_space_id": "other-space"}, "rendered_markdown": "must not leak"}
                elif bundle_mode in {"unknown_source", "malformed_source"}:
                    reply = {"agent_profile": {"agent_id": requested_agent, "source": {} if bundle_mode == "malformed_source" else "unverified-source"},
                             "active_space": {"primary_space_id": requested_space}, "rendered_markdown": "must not leak"}
                else:
                    reply = {"agent_profile": {"agent_id": requested_agent, "source": "app-settings:agentProfiles"},
                             "active_space": {"primary_space_id": requested_space}, "rendered_markdown": "profile briefing"}
            elif args[:3] == ["agents", "context", "show"]:
                if not selection_available:
                    return subprocess.CompletedProcess(argv, 1, '{}', "")
                shows += 1
                current = json.loads(json.dumps(selection))
                if switch and shows > 1:
                    current["scope"]["space_id"] = "other-space"
                reply = {"name": "reviewer", "configured": True, "selection": current, "revision":"a" * 64}
            elif bridge_args[:2] == ["bridge", "session"]:
                if legacy_cloud_only and "--cloud-only" in args:
                    return subprocess.CompletedProcess(
                        argv,
                        2,
                        json.dumps({
                            "error": "bad_arguments",
                            "invalid_arg": "--cloud-only",
                            "message": "error: unexpected argument '--cloud-only' found",
                        }),
                        "",
                    )
                if failure == "other_bad_arg":
                    return subprocess.CompletedProcess(
                        argv,
                        2,
                        json.dumps({
                            "error": "bad_arguments",
                            "invalid_arg": "--host",
                            "message": "error: invalid value for '--host'",
                        }),
                        "",
                    )
                if "--cloud-only" in args and backend == "local":
                    return subprocess.CompletedProcess(argv, 0, json.dumps({
                        "schema_version": 1, "backend": "local", "state": "skipped_local_backend",
                        "delivery_ready": None, "coverage": "this_session",
                    }), "")
                if "--cloud-only" in args and backend != "cloud":
                    return subprocess.CompletedProcess(argv, 1, json.dumps({
                        "success": False, "diagnostic": {
                            "operation": "native_prepare", "phase": "backend_verification", "error_kind": "unclassified",
                        },
                    }), "")
                if check_prepare_space_environment:
                    child_env = kwargs.get("env") or os.environ
                    expected = (explicit_space if explicit_space == selection["scope"]["space_id"]
                                else (explicit_space or "").strip() or None)
                    self.assertEqual(child_env.get("NMEM_SPACE"), expected)
                    self.assertEqual(child_env.get("NMEM_SPACE_ID"), legacy_space)
                    self.assertEqual(os.environ.get("NMEM_SPACE"), explicit_space)
                    self.assertEqual(child_env.get("NMEM_AGENT_CONTEXT"), "reviewer")
                    raw_selector = child_env.get("NMEM_SPACE", child_env.get("NMEM_SPACE_ID"))
                    self.assertIn(raw_selector, (None, selection["scope"]["space_id"]))
                if failure == "exception":
                    raise RuntimeError("synthetic CLI adapter exception")
                if failure == "malformed":
                    return subprocess.CompletedProcess(argv, 0, "not-json", "")
                if failure == "timeout":
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                if failure != "ready":
                    return subprocess.CompletedProcess(argv, 1, json.dumps({"http_status":503,
                        "error_code":"cloud_bridge_setup_unavailable","detail":"private-secret"}), "private-secret")
                reply = {"schema_version":1,"backend":backend,"state":"prepared","host":host,"native_session_id":"exact-native",
                    "context":"reviewer" if named else "automatic-reviewer","selection":selection,"resumed":source=="resume","delivery_ready":True,
                    "receiving_capability":{"protocol_version":2,"receive_mode":"auto","recovery_owner":"server"},
                    "registration":{"address":{"schema_version":2,"scope":selection["scope"],"agent":selection["address"],
                        "session_id":"allocated","registration_id":"registration","mailbox_id":"mailbox","binding_generation":1},
                        "state":"active","registered_at":1,"observed_at":2,"lease_expires_at":3,"closed_at":None},
                    "proof":"private-secret"}
            elif "session-bootstrap" in args:
                if failure == "timeout":
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                if failure != "ready":
                    return subprocess.CompletedProcess(argv, 1, json.dumps({"http_status": 503, "error_code": "mailbox_delivery_unavailable", "detail": "private-secret"}), "private-secret")
                reply = {"state": "active", "context": "reviewer", "resumed": source == "resume", "delivery_ready": True,
                         "receiving_capability": {"protocol_version": 2, "receive_mode": "auto", "recovery_owner": "server"},
                         "registration": {"address": {"schema_version": 2, "scope": selection["scope"], "agent": selection["address"], "session_id": "opaque", "registration_id": "registration", "mailbox_id": "mailbox", "binding_generation": 1},
                                          "state": "active", "registered_at": 10, "observed_at": 11, "lease_expires_at": 20, "closed_at": None}}
            elif "probe" in args:
                if original_kind == "unavailable":
                    return subprocess.CompletedProcess(argv, 1, '{}', "")
                reply = {"schema_version": 1, "host": host, "session_id": "exact-native", "context": "reviewer", "mailbox_kind": original_kind or ("cloud-session" if source in {"resume", "compact"} else "local-session")}
            elif args[:2] == ["agents", "show"]:
                if args[2:] in (["reviewer"], ["review-er"]):
                    reply = {"id": args[2], "defaultSpaceId": default_space}
                    if host_agent_id:
                        reply["hostAgentId"] = host_agent_id
                else:
                    return subprocess.CompletedProcess(argv, 1, '{}', "")
            elif "mailbox" in args:
                if (backend == "local" or legacy_mailbox_ready) and args == ["--agent-context", "reviewer", "mailbox", "status"]:
                    reply = {"name":"reviewer","configured":True,"validation":"live","state":"usable","selection":selection}
                else:
                    return subprocess.CompletedProcess(argv, 1, '{"error_code":"mailbox_delivery_unavailable"}', "")
            elif args[:2] == ["wm", "read"]:
                if not memory_available:
                    return subprocess.CompletedProcess(argv, 1, '{}', "")
                reply = {"exists": True, "content": "independent working memory"}
            else:
                return subprocess.CompletedProcess(argv, 1, '{}', "")
            return subprocess.CompletedProcess(argv, 0, json.dumps(reply), "")
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            (Path(directory) / "memory.md").write_text("legacy Default briefing", encoding="utf-8")
            env = {"CODEX_HOME": directory, "NMEM_BRIDGE_SESSION_MAILBOX": "auto" if automatic else ("1" if native or mailbox_opt_in else "0"), "NMEM_AI_NOW_HOME": directory}
            if prepare_named:
                env["NMEM_BRIDGE_SESSION_MAILBOX"] = "prepare"
            elif automatic is None:
                env.pop("NMEM_BRIDGE_SESSION_MAILBOX")
            if named:
                env["NMEM_AGENT_CONTEXT"] = "reviewer"
            if identity:
                env["NMEM_AGENT_ID"] = identity
            if explicit_space is not None:
                env["NMEM_SPACE"] = explicit_space
            if legacy_space is not None:
                env["NMEM_SPACE_ID"] = legacy_space
            if host_agent_id:
                env["NMEM_HOST_AGENT_ID"] = host_agent_id
            if conflict:
                env["NMEM_SPACE"] = "different-space"
            stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
            stack.enter_context(mock.patch.object(sys, "path", [str(folder), *sys.path]))
            spec = importlib.util.spec_from_file_location("startup_" + host, script)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            stack.enter_context(mock.patch.object(module.subprocess, "run", side_effect=run))
            stack.enter_context(mock.patch.object(module, "_nmem_command" if host == "codex" else "find_nmem", return_value="/pinned/nmem" if cli_available else None))
            payload = {"hook_event_name": event, "source": source, "session_id": "exact-native", "agent_type": agent_type}
            stack.enter_context(mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))))
            output = stack.enter_context(mock.patch.object(sys, "stdout", io.StringIO()))
            if host == "codex":
                stack.enter_context(mock.patch.object(module, "_resume_context", return_value=("", False)))
                if event == "SubagentStart":
                    stack.enter_context(mock.patch.object(module, "_pending_startup", return_value=(pending, "")))
                    stack.enter_context(mock.patch.object(module, "_read_pending", return_value=("present", {"context_reference": pending_reference, "context_name": "reviewer", "space_id": "team-space"})))
                self.assertEqual(module.main(payload), 0)
            else:
                self.assertEqual(module.main(), 0)
            response = json.loads(output.getvalue())["hookSpecificOutput"]["additionalContext"]
        return response, calls

    def test_mailbox_failure_keeps_exact_space_working_memory(self):
        for host in ("codex", "claude-code"):
            for failure in ("disabled", "timeout", "refused"):
                for source in ("startup", "resume", "compact"):
                    with self.subTest(host=host, failure=failure, source=source):
                        context, calls = self.invoke(host, failure=failure, source=source)
                        self.assertIn("independent working memory", context)
                        self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
                        self.assertFalse(any(args[0] == "context" for args in calls))
                        self.assertNotIn("private-secret", context)
                        self.assertNotIn("Backend session messaging is ready", context)
                        memory_index = calls.index(["wm", "read", "--space-id", "team-space"])
                        self.assertTrue(all(i > memory_index for i, args in enumerate(calls) if "session-bootstrap" in args))

    def test_legacy_mailbox_failure_still_injects_memory(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host):
                context, calls = self.invoke(host, native=False)
                self.assertIn("independent working memory", context)
                self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
                self.assertFalse(any(args[0] == "context" or "session-bootstrap" in args for args in calls))

    def test_malformed_selection_never_falls_back_or_registers(self):
        mutations = [("scope", "store_id", None), ("scope", "space_id", "bad\0id"),
                     ("scope", "space_id", "\ud800"), ("scope", "space_id", {}),
                     ("address", "identity_birth", None),
                     *[("address", "attachment_generation", value) for value in (True, 0, -1, 1.5, 1 << 53)]]
        for host in ("codex", "claude-code"):
            for part, key, value in mutations:
                with self.subTest(host=host, part=part, key=key, value=repr(value)):
                    def mutate(selection):
                        if value is None:
                            del selection[part][key]
                        else:
                            selection[part][key] = value
                    context, calls = self.invoke(host, mutate=mutate)
                    self.assertNotIn("independent working memory", context)
                    self.assertNotIn("Backend session messaging is ready", context)
                    self.assertFalse(any(args[:2] == ["wm", "read"] or "session-bootstrap" in args or args[0] == "context" for args in calls))

    def test_context_switch_after_memory_cannot_register_another_lane(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host):
                context, calls = self.invoke(host, failure="ready", switch=True)
                self.assertIn("independent working memory", context)
                self.assertNotIn("Backend session messaging is ready", context)
                self.assertIn("selection_changed", context)
                self.assertFalse(any("session-bootstrap" in args for args in calls))

    def test_resume_preserves_existing_cloud_transport_without_bootstrap(self):
        for host in ("codex", "claude-code"):
            for source in ("startup", "clear", "resume", "compact"):
                with self.subTest(host=host, source=source):
                    context, calls = self.invoke(host, source=source, original_kind="cloud-session")
                    self.assertIn("independent working memory", context)
                    self.assertIn("original_session_preserved", context)
                    self.assertFalse(any("session-bootstrap" in args or "cloud-session-bootstrap" in args for args in calls))
                    self.assertIn(["--agent-context", "reviewer", "mailbox", "probe", "--host", host, "--session-id", "exact-native", "--native-session"], calls)

    def test_explicit_identity_without_mailbox_never_ensures_a_profile(self):
        for host in ("codex", "claude-code"):
            for space in (None, "team-space"):
                with self.subTest(host=host, space=space):
                    context, calls = self.invoke(host, named=False, native=False, identity="not-created", explicit_space=space)
                    self.assertFalse(any(args[0] == "context" or "enroll" in args or "session-bootstrap" in args for args in calls))
                    if space:
                        self.assertIn("independent working memory", context)
                        self.assertEqual(calls, [["wm", "read", "--space", space]])
                    else:
                        self.assertNotIn("independent working memory", context)
                        self.assertEqual(calls, [["agents", "show", "not-created"]])

    def test_ordinary_identity_context_bundle_reads_verified_local_and_cloud_profiles(self):
        for host in ("codex", "claude-code"):
            for bundle_mode in ("stored", "workspace_stored"):
                with self.subTest(host=host, source=bundle_mode):
                    context, calls = self.invoke(host, named=False, native=False, identity="reviewer", bundle_mode=bundle_mode)
                    self.assertIn("profile briefing", context)
                    section = context.split("## Nowledge Bridge host session\n\n", 1)[1]
                    observation = json.loads(section.split("\n\n", 1)[0])
                    self.assertEqual(observation["host_args"], [f"--host={host}", "--session-id=exact-native"])
                    bundle = next(args for args in calls if args[:1] == ["context"])
                    self.assertEqual(bundle, ["context", "--agent-id", "reviewer", "--space-id", "team-space", "--no-ensure", "--source-app", "codex" if host == "codex" else "claude-code"])
                    self.assertEqual(calls, [["agents", "show", "reviewer"], bundle])

    def test_ordinary_identity_uses_native_canonical_profile_id(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host):
                context, calls = self.invoke(host, named=False, native=False, identity="  ReView er  ", bundle_mode="stored")
                self.assertIn("profile briefing", context)
                self.assertIn(["agents", "show", "review-er"], calls)
                self.assertIn(["context", "--agent-id", "review-er", "--space-id", "team-space",
                               "--no-ensure", "--source-app", "codex" if host == "codex" else "claude-code"], calls)

    def test_ordinary_identity_rejects_unproven_successful_bundles(self):
        for host in ("codex", "claude-code"):
            for bad_bundle in ("derived", "mismatch", "wrong_agent", "unknown_source", "malformed_source"):
                with self.subTest(host=host, bundle=bad_bundle):
                    context, calls = self.invoke(host, named=False, native=False, identity="reviewer", bundle_mode=bad_bundle)
                    self.assertNotIn("## Current Nowledge context", context)
                    self.assertNotIn("must not leak", context)
                    self.assertNotIn("independent working memory", context)
                    self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))

    def test_identity_without_a_default_space_loads_the_server_selected_bundle(self):
        for host in ("codex", "claude-code"):
            for default_space in ("", None):
                for bundle_mode in ("stored", "workspace_stored"):
                    with self.subTest(host=host, default_space=default_space, source=bundle_mode):
                        context, calls = self.invoke(host, named=False, native=False, identity="reviewer",
                                                     default_space=default_space, bundle_mode=bundle_mode)
                        self.assertIn("profile briefing", context)
                        self.assertEqual(calls, [["agents", "show", "reviewer"],
                            ["context", "--agent-id", "reviewer", "--no-ensure", "--source-app", host]])

    def test_subagent_identity_without_a_default_space_loads_the_bundle(self):
        context, calls = self.invoke("codex", named=False, native=False, identity="reviewer", pending=False,
                                     event="SubagentStart", agent_type="planner", default_space="", bundle_mode="stored")
        self.assertIn("profile briefing", context)
        self.assertEqual(calls, [["agents", "show", "reviewer"],
            ["context", "--agent-id", "reviewer", "--no-ensure", "--source-app", "codex"]])

    def test_identity_without_a_default_space_never_guesses_one(self):
        for host in ("codex", "claude-code"):
            for bundle_mode in ("derived", "wrong_agent", "unknown_source", "malformed_source", "old_cli", "unavailable"):
                with self.subTest(host=host, bundle=bundle_mode):
                    context, calls = self.invoke(host, named=False, native=False, identity="reviewer",
                                                 default_space="", bundle_mode=bundle_mode)
                    self.assertNotIn("## Current Nowledge context", context)
                    self.assertNotIn("must not leak", context)
                    self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))

    def test_identity_context_fallbacks_preserve_mailbox_and_selector_compatibility(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host, bundle="old CLI fallback"):
                context, calls = self.invoke(host, named=False, native=False, identity="reviewer", bundle_mode="old_cli")
                self.assertIn("independent working memory", context)
                self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
                bundle_calls = [args for args in calls if args[:1] == ["context"]]
                self.assertEqual(len(bundle_calls), 1)
                self.assertIn("--no-ensure", bundle_calls[0])
                self.assertIn("--source-app", bundle_calls[0])
            with self.subTest(host=host, bundle="unavailable bundle keeps the verified Working Memory lane"):
                context, calls = self.invoke(host, named=False, native=False, identity="reviewer", bundle_mode="unavailable")
                self.assertIn("independent working memory", context)
                self.assertEqual(calls, [["agents", "show", "reviewer"],
                    ["context", "--agent-id", "reviewer", "--space-id", "team-space", "--no-ensure", "--source-app", host],
                    ["wm", "read", "--space-id", "team-space"]])
            with self.subTest(host=host, bundle="friendly Space selector preserves old Working Memory path"):
                _, calls = self.invoke(host, named=False, native=False, identity="reviewer",
                                       explicit_space="selected-space", bundle_mode="old_cli")
                self.assertIn(["wm", "read", "--space", "selected-space"], calls)
                self.assertFalse(any(args[:1] == ["context"] for args in calls))
            with self.subTest(host=host, bundle="legacy Space ID preserves old Working Memory path"):
                _, calls = self.invoke(host, named=False, native=False, identity="reviewer",
                                       legacy_space="legacy-space", bundle_mode="stored")
                self.assertIn(["wm", "read", "--space-id", "legacy-space"], calls)
                self.assertFalse(any(args[:1] == ["context"] for args in calls))
            with self.subTest(host=host, bundle="explicit mailbox opt-in keeps Working Memory only"):
                _, calls = self.invoke(host, named=False, native=False, mailbox_opt_in=True,
                                       identity="reviewer", bundle_mode="stored")
                self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
                self.assertFalse(any(args[:1] == ["context"] for args in calls))
            with self.subTest(host=host, bundle="host alias preserves existing Working Memory path"):
                _, calls = self.invoke(host, named=False, native=False, identity="reviewer",
                                       host_agent_id="host-1", bundle_mode="stored")
                self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
                self.assertFalse(any(args[:1] == ["context"] for args in calls))

    def test_selected_pending_subagent_memory_does_not_require_a_mailbox(self):
        context, calls = self.invoke("codex", native=False, event="SubagentStart")
        self.assertIn("independent working memory", context)
        self.assertIn(["wm", "read", "--space-id", "team-space"], calls)
        self.assertFalse(any("mailbox" in args for args in calls))
        context, calls = self.invoke("codex", native=False, event="SubagentStart", pending_reference={"original": "pending"})
        self.assertNotIn("independent working memory", context)
        self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))

    def test_named_subagent_without_pending_uses_only_exact_space_memory(self):
        for role in ("planner", "researcher"):
            for native in (False, True):
                with self.subTest(role=role, native=native):
                    context, calls = self.invoke(
                        "codex", event="SubagentStart", pending=False,
                        native=native, agent_type=role,
                    )
                    self.assertIn("independent working memory", context)
                    self.assertNotIn("legacy Default briefing", context)
                    self.assertEqual(calls, [
                        ["agents", "context", "show", "--name", "reviewer"],
                        ["wm", "read", "--space-id", "team-space"],
                    ])

    def test_named_subagent_without_pending_never_falls_back_on_failure(self):
        cases = [
            {"conflict": True},
            {"mutate": lambda selection: selection["scope"].pop("store_id")},
            {"selection_available": False},
            {"memory_available": False},
            {"cli_available": False},
        ]
        for case in cases:
            with self.subTest(case=case):
                context, calls = self.invoke(
                    "codex", event="SubagentStart", pending=False, native=False, **case,
                )
                self.assertNotIn("independent working memory", context)
                self.assertNotIn("legacy Default briefing", context)
                expected = [] if case.get("cli_available") is False else [
                    ["agents", "context", "show", "--name", "reviewer"],
                ]
                if case.get("memory_available") is False:
                    expected.append(["wm", "read", "--space-id", "team-space"])
                self.assertEqual(calls, expected)

    def test_unknown_original_never_authorizes_first_registration(self):
        for host in ("codex", "claude-code"):
            for source in ("startup", "clear", "resume", "compact"):
                with self.subTest(host=host, source=source):
                    context, calls = self.invoke(host, source=source, original_kind="unavailable")
                    self.assertIn("independent working memory", context)
                    self.assertIn("original_session_unverified", context)
                    self.assertFalse(any("session-bootstrap" in args for args in calls))

    def test_identity_resolution_and_memory_share_the_loader_deadline(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host), ExitStack() as stack:
                folder = ROOT / ("nowledge-mem-codex-plugin/hooks" if host == "codex" else "nowledge-mem-claude-code-plugin/scripts")
                script = folder / ("nmem-context.py" if host == "codex" else "nmem-hook-context.py")
                stack.enter_context(mock.patch.dict(os.environ, {"NMEM_AGENT_ID": "reviewer", "NMEM_BRIDGE_SESSION_MAILBOX": "1"}, clear=True))
                stack.enter_context(mock.patch.object(sys, "path", [str(folder), *sys.path]))
                spec = importlib.util.spec_from_file_location("deadline_" + host, script)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                stack.enter_context(mock.patch.object(module, "_nmem_command" if host == "codex" else "find_nmem", return_value="/pinned/nmem"))
                clock = [0.0]
                timeouts = []
                def run(argv, **kwargs):
                    timeouts.append(kwargs["timeout"])
                    if argv[2:4] == ["agents", "show"]:
                        clock[0] += 3.0
                        reply = {"id": "reviewer", "defaultSpaceId": "team-space"}
                    else:
                        self.assertEqual(argv[2:], ["wm", "read", "--space-id", "team-space"])
                        reply = {"content": "bounded memory"}
                    return subprocess.CompletedProcess(argv, 0, json.dumps(reply), "")
                stack.enter_context(mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]))
                stack.enter_context(mock.patch.object(module.subprocess, "run", side_effect=run))
                if host == "codex":
                    self.assertEqual(module._load_startup_context(total_timeout_seconds=4, attempt_timeout_seconds=3), "bounded memory")
                else:
                    self.assertEqual(module.load_context(4).content, "bounded memory")
                self.assertEqual(timeouts, [3.0, 1.0])

    def test_ordinary_context_attempt_uses_only_the_remaining_loader_deadline(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host), ExitStack() as stack:
                folder = ROOT / ("nowledge-mem-codex-plugin/hooks" if host == "codex" else "nowledge-mem-claude-code-plugin/scripts")
                script = folder / ("nmem-context.py" if host == "codex" else "nmem-hook-context.py")
                stack.enter_context(mock.patch.dict(os.environ, {"NMEM_AGENT_ID": "reviewer"}, clear=True))
                stack.enter_context(mock.patch.object(sys, "path", [str(folder), *sys.path]))
                spec = importlib.util.spec_from_file_location("ordinary_deadline_" + host, script)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                stack.enter_context(mock.patch.object(module, "_nmem_command" if host == "codex" else "find_nmem", return_value="/pinned/nmem"))
                clock, timeouts, calls = [0.0], [], []
                def run(argv, **kwargs):
                    args = argv[2:]
                    calls.append(args)
                    timeouts.append(kwargs["timeout"])
                    if args == ["agents", "show", "reviewer"]:
                        clock[0] += 3.0
                        return subprocess.CompletedProcess(argv, 0, json.dumps({"id": "reviewer", "defaultSpaceId": "team-space"}), "")
                    self.assertEqual(args, ["context", "--agent-id", "reviewer", "--space-id", "team-space", "--no-ensure", "--source-app", host])
                    clock[0] += kwargs["timeout"]
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                stack.enter_context(mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]))
                stack.enter_context(mock.patch.object(module.subprocess, "run", side_effect=run))
                if host == "codex":
                    context = module._load_startup_context(total_timeout_seconds=4, attempt_timeout_seconds=3)
                else:
                    context = module.load_context(4).content
                self.assertEqual(context, "")
                self.assertEqual(timeouts, [3.0, 1.0])
                self.assertEqual(len(calls), 2)
                self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))

    def test_no_identity_still_reads_working_memory_without_enrollment(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host):
                context, calls = self.invoke(host, named=False)
                self.assertIn("independent working memory", context)
                self.assertEqual(calls, [["wm", "read"]])
                self.assertIn("selection_required", context)

    def test_ambient_conflict_never_reads_another_space(self):
        for host in ("codex", "claude-code"):
            with self.subTest(host=host):
                context, calls = self.invoke(host, conflict=True)
                self.assertNotIn("independent working memory", context)
                self.assertFalse(any(args[:2] == ["wm", "read"] for args in calls))
                self.assertFalse(any("session-bootstrap" in args for args in calls))

    def test_qualified_session_keeps_exact_host_and_original_resume_id(self):
        for host in ("codex", "claude-code"):
            for source in ("startup",):
                with self.subTest(host=host, source=source):
                    context, calls = self.invoke(host, source=source, failure="ready")
                    self.assertIn("independent working memory", context)
                    self.assertIn("Backend session messaging is ready", context)
                    self.assertIn(["--agent-context", "reviewer", "mailbox", "session-bootstrap", "--host", host, "--session-id", "exact-native"], calls)
                    self.assertIn('"native_session_id": "exact-native"', context)
                    self.assertNotIn("--host " + ("codex" if host == "claude-code" else "claude-code"), context)


@unittest.skipUnless(shutil.which("sh"), "sh is required for shell fallback contracts")
class NamedContextShellFallbackTests(unittest.TestCase):
    def invoke(self, entrypoint, named):
        plugin = ROOT / "nowledge-mem-claude-code-plugin"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            # Shell builtins keep this fixture independent of Python and native DLLs.
            cat = bin_dir / "cat"
            cat.write_text(
                '#!/bin/sh\nwhile IFS= read -r line; do printf \'%s\\n\' "$line"; done < "$1"\n',
                encoding="utf-8",
            )
            cat.chmod(0o755)
            (root / "memory.md").write_text("legacy Default briefing\n", encoding="utf-8")
            env = {
                key: value for key, value in os.environ.items()
                if not key.startswith(("NMEM_", "GROK_", "CLAUDE_"))
            }
            env.update(
                PATH=bin_dir.as_posix(), HOME=root.as_posix(),
                NMEM_AI_NOW_HOME=root.as_posix(),
                CLAUDE_PLUGIN_ROOT=(root / "missing-plugin").as_posix(),
            )
            if named:
                env["NMEM_AGENT_CONTEXT"] = "reviewer"
            shell = shutil.which("sh")
            if entrypoint == "raw":
                command = [shell, str(plugin / "scripts/nmem-hook-read.sh")]
            else:
                hooks = json.loads((plugin / "hooks/hooks.json").read_text(encoding="utf-8"))
                index = 0 if entrypoint == "missing-startup" else 1
                hook = hooks["hooks"]["SessionStart"][index]["hooks"][0]
                command = [shell, "-c", hook["command"]]
            result = subprocess.run(
                command, env=env, capture_output=True, text=True,
                encoding="utf-8", timeout=5, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

    def test_named_context_blocks_shell_only_default_file_reads(self):
        for entrypoint in ("raw", "missing-startup", "missing-compact"):
            with self.subTest(entrypoint=entrypoint):
                self.assertNotIn("legacy Default briefing", self.invoke(entrypoint, named=True))

    def test_unconfigured_default_keeps_shell_file_compatibility(self):
        for entrypoint in ("raw", "missing-startup", "missing-compact"):
            with self.subTest(entrypoint=entrypoint):
                self.assertIn("legacy Default briefing", self.invoke(entrypoint, named=False))


if __name__ == "__main__":
    unittest.main()
