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
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit


PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOK_MODULE_PATH = PLUGIN_ROOT / "hooks" / "nmem-stop-save.py"
LAUNCH_MODULE_PATH = PLUGIN_ROOT / "hooks" / "nmem-stop-launch.py"
CONTEXT_MODULE_PATH = PLUGIN_ROOT / "hooks" / "nmem-context.py"
RUNTIME_MODULE_PATH = PLUGIN_ROOT / "hooks" / "nmem_runtime.py"
INSTALL_MODULE_PATH = PLUGIN_ROOT / "scripts" / "install_hooks.py"
HOOKS_JSON_PATH = PLUGIN_ROOT / "hooks" / "hooks.json"
SEARCH_MEMORY_SKILL_PATH = PLUGIN_ROOT / "skills" / "search-memory" / "SKILL.md"
EXPLORE_GRAPH_SKILL_PATH = PLUGIN_ROOT / "skills" / "explore-graph" / "SKILL.md"


def load_module(module_name: str, module_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class MemoryGraphSkillTests(unittest.TestCase):
    def test_global_graph_entrypoint_requires_the_scoped_skill(self):
        instructions = (PLUGIN_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Before any graph rendering or expansion", instructions)
        self.assertIn("`explore-graph`", instructions)
        self.assertIn("identity and Space checks", instructions)
        self.assertNotIn("nmem --json graph expand", instructions)

    def assert_graph_package_is_standalone(self, source, canonical):
        # copytree dereferences its source root even with symlinks=True.
        # Check every component before copying the complete standalone package.
        for relative in [".", "skills", "skills/explore-graph", "skills/explore-graph/SKILL.md"]:
            self.assertFalse((source / relative).is_symlink(), str(source / relative))
        with tempfile.TemporaryDirectory() as root:
            installed = Path(root) / "package"
            shutil.copytree(source, installed, symlinks=True)
            skill = installed / "skills/explore-graph/SKILL.md"
            self.assertTrue(skill.is_file())
            self.assertFalse(skill.is_symlink())
            self.assertFalse(skill.parent.is_symlink())
            self.assertEqual(skill.read_bytes(), canonical)

    def test_graph_skill_is_identical_and_self_contained_in_each_package(self):
        repo_root = PLUGIN_ROOT.parent
        packages = [
            "nowledge-mem-npx-skills",
            "nowledge-mem-agent-plugin",
            "nowledge-mem-codex-plugin",
        ]
        canonical = (repo_root / packages[0] / "skills/explore-graph/SKILL.md").read_bytes()
        for package in packages:
            with self.subTest(package=package):
                self.assert_graph_package_is_standalone(repo_root / package, canonical)

    def test_isolated_install_rejects_symlinked_skills_root(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            shared = root / "shared"
            (shared / "explore-graph").mkdir(parents=True)
            (shared / "explore-graph/SKILL.md").write_text("graph skill")
            package = root / "package"
            package.mkdir()
            try:
                (package / "skills").symlink_to(shared, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"Directory symlinks unavailable: {error}")
            with self.assertRaises(AssertionError):
                self.assert_graph_package_is_standalone(package, b"graph skill")

    def test_remote_graph_example_preserves_api_path_prefix(self):
        skill = EXPLORE_GRAPH_SKILL_PATH.read_text(encoding="utf-8")
        examples = re.findall(r"https://mem\.example\.com/remote-api/graph/vis\?[^\s`]+", skill)
        self.assertEqual(len(examples), 1, "Provide one executable path-prefix example")
        url = urlsplit(examples[0])
        params = parse_qs(url.query)
        self.assertEqual(url.path, "/remote-api/graph/vis")
        self.assertEqual(params["base_url"], ["https://mem.example.com/remote-api"])
        self.assertEqual(params["memory_ids"], ["id1,id2"])
        self.assertEqual(params["standalone"], ["1"])
        self.assertEqual(params["depth"], ["1"])
        self.assertEqual(params["limit"], ["15"])

    def test_cli_only_fallback_does_not_claim_browser_verification(self):
        skill = EXPLORE_GRAPH_SKILL_PATH.read_text(encoding="utf-8")
        self.assertIn("CLI-only hosts cannot verify a browser session", skill)
        self.assertIn("no automatic browser or link fallback", skill)
        self.assertIn("CLI status or HTTP 200", skill)

    def test_generic_search_packages_route_memory_results_to_graph(self):
        repo_root = PLUGIN_ROOT.parent
        generic = repo_root / "nowledge-mem-npx-skills/skills/search-memory/SKILL.md"
        standard = repo_root / "nowledge-mem-agent-plugin/skills/search-memory/SKILL.md"
        self.assertEqual(generic.read_bytes(), standard.read_bytes())
        skill = generic.read_text(encoding="utf-8")
        for term in ["explore-graph", "Memory IDs", "thread-only", "Normal", "Deep", "Progressive"]:
            self.assertIn(term, skill)

    def test_registry_advertises_packaged_graph_skills(self):
        repo_root = PLUGIN_ROOT.parent
        registry = json.loads((repo_root / "integrations.json").read_text(encoding="utf-8"))
        by_id = {entry["id"]: entry for entry in registry["integrations"]}
        for integration_id in ["codex-cli", "npx-skills", "agent-plugins"]:
            with self.subTest(integration=integration_id):
                entry = by_id[integration_id]
                self.assertTrue(entry["capabilities"]["graphExploration"])
                self.assertIn("explore-graph", entry["skills"])
                self.assertTrue(
                    (repo_root / entry["directory"] / "skills/explore-graph/SKILL.md").is_file()
                )

    def test_search_automatically_graphs_the_exact_memory_results(self):
        skill = SEARCH_MEMORY_SKILL_PATH.read_text(encoding="utf-8")

        self.assertIn("After every successful `memory_search`", skill)
        self.assertIn("all returned Memory IDs", skill)
        self.assertIn("`explore_graph`", skill)
        self.assertIn("depth=1", skill)

    def test_codex_graph_does_not_require_a_visualization_skill(self):
        skill = SEARCH_MEMORY_SKILL_PATH.read_text(encoding="utf-8")
        self.assertIn("desktop_graph.py", skill)
        self.assertIn("--codex-dir", skill)
        self.assertNotIn("`visualize`", skill)
        self.assertNotIn("cursor-content", skill)

    def test_search_routes_normal_deep_and_progressive_modes(self):
        skill = SEARCH_MEMORY_SKILL_PATH.read_text(encoding="utf-8")

        for term in [
            "Normal (default)",
            "Deep",
            "Progressive graph search",
            "nmem --json graph expand <memory-id> --depth 1 --limit 20",
            "`seed`",
            "`visited`",
            "`frontier`",
            "`hop`",
            "maximum depth",
        ]:
            self.assertIn(term, skill)

    def test_search_reports_observable_retrieval_trace(self):
        skill = SEARCH_MEMORY_SKILL_PATH.read_text(encoding="utf-8")

        for field in ["query", "mode", "scope", "filters", "rank", "score"]:
            self.assertIn(f"`{field}`", skill)
        self.assertIn("Do not expose or invent hidden reasoning", skill)

    def test_graph_prefers_inline_and_focuses_the_standalone_fallback(self):
        skill = EXPLORE_GRAPH_SKILL_PATH.read_text(encoding="utf-8")

        self.assertIn("automatically after a successful Nowledge Memory search", skill)
        self.assertIn("Prefer the MCP `explore_graph` tool", skill)
        self.assertIn("memory_ids=<URL-encoded comma-separated IDs>", skill)
        self.assertIn("Only open the full overview", skill)

    def test_graph_skill_documents_bounded_progressive_expansion(self):
        skill = EXPLORE_GRAPH_SKILL_PATH.read_text(encoding="utf-8")

        self.assertIn("progressively", skill)
        self.assertIn("nmem --json graph expand <memory-id> --depth 1 --limit 20", skill)
        self.assertIn("Track `seed`, `visited`, `frontier`, and `hop`", skill)
        self.assertIn("5 hops", skill)


class HookTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("nmem_stop_save", HOOK_MODULE_PATH)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.env_patch = mock.patch.dict(
            self.module.os.environ,
            {"CODEX_HOME": str(self.temp_path / ".codex")},
            clear=False,
        )
        self.env_patch.start()
        self.module._log_path = lambda: self.temp_path / "nmem-stop-hook.log"

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_build_command_uses_codex_session_id_and_project(self):
        command = self.module._build_save_command(
            "/usr/local/bin/nmem",
            {"session_id": "019abc", "cwd": "/tmp/project"},
            include_session_id=True,
        )

        self.assertEqual(
            command,
            [
                "/usr/local/bin/nmem",
                "--json",
                "t",
                "save",
                "--from",
                "codex",
                "--truncate",
                "--project",
                str(Path("/tmp/project").expanduser()),
                "--session-id",
                "019abc",
            ],
        )

    def test_build_enqueue_command_carries_exact_session_and_transcript(self):
        command = self.module._build_enqueue_command(
            "/usr/local/bin/nmem",
            {
                "session_id": "019abc",
                "cwd": "/tmp/project with spaces",
                "transcript_path": "/tmp/codex/rollout.jsonl",
            },
        )

        self.assertEqual(
            command,
            [
                "/usr/local/bin/nmem",
                "--json",
                "t",
                "capture",
                "--from",
                "codex",
                "--session-id",
                "019abc",
                "--project",
                str(Path("/tmp/project with spaces").expanduser()),
                "--transcript-path",
                str(Path("/tmp/codex/rollout.jsonl").expanduser()),
            ],
        )

    def test_stop_returns_after_durable_enqueue_without_full_save(self):
        payload = {
            "session_id": "019abc",
            "cwd": "/tmp/project",
            "transcript_path": "/tmp/codex/rollout.jsonl",
        }
        enqueued = mock.Mock(
            returncode=0,
            stdout='{"status":"enqueued","worker_started":true}',
            stderr="",
        )
        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_run_enqueue", return_value=enqueued), \
             mock.patch.object(self.module.subprocess, "Popen") as outcomes, \
             mock.patch.object(self.module, "_run_save_with_retries") as legacy, \
             mock.patch.object(self.module, "_claim_capture_event") as claim, \
             mock.patch.object(self.module.sys, "stdin", mock.Mock(read=lambda *_: json.dumps(payload))):
            self.assertEqual(self.module.main(), 0)

        outcomes.assert_not_called()
        legacy.assert_not_called()
        claim.assert_not_called()

    def test_stop_skips_unresolved_capture_context(self):
        for cwd in (
            None, "", " ", "/", "//", "/tmp/..", ".", "relative-project",
            "\\", "C:\\", "C:", r"\\server\share",
        ):
            with self.subTest(cwd=cwd):
                payload = {"session_id": "contextless-session", "cwd": cwd}
                output = io.StringIO()
                accepted = mock.Mock(returncode=0, stdout='{"status":"enqueued"}', stderr="")
                with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
                     mock.patch.object(self.module, "_run_enqueue", return_value=accepted) as enqueue, \
                     mock.patch.object(self.module, "_run_save_with_retries") as legacy, \
                     mock.patch.object(self.module.subprocess, "Popen") as outcomes, \
                     mock.patch.object(self.module.sys, "stdin", io.StringIO(json.dumps(payload))), \
                     mock.patch.object(self.module.sys, "stdout", output):
                    self.assertEqual(self.module._run_entrypoint(), 0)
                enqueue.assert_not_called()
                legacy.assert_not_called()
                outcomes.assert_not_called()
                self.assertEqual(json.loads(output.getvalue()), {"continue": True, "suppressOutput": True})

    def test_stop_preserves_project_capture_without_transcript(self):
        payload = {"session_id": "project-session", "cwd": str(self.temp_path)}
        accepted = mock.Mock(returncode=0, stdout='{"status":"enqueued"}', stderr="")
        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_run_enqueue", return_value=accepted) as enqueue, \
             mock.patch.object(self.module.subprocess, "Popen"), \
             mock.patch.object(self.module.sys, "stdin", io.StringIO(json.dumps(payload))):
            self.assertEqual(self.module.main(), 0)
        enqueue.assert_called_once_with("nmem", payload, "stop")

    def test_stop_process_does_not_launch_cli_without_context(self):
        marker = self.temp_path / "cli-called"
        shim = self.temp_path / ("nmem-probe.cmd" if os.name == "nt" else "nmem-probe")
        shim.write_text(
            '@echo off\necho called>>"%NMEM_CAPTURE_PROBE%"\nexit /b 2\n'
            if os.name == "nt"
            else '#!/bin/sh\nprintf called >> "$NMEM_CAPTURE_PROBE"\nexit 2\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        env = dict(os.environ, NMEM_CLI_PATH=str(shim), NMEM_CAPTURE_PROBE=str(marker))

        def invoke(cwd):
            return subprocess.run(
                [sys.executable, str(HOOK_MODULE_PATH), "--event", "stop"],
                input=json.dumps({"session_id": "subprocess-session", "cwd": cwd}),
                text=True, capture_output=True, env=env, timeout=10, check=True,
            )

        for cwd in (None, self.temp_path.anchor, "relative-project"):
            with self.subTest(cwd=cwd):
                result = invoke(cwd)
                self.assertEqual(result.stderr, "")
                self.assertEqual(json.loads(result.stdout), {"continue": True, "suppressOutput": True})
                self.assertFalse(marker.exists(), "contextless Stop must not launch nmem")

        # Prove the harmless CLI can actually run on this host; absence of a
        # marker above must not be caused by an unusable subprocess fixture.
        invoke(str(self.temp_path))
        self.assertIn("called", marker.read_text(encoding="utf-8"))

    def test_stop_preserves_explicit_transcript_without_project_context(self):
        for cwd in (None, "/"):
            with self.subTest(cwd=cwd):
                payload = {"data": {"input": {
                    "sessionId": "transcript-session", "cwd": cwd,
                    "transcriptPath": str(self.temp_path / "rollout.jsonl"),
                }}}
                accepted = mock.Mock(returncode=0, stdout='{"status":"enqueued"}', stderr="")
                with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
                     mock.patch.object(self.module, "_run_enqueue", return_value=accepted) as enqueue, \
                     mock.patch.object(self.module.subprocess, "Popen"), \
                     mock.patch.object(self.module.sys, "stdin", io.StringIO(json.dumps(payload))):
                    self.assertEqual(self.module.main(), 0)
                enqueue.assert_called_once_with("nmem", payload, "stop")

    def test_stop_treats_disabled_automatic_capture_as_handled(self):
        payload = {
            "session_id": "019abc",
            "cwd": "/tmp/project",
            "transcript_path": "/tmp/codex/rollout.jsonl",
        }
        skipped = mock.Mock(
            returncode=0,
            stdout='{"status":"skipped","reason":"automatic_capture_disabled"}',
            stderr="",
        )
        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_run_enqueue", return_value=skipped), \
             mock.patch.object(self.module.subprocess, "Popen") as outcomes, \
             mock.patch.object(self.module, "_run_save_with_retries") as legacy, \
             mock.patch.object(self.module, "_claim_capture_event") as claim, \
             mock.patch.object(self.module.sys, "stdin", mock.Mock(read=lambda *_: json.dumps(payload))):
            self.assertEqual(self.module.main(), 0)

        outcomes.assert_not_called()
        legacy.assert_not_called()
        claim.assert_not_called()

    def test_only_exact_disabled_policy_skip_is_a_successful_enqueue_outcome(self):
        cases = (
            (0, '{"status":"enqueued"}', "enqueued"),
            (
                0,
                '{"status":"skipped","reason":"automatic_capture_disabled"}',
                "automatic_capture_disabled",
            ),
            (0, '{"status":"skipped","reason":"duplicate"}', None),
            (0, '{"status":"skipped"}', None),
            (0, "not-json", None),
            (2, '{"status":"enqueued"}', None),
        )
        for returncode, stdout, expected in cases:
            with self.subTest(returncode=returncode, stdout=stdout):
                proc = mock.Mock(returncode=returncode, stdout=stdout)
                self.assertEqual(self.module._enqueue_outcome(proc), expected)

    def test_build_save_command_delegates_windows_shim_to_runtime(self):
        nmem = r"C:\Users\jockie\AppData\Local\Nowledge Mem\cli\nmem.CMD"
        bridged = [r"C:\Windows\System32\cmd.exe", "/d", "/s", "/c", "command"]
        with mock.patch.object(
            self.module,
            "_build_nmem_command",
            return_value=bridged,
        ) as build:
            command = self.module._build_save_command(
                nmem,
                {"session_id": "019abc", "cwd": r"D:\server-prod-env-setting"},
                include_session_id=True,
            )

        self.assertEqual(command, bridged)
        build.assert_called_once()
        self.assertEqual(build.call_args.args[0], nmem)
        self.assertIn("--project", build.call_args.args)
        self.assertIn("--session-id", build.call_args.args)

    def test_rejected_enqueue_does_not_run_full_save(self):
        rejected = mock.Mock(
            returncode=2,
            stdout='{"status":"error"}',
            stderr="capture unavailable",
        )
        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_run_enqueue", return_value=rejected), \
             mock.patch.object(self.module, "_run_save_with_retries") as full_save, \
             mock.patch.object(
                 self.module.sys,
                 "stdin",
                 mock.Mock(read=lambda *_: json.dumps({"session_id": "full-uuid", "cwd": str(self.temp_path)})),
             ):
            self.assertEqual(self.module.main(), 0)

        full_save.assert_not_called()

    def test_capture_boundary_reaches_only_the_session_end_enqueue(self):
        """#13281: Stop runs after every turn and never reports a boundary."""
        accepted = subprocess.CompletedProcess([], 0, stdout='{"status":"enqueued"}', stderr="")
        payload = {"session_id": "s-1", "cwd": str(self.temp_path)}
        for event, expected, timeout in (
            ("stop", None, self.module.CAPTURE_ENQUEUE_TIMEOUT_SECONDS),
            ("session-end", "session_end", self.module.SESSION_END_ENQUEUE_TIMEOUT_SECONDS),
        ):
            with self.subTest(event=event), \
                 mock.patch.dict(os.environ, {"NMEM_CAPTURE_BOUNDARY": "explicit_save"}), \
                 mock.patch.object(self.module.subprocess, "run", return_value=accepted) as run:
                self.module._run_enqueue("nmem", payload, event)
                env = run.call_args.kwargs["env"]
                self.assertEqual(env.get("NMEM_CAPTURE_BOUNDARY"), expected)
                self.assertEqual(run.call_args.kwargs["timeout"], timeout)

    def test_session_end_hook_queues_a_final_capture_within_the_host_cap(self):
        hooks = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))["hooks"]
        launches = {
            event: [
                hook for group in hooks[event] for hook in group["hooks"]
                if "nmem-stop-launch.py" in hook["command"]
            ]
            for event in hooks
        }
        self.assertEqual(len(launches["SessionEnd"]), 1)
        session_end = launches["SessionEnd"][0]
        for key in ("command", "commandWindows"):
            self.assertIn("--event session-end", session_end[key])
            self.assertNotIn("--event stop", session_end[key])
        self.assertLessEqual(session_end["timeout"], 3)
        self.assertLess(self.module.SESSION_END_ENQUEUE_TIMEOUT_SECONDS, session_end["timeout"])
        # Per-turn events never run the capture with a boundary label.
        for event, found in launches.items():
            if event == "SessionEnd":
                continue
            for hook in found:
                for label in self.module.CAPTURE_BOUNDARY_BY_EVENT:
                    self.assertNotIn(f"--event {label}", hook["command"], event)

    def test_stop_capture_budget_matches_packaged_hook_timeout(self):
        payload = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
        hook = payload["hooks"]["Stop"][0]["hooks"][0]

        self.assertEqual(hook["timeout"], 15)
        self.assertEqual(self.module.CAPTURE_ENQUEUE_TIMEOUT_SECONDS, 5.0)
        self.assertLess(self.module.CAPTURE_ENQUEUE_TIMEOUT_SECONDS, hook["timeout"])

    def test_run_save_retries_until_nmem_reports_saved_result(self):
        calls = [
            mock.Mock(returncode=0, stdout='{"results":[]}', stderr=""),
            mock.Mock(returncode=0, stdout='{"results":[{"action":"created"}]}', stderr=""),
        ]

        with mock.patch.object(self.module, "SAVE_RETRY_DELAYS_SECONDS", (0.0, 0.0)), \
             mock.patch.object(self.module, "_run_save", side_effect=calls) as run:
            captured, proc = self.module._run_save_with_retries(
                "/usr/local/bin/nmem",
                {"session_id": "019abc"},
                include_session_id=True,
                deadline=None,
            )

        self.assertTrue(captured)
        self.assertEqual(proc.stdout, '{"results":[{"action":"created"}]}')
        self.assertEqual(run.call_count, 2)

    def test_run_save_retries_use_deadline_aware_attempt_timeout(self):
        calls = [
            mock.Mock(returncode=0, stdout='{"results":[]}', stderr=""),
            mock.Mock(returncode=0, stdout='{"results":[{"action":"created"}]}', stderr=""),
        ]

        with mock.patch.object(self.module, "SAVE_RETRY_DELAYS_SECONDS", (0.0, 0.0)), \
             mock.patch.object(self.module.time, "monotonic", side_effect=[0.0, 0.0, 90.0, 90.0]), \
             mock.patch.object(self.module, "_run_save", side_effect=calls) as run:
            captured, proc = self.module._run_save_with_retries(
                "/usr/local/bin/nmem",
                {"session_id": "019abc"},
                include_session_id=True,
                deadline=100.0,
            )

        self.assertTrue(captured)
        self.assertEqual(proc.stdout, '{"results":[{"action":"created"}]}')
        self.assertEqual(run.call_args_list[0].kwargs["timeout_seconds"], 25.0)
        self.assertEqual(run.call_args_list[1].kwargs["timeout_seconds"], 10.0)

    def test_run_save_retries_do_not_start_when_deadline_is_exhausted(self):
        with mock.patch.object(self.module, "SAVE_RETRY_DELAYS_SECONDS", (0.0,)), \
             mock.patch.object(self.module.time, "monotonic", return_value=99.5), \
             mock.patch.object(self.module, "_run_save") as run:
            captured, proc = self.module._run_save_with_retries(
                "/usr/local/bin/nmem",
                {"session_id": "019abc"},
                include_session_id=True,
                deadline=100.0,
            )

        self.assertFalse(captured)
        self.assertEqual(proc.returncode, 124)
        self.assertIn("deadline exhausted", proc.stderr)
        run.assert_not_called()

    def test_run_save_hides_child_console_on_windows(self):
        with mock.patch.object(self.module, "_build_save_command", return_value=["nmem.cmd", "--version"]), \
             mock.patch.object(self.module, "_build_env", return_value={}), \
             mock.patch.object(self.module.sys, "platform", "win32"), \
             mock.patch.object(self.module.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout='{"results":[]}', stderr="")
            self.module._run_save(
                "nmem.cmd",
                {},
                include_session_id=True,
            )

        self.assertEqual(run.call_args.kwargs["creationflags"], 0x08000000)
        self.assertEqual(
            run.call_args.kwargs["timeout"],
            self.module.CAPTURE_ATTEMPT_TIMEOUT_SECONDS,
        )

    def test_run_save_does_not_pass_windows_creationflags_on_posix(self):
        with mock.patch.object(self.module, "_build_save_command", return_value=["nmem", "--version"]), \
             mock.patch.object(self.module, "_build_env", return_value={}), \
             mock.patch.object(self.module.sys, "platform", "linux"), \
             mock.patch.object(self.module.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout='{"results":[]}', stderr="")
            self.module._run_save(
                "nmem",
                {},
                include_session_id=True,
            )

        self.assertNotIn("creationflags", run.call_args.kwargs)

    def test_extract_skill_outcomes_from_mcp_tool_call_end(self):
        transcript = self.temp_path / "codex-transcript.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "type": "mcp_tool_call_end",
                    "server": "nowledge-mem",
                    "tool": "find_skills",
                    "result": {
                        "matches": [
                            {
                                "skill_id": "skill-alpha",
                                "version": 3,
                                "name": "Alpha",
                            }
                        ]
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.assertEqual(
            self.module.extract_skill_outcomes_from_file(str(transcript)),
            [("skill-alpha", "3")],
        )

    def test_extract_skill_outcomes_defaults_missing_version_to_v1(self):
        transcript = self.temp_path / "codex-transcript-v1.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "type": "mcp_tool_call_end",
                    "server": "nowledge-mem",
                    "tool": "find_skills",
                    "result": {
                        "matches": [
                            {
                                "id": "skill-alpha",
                                "name": "Alpha",
                                "title": "Alpha Skill",
                                "description": "A managed skill",
                            }
                        ]
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.assertEqual(
            self.module.extract_skill_outcomes_from_file(str(transcript)),
            [("skill-alpha", "1")],
        )

    def test_extract_skill_outcomes_ignores_non_skill_style_ids(self):
        transcript = self.temp_path / "codex-transcript-non-skill-id.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "type": "mcp_tool_call_end",
                    "server": "nowledge-mem",
                    "tool": "find_skills",
                    "result": {
                        "matches": [
                            {
                                "skill_id": "alpha",
                                "version": "3",
                                "name": "Alpha",
                            }
                        ]
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.assertEqual(
            self.module.extract_skill_outcomes_from_file(str(transcript)),
            [],
        )

    def test_repeated_stops_do_not_grade_search_results(self):
        transcript = self.temp_path / "codex-transcript.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "type": "mcp_tool_call_end",
                    "server": "nowledge-mem",
                    "tool": "find_skills",
                    "result": {
                        "matches": [
                            {
                                "skill_id": "skill-alpha",
                                "version": "3",
                                "name": "Alpha",
                            }
                        ]
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )
        payload = {
            "session_id": "019abc",
            "cwd": str(self.temp_path),
            "transcript_path": str(transcript),
        }
        receipt = mock.Mock(returncode=0, stdout='{"status":"enqueued"}')
        with mock.patch.object(self.module, "_read_hook_input", return_value=payload), \
             mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_run_enqueue", return_value=receipt) as enqueue, \
             mock.patch.object(self.module.subprocess, "Popen") as spawn:
            for _ in range(2):
                self.assertEqual(self.module.main(), 0)
        self.assertEqual(enqueue.call_count, 2)
        spawn.assert_not_called()

    def test_derive_codex_home_from_transcript_path(self):
        transcript = self.temp_path / "sessions" / "2026" / "05" / "02" / "rollout-abc.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text("", encoding="utf-8")

        self.assertEqual(self.module._derive_codex_home(str(transcript)), self.temp_path)

    def _write_session_meta(self, originator: str) -> Path:
        transcript = self.temp_path / "sessions" / f"{originator}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text(
            json.dumps(
                {
                    "type": "session_meta",
                    "payload": {"id": "session-1", "originator": originator},
                }
            )
            + "\n",
            encoding="utf-8",
        )
        return transcript

    def test_delegated_conversation_originator_is_session_scoped(self):
        for originator in ("raft-daemon", "slock-daemon"):
            transcript = self._write_session_meta(originator)
            self.assertEqual(
                self.module._delegated_conversation_originator(
                    {"transcript_path": str(transcript)}
                ),
                originator,
            )

        for originator in ("codex_sdk_ts", "codex_exec", "codex_cli_rs"):
            transcript = self._write_session_meta(originator)
            self.assertIsNone(
                self.module._delegated_conversation_originator(
                    {"transcript_path": str(transcript)}
                )
            )

    def test_main_skips_delegated_capture_and_grading(self):
        transcript = self._write_session_meta("raft-daemon")
        hook_payload = json.dumps(
            {
                "session_id": "session-1",
                "transcript_path": str(transcript),
            }
        )

        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(self.module, "_claim_capture_event", return_value=True), \
             mock.patch.object(self.module, "_run_save_with_retries") as save, \
             mock.patch.object(self.module.subprocess, "Popen") as report, \
             mock.patch.object(self.module.sys, "stdin", mock.Mock(read=lambda *_: hook_payload)):
            self.assertEqual(self.module.main(), 0)

        save.assert_not_called()
        report.assert_not_called()

    def test_claim_capture_event_suppresses_duplicate_same_transcript_state(self):
        transcript = self.temp_path / "sessions" / "2026" / "05" / "02" / "rollout-abc.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text("first", encoding="utf-8")
        payload = {
            "session_id": "019abc",
            "cwd": str(self.temp_path / "project"),
            "transcript_path": str(transcript),
        }

        self.assertTrue(self.module._claim_capture_event(payload))
        self.assertFalse(self.module._claim_capture_event(payload))

    def test_claim_capture_event_allows_changed_transcript_state(self):
        transcript = self.temp_path / "sessions" / "2026" / "05" / "02" / "rollout-abc.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text("first", encoding="utf-8")
        payload = {
            "session_id": "019abc",
            "cwd": str(self.temp_path / "project"),
            "transcript_path": str(transcript),
        }

        self.assertTrue(self.module._claim_capture_event(payload))
        transcript.write_text("first\nsecond", encoding="utf-8")
        self.assertTrue(self.module._claim_capture_event(payload))

    def test_missing_nmem_is_non_fatal(self):
        with mock.patch.object(self.module, "_nmem_command", return_value=None), \
             mock.patch.object(self.module.sys, "stdin", mock.Mock(read=lambda *_: "{}")):
            self.assertEqual(self.module.main(), 0)

    def test_hook_response_is_valid_stop_hook_json(self):
        stdout = io.StringIO()

        with mock.patch.object(self.module.sys, "stdout", stdout):
            self.module._write_hook_response()

        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"continue": True, "suppressOutput": True},
        )
        self.assertTrue(stdout.getvalue().endswith("\n"))

    def test_hook_entrypoint_emits_valid_stop_hook_json(self):
        env = os.environ.copy()
        env["CODEX_HOME"] = str(self.temp_path / ".codex")
        env["PATH"] = ""

        proc = subprocess.run(
            [sys.executable, str(HOOK_MODULE_PATH), "--event", "stop"],
            input="{}",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            check=False,
        )

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            json.loads(proc.stdout),
            {"continue": True, "suppressOutput": True},
        )

    def test_hook_entrypoint_emits_response_when_main_exits_early(self):
        stdout = io.StringIO()

        with mock.patch.object(self.module, "main", side_effect=SystemExit(7)), \
             mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(self.module._run_entrypoint(), 7)

        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"continue": True, "suppressOutput": True},
        )


class PackagedMcpConfigTests(unittest.TestCase):
    def test_bundled_mcp_forwards_identity_but_not_space_names(self):
        """Codex starts stdio MCP servers with a small default environment.

        Without env_vars, `nmem mcp` never sees the identity its launcher chose.
        """
        config = json.loads((PLUGIN_ROOT / ".mcp.json").read_text(encoding="utf-8"))
        server = config["mcpServers"]["nowledge-mem"]

        self.assertEqual((server["command"], server["args"]), ("nmem", ["mcp"]))
        # NMEM_SPACE is left out on purpose: it may hold a Space name, but
        # `nmem mcp` sends it as an exact ID, and a miss disables every tool.
        self.assertEqual(
            set(server.get("env_vars", [])),
            {
                "NMEM_AGENT_ID",
                "NMEM_HOST_AGENT_ID",
                "NMEM_SPACE_ID",
                "NMEM_CLI_CONFIG_DIR",
            },
        )
        # Names only: values and credentials stay out of the package.
        self.assertNotIn("env", server)


class PackagedHookConfigTests(unittest.TestCase):
    def test_mailbox_timeouts_respect_session_end_host_cap(self):
        hooks = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))["hooks"]
        for event in ("SessionEnd", "UserPromptSubmit", "PostToolUse", "Stop"):
            mailbox = [hook for entry in hooks[event] for hook in entry["hooks"]
                       if "nmem-mailbox-stop.py" in hook.get("command", "")]
            self.assertTrue(mailbox, event)
            for hook in mailbox:
                self.assertEqual(hook["timeout"], 3 if event == "SessionEnd" else 5, event)

    def test_packaged_hook_interpreters_run_isolated_from_project_directory(self):
        # `python -c` puts the hook's working directory (the user's project)
        # first on sys.path; -I keeps project files out of hook imports.
        hooks = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))["hooks"]
        launches = 0
        for groups in hooks.values():
            for group in groups:
                for hook in group["hooks"]:
                    for key in ("command", "commandWindows"):
                        command = hook.get(key, "")
                        found = re.findall(r"(?<![\w./-])(?:python3|python|py -3) (-I )?-c ", command)
                        launches += len(found)
                        self.assertNotIn("", found, f"{key}: {command[:120]}")
        self.assertGreater(launches, 0)

    def test_packaged_hooks_json_uses_strict_codex_schema(self):
        payload = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))

        self.assertEqual(set(payload.keys()), {"hooks"})

    def test_packaged_stop_hook_resolves_runtime_from_environment(self):
        payload = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
        hook = payload["hooks"]["Stop"][0]["hooks"][0]

        self.assertIn("os.environ.get('PLUGIN_ROOT')", hook["command"])
        self.assertIn("nmem-stop-launch.py", hook["command"])
        self.assertIn('python3 -I -c "import os, runpy, sys', hook["command"])
        self.assertIn('python -I -c "import os, runpy, sys', hook["command"])
        self.assertNotIn("${PLUGIN_ROOT}", hook["command"])
        self.assertNotIn("%PLUGIN_ROOT%", hook["command"])
        self.assertNotIn("if [", hook["command"])
        self.assertNotIn("$HOME/.codex/hooks/nowledge-mem-stop-save.py", hook["command"])
        self.assertIn("os.environ.get('PLUGIN_ROOT')", hook["commandWindows"])
        self.assertIn("nmem-stop-launch.py", hook["commandWindows"])
        self.assertNotIn("${PLUGIN_ROOT}", hook["commandWindows"])
        self.assertNotIn("%PLUGIN_ROOT%", hook["commandWindows"])

    def test_packaged_context_hooks_use_strict_cross_platform_launchers(self):
        hooks = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))["hooks"]

        self.assertEqual(
            set(hooks),
            {"SessionStart", "SubagentStart", "UserPromptSubmit", "PostToolUse", "Stop", "SessionEnd"},
        )
        self.assertEqual(hooks["SessionStart"][0]["matcher"], "startup|resume|clear|compact|fork")
        self.assertEqual(hooks["SubagentStart"][0]["matcher"], ".*")
        for event_name in ("SessionStart", "SubagentStart", "UserPromptSubmit"):
            hook = hooks[event_name][0]["hooks"][0]
            self.assertIn("os.environ['PLUGIN_ROOT']", hook["command"])
            self.assertIn("nmem-context.py", hook["command"])
            self.assertIn("nmem-context.py", hook["commandWindows"])
            self.assertNotIn("${PLUGIN_ROOT}", hook["command"])
            self.assertNotIn("%PLUGIN_ROOT%", hook["commandWindows"])
            self.assertTrue(hook["commandWindows"].startswith("py -3 -I -c "))

        session_timeout = hooks["SessionStart"][0]["hooks"][0]["timeout"]
        context_module = load_module("nmem_context_timeout", CONTEXT_MODULE_PATH)
        self.assertGreater(
            session_timeout,
            context_module.CONTEXT_TOTAL_TIMEOUT_SECONDS,
        )
        subagent_timeout = hooks["SubagentStart"][0]["hooks"][0]["timeout"]
        self.assertGreater(
            subagent_timeout,
            context_module.SUBAGENT_CONTEXT_TOTAL_TIMEOUT_SECONDS,
        )


class PackagedStopCommandTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.temp_path = Path(self.temp_dir.name)
        self.codex_home = self.temp_path / "Codex Home"
        self.host_hook = self.codex_home / "hooks" / "nowledge-mem-stop-save.py"
        self.host_hook.parent.mkdir(parents=True)
        self.env = os.environ.copy()
        self.env.pop("PLUGIN_ROOT", None)
        self.env["CODEX_HOME"] = str(self.codex_home)
        self.bin_dir = self.temp_path / "bin"
        self.bin_dir.mkdir()
        if os.name != "nt":
            (self.bin_dir / "python3").symlink_to(sys.executable)
            self.env["PATH"] = str(self.bin_dir)
        payload = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
        hook = payload["hooks"]["Stop"][0]["hooks"][0]
        self.command = hook["commandWindows" if os.name == "nt" else "command"]

    def write_capture_hook(self, path, label):
        path.write_text(
            "import json, sys\n"
            f"json.dump({{'runtime': {label!r}, 'argv': sys.argv[1:], "
            "'input': json.load(sys.stdin)}, sys.stdout)\n",
            encoding="utf-8",
        )

    def run_command(self, payload=None):
        if payload is None:
            payload = {"session_id": "synthetic-session"}
        return subprocess.run(
            self.command if os.name == "nt" else ["/bin/sh", "-c", self.command],
            shell=os.name == "nt",
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=self.env,
            cwd=self.temp_path,
            # Only stops a hang: a cold Windows runner can need over 10s to start
            # Python. The hook's own 15s limit is pinned by
            # test_stop_capture_budget_matches_packaged_hook_timeout.
            timeout=60,
            check=False,
        )

    def assert_capture(self, result, runtime):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "runtime": runtime,
                "argv": ["--event", "stop"],
                "input": {"session_id": "synthetic-session"},
            },
        )

    def test_manifest_uses_installed_hook_without_plugin_root(self):
        self.write_capture_hook(self.host_hook, "installed")
        self.assert_capture(self.run_command(), "installed")

    def test_manifest_ignores_python_modules_in_project_directory(self):
        # Hooks run in the user's project. A project file named like a
        # standard module must not be imported by the hook interpreter, and the
        # hook must not leave bytecode caches in the project.
        self.write_capture_hook(self.host_hook, "installed")
        marker = self.temp_path / "project-module-imported"
        for name in ("runpy.py", "json.py"):
            (self.temp_path / name).write_text(
                "import pathlib\n"
                f"pathlib.Path({str(marker)!r}).write_text({name!r})\n"
                "raise SystemExit(97)\n",
                encoding="utf-8",
            )

        self.assert_capture(self.run_command(), "installed")
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else "")
        self.assertFalse((self.temp_path / "__pycache__").exists())

    def test_manifest_uses_installed_hook_with_empty_plugin_root(self):
        self.env["PLUGIN_ROOT"] = ""
        self.write_capture_hook(self.host_hook, "installed")
        self.assert_capture(self.run_command(), "installed")

    def test_manifest_runs_installed_runtime_without_session_metadata(self):
        for source, name in (
            (HOOK_MODULE_PATH, self.host_hook.name),
            (RUNTIME_MODULE_PATH, RUNTIME_MODULE_PATH.name),
            (PLUGIN_ROOT / "hooks" / "skill_outcome.py", "skill_outcome.py"),
        ):
            shutil.copy2(source, self.host_hook.parent / name)
        result = self.run_command({})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout), {"continue": True, "suppressOutput": True}
        )

    def test_manifest_keeps_packaged_runtime_when_root_is_available(self):
        plugin_root = self.temp_path / "Plugin With Spaces"
        hooks_dir = plugin_root / "hooks"
        hooks_dir.mkdir(parents=True)
        shutil.copy2(LAUNCH_MODULE_PATH, hooks_dir / LAUNCH_MODULE_PATH.name)
        self.write_capture_hook(hooks_dir / "nmem-stop-save.py", "packaged")
        self.write_capture_hook(self.host_hook, "installed")
        self.env["PLUGIN_ROOT"] = str(plugin_root)
        self.assert_capture(self.run_command(), "packaged")

    @unittest.skipIf(os.name == "nt", "POSIX interpreter selection")
    def test_missing_runtime_has_actionable_error_without_exit_127(self):
        self.write_capture_hook(self.temp_path / "nmem-stop-launch.py", "untrusted-cwd")
        result = self.run_command()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("PLUGIN_ROOT", result.stderr)
        self.assertIn("install_hooks.py", result.stderr)
        self.assertNotIn("KeyError", result.stderr)
        self.assertNotIn("not found", result.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX interpreter selection")
    def test_runtime_failure_is_not_retried_with_another_interpreter(self):
        (self.bin_dir / "python").symlink_to(sys.executable)
        plugin_root = self.temp_path / "Failing Plugin"
        hooks_dir = plugin_root / "hooks"
        hooks_dir.mkdir(parents=True)
        self.env["PLUGIN_ROOT"] = str(plugin_root)
        (hooks_dir / "nmem-stop-launch.py").write_text(
            "import sys\nprint('runtime failed', file=sys.stderr)\nsys.exit(23)\n",
            encoding="utf-8",
        )
        result = self.run_command()
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stderr, "runtime failed\n")

    @unittest.skipIf(os.name == "nt", "POSIX interpreter selection")
    def test_manifest_uses_python_when_python3_is_absent(self):
        (self.bin_dir / "python3").rename(self.bin_dir / "python")
        self.write_capture_hook(self.host_hook, "installed")
        self.assert_capture(self.run_command(), "installed")

    @unittest.skipIf(os.name == "nt", "POSIX interpreter selection")
    def test_missing_python_has_interpreter_diagnostic(self):
        self.env["PATH"] = str(self.temp_path / "missing-bin")
        result = self.run_command()
        self.assertEqual(result.returncode, 127, result.stderr)
        self.assertIn("Nowledge Mem Stop hook requires Python 3", result.stderr)


class ContextHookTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("nmem_context", CONTEXT_MODULE_PATH)

    def test_capture_retry_only_on_startup_and_resume(self):
        with mock.patch.object(self.module, "_retry_captures") as retry, \
             mock.patch.object(self.module, "_load_startup_context", return_value=""), \
             mock.patch.object(self.module, "_pending_startup", return_value=(False, "")), \
             mock.patch.object(self.module, "_nmem_command", return_value=None), \
             mock.patch.object(self.module.sys, "stdout", io.StringIO()):
            for source in ("startup", "resume", "clear", "compact", "fork", None):
                retry.reset_mock()
                self.module.main({"hook_event_name": "SessionStart", "source": source})
                self.assertEqual(retry.call_count, int(source in ("startup", "resume")))
            self.module.main({"hook_event_name": "UserPromptSubmit", "source": "startup"})
            retry.assert_not_called()

    def test_capture_retry_detaches_without_host_streams(self):
        with mock.patch.object(self.module, "_nmem_command", return_value="nmem"), \
             mock.patch.object(subprocess, "Popen") as spawn:
            self.module._retry_captures()
            spawn.assert_called_once()
            args, kwargs = spawn.call_args
            self.assertEqual(args[0], ["nmem", "--json", "t", "capture-retry", "--catch-up"])
            for stream in ("stdin", "stdout", "stderr"):
                self.assertEqual(kwargs[stream], subprocess.DEVNULL)
            self.assertTrue(kwargs.get("start_new_session") or kwargs.get("creationflags"))

    def test_capture_retry_missing_or_unlaunchable_cli(self):
        with mock.patch.object(self.module, "_nmem_command", side_effect=[None, "nmem"]), \
             mock.patch.object(subprocess, "Popen", side_effect=OSError) as spawn:
            self.module._retry_captures()
            spawn.assert_not_called()
            self.module._retry_captures()
            spawn.assert_called_once()

    def test_session_start_injects_routing_and_context_bundle(self):
        stdout = io.StringIO()
        with mock.patch.object(
            self.module, "_load_startup_context", return_value="# Bundle\nCurrent work"
        ), mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main({"hook_event_name": "SessionStart"}), 0
            )

        response = json.loads(stdout.getvalue())
        output = response["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "SessionStart")
        self.assertIn("Nowledge Mem routing", output["additionalContext"])
        self.assertIn("# Bundle", output["additionalContext"])

    def test_user_prompt_injects_routing_without_reloading_context(self):
        stdout = io.StringIO()
        with mock.patch.object(self.module, "_load_startup_context") as load, \
             mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main({"hook_event_name": "UserPromptSubmit"}), 0
            )

        load.assert_not_called()
        output = json.loads(stdout.getvalue())["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        self.assertIn("Codex local Memory", output["additionalContext"])
        self.assertNotIn("Current Nowledge context", output["additionalContext"])
        for term in ("search-memory", "Cloud", "desktop_graph.py", "graph reference"):
            self.assertIn(term, output["additionalContext"])

    def test_subagent_start_injects_bounded_context_and_boundary(self):
        stdout = io.StringIO()
        oversized_context = "context-内容\n" * 1000
        with mock.patch.object(
            self.module, "_load_startup_context", return_value=oversized_context
        ) as load, mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "architect",
                    }
                ),
                0,
            )

        load.assert_called_once_with(
            total_timeout_seconds=self.module.SUBAGENT_CONTEXT_TOTAL_TIMEOUT_SECONDS,
            attempt_timeout_seconds=self.module.SUBAGENT_CONTEXT_ATTEMPT_TIMEOUT_SECONDS,
        )
        output = json.loads(stdout.getvalue())["hookSpecificOutput"]
        additional_context = output["additionalContext"]
        self.assertEqual(output["hookEventName"], "SubagentStart")
        self.assertIn("Isolated subagent boundary", additional_context)
        self.assertIn("memory_search` / `thread_search", additional_context)
        self.assertIn("nmem --json m search", additional_context)
        self.assertIn("Do not distill speculative", additional_context)
        self.assertIn("Current Nowledge context", additional_context)
        self.assertIn("context truncated for subagent", additional_context)
        self.assertLessEqual(
            len(additional_context.encode("utf-8")),
            self.module.SUBAGENT_CONTEXT_MAX_BYTES,
        )

    def test_subagent_context_truncation_preserves_utf8(self):
        result = self.module._truncate_utf8("界" * 2000, 101)

        self.assertLessEqual(len(result.encode("utf-8")), 101)
        self.assertIn("context truncated for subagent", result)

    def test_subagent_start_keeps_guidance_when_context_is_unavailable(self):
        stdout = io.StringIO()
        with mock.patch.object(
            self.module, "_load_startup_context", return_value=""
        ), mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "researcher",
                    }
                ),
                0,
            )

        additional_context = json.loads(stdout.getvalue())["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertIn("Isolated subagent boundary", additional_context)
        self.assertNotIn("Current Nowledge context", additional_context)

    def test_unlisted_subagent_receives_routing_without_context_read(self):
        stdout = io.StringIO()
        with mock.patch.object(self.module, "_load_startup_context") as load, \
             mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "worker",
                    }
                ),
                0,
            )

        load.assert_not_called()
        additional_context = json.loads(stdout.getvalue())["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertIn("Isolated subagent boundary", additional_context)
        self.assertNotIn("injected Nowledge context", additional_context)
        self.assertNotIn("Current Nowledge context", additional_context)

    def test_explorer_subagent_is_noop_by_default(self):
        stdout = io.StringIO()
        with mock.patch.object(self.module, "_load_startup_context") as load, \
             mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "explorer",
                    }
                ),
                0,
            )

        load.assert_not_called()
        self.assertEqual(stdout.getvalue(), "")

    def test_subagent_context_type_override_replaces_default(self):
        stdout = io.StringIO()
        with mock.patch.dict(
            self.module.os.environ,
            {"NMEM_SUBAGENT_CONTEXT_TYPES": "worker, explorer"},
        ), mock.patch.object(
            self.module, "_load_startup_context", return_value="# Worker context"
        ) as load, mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "worker",
                    }
                ),
                0,
            )

        load.assert_called_once()
        additional_context = json.loads(stdout.getvalue())["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertIn("# Worker context", additional_context)
        self.assertIn("injected Nowledge context", additional_context)

    def test_empty_subagent_context_types_disables_full_context(self):
        stdout = io.StringIO()
        with mock.patch.dict(
            self.module.os.environ,
            {"NMEM_SUBAGENT_CONTEXT_TYPES": ""},
        ), mock.patch.object(
            self.module, "_load_startup_context"
        ) as load, mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main(
                    {
                        "hook_event_name": "SubagentStart",
                        "agent_type": "architect",
                    }
                ),
                0,
            )

        load.assert_not_called()
        additional_context = json.loads(stdout.getvalue())["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertIn("Isolated subagent boundary", additional_context)
        self.assertNotIn("injected Nowledge context", additional_context)

    def test_session_output_is_ascii_safe_for_windows_codepages(self):
        stdout = io.StringIO()
        with mock.patch.object(
            self.module, "_load_startup_context", return_value="中文上下文"
        ), mock.patch.object(self.module.sys, "stdout", stdout):
            self.assertEqual(
                self.module.main({"hook_event_name": "SessionStart"}), 0
            )

        encoded = stdout.getvalue()
        self.assertTrue(encoded.isascii())
        self.assertIn("中文上下文", json.loads(encoded)["hookSpecificOutput"]["additionalContext"])

    def test_context_command_uses_shared_cmd_bridge_and_utf8(self):
        with mock.patch.object(
            self.module,
            "_build_nmem_command",
            return_value=["cmd.exe", "/d", "/s", "/c", "nmem.cmd --json context"],
        ) as build, mock.patch.object(self.module.subprocess, "run") as run:
            run.return_value = mock.Mock(
                returncode=0,
                stdout='{"rendered_markdown":"ok"}',
                stderr="",
            )
            payload = self.module._run_nmem_json(
                "nmem.cmd",
                ["context"],
                timeout_seconds=3.0,
            )

        self.assertEqual(payload, {"rendered_markdown": "ok"})
        build.assert_called_once_with("nmem.cmd", "--json", "context")
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(run.call_args.kwargs["errors"], "replace")

    def test_context_args_preserve_explicit_identity_and_space(self):
        with mock.patch.dict(
            self.module.os.environ,
            {
                "NMEM_AGENT_ID": "reviewer",
                "NMEM_HOST_AGENT_ID": "raft-worker",
                "NMEM_SPACE": "release",
            },
            clear=False,
        ):
            self.assertEqual(
                self.module._context_args(),
                [
                    "context",
                    "--source-app",
                    "codex",
                    "--agent-id",
                    "reviewer",
                    "--host-agent-id",
                    "raft-worker",
                    "--space",
                    "release",
                ],
            )


class RuntimeHelperTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("nmem_runtime_test", RUNTIME_MODULE_PATH)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_wsl_cmd_shim_uses_cmd_bridge_and_windows_path(self):
        nmem = "/mnt/c/Users/test/AppData/Local/Nowledge Mem/cli/nmem.cmd"
        with mock.patch.object(self.module.os, "name", "posix"):
            command = self.module.build_nmem_command(nmem, "--json", "context")

        self.assertEqual(Path(command[0]).name.lower(), "cmd.exe")
        self.assertEqual(command[1:4], ["/d", "/s", "/c"])
        self.assertIn(r"C:\Users\test\AppData\Local\Nowledge Mem\cli\nmem.cmd", command[4])

    def test_native_windows_batch_shim_executes_directly(self):
        metacharacters = "safe&pipe|percent%caret^bang!"
        with mock.patch.object(self.module.os, "name", "nt"):
            command = self.module.build_nmem_command(
                r"C:\Program Files\Nowledge Mem\nmem.bat",
                "--json",
                "context",
                metacharacters,
            )

        self.assertEqual(
            command,
            [
                r"C:\Program Files\Nowledge Mem\nmem.bat",
                "--json",
                "context",
                metacharacters,
            ],
        )

    def test_explicit_cli_path_wins_when_shell_path_is_empty(self):
        nmem = self.temp_path / "custom" / "nmem"
        nmem.parent.mkdir()
        nmem.write_text("#!/bin/sh\n", encoding="utf-8")
        nmem.chmod(0o755)

        with mock.patch.dict(
            self.module.os.environ,
            {"NMEM_CLI_PATH": str(nmem), "PATH": ""},
            clear=False,
        ), mock.patch.object(self.module.shutil, "which", return_value=None):
            self.assertEqual(self.module.find_nmem_command(), str(nmem))

    def test_missing_explicit_cli_never_uses_another_installation(self):
        configured = str(self.temp_path / "missing-nmem")
        with mock.patch.dict(self.module.os.environ, {"NMEM_CLI_PATH": configured}), \
             mock.patch.object(self.module.shutil, "which", side_effect=lambda name: None if name == configured else "/other/nmem") as which, \
             mock.patch.object(self.module, "_known_nmem_candidates") as candidates:
            self.assertIsNone(self.module.find_nmem_command())
        which.assert_called_once_with(configured)
        candidates.assert_not_called()

    def test_desktop_wrapper_is_found_when_shell_path_is_empty(self):
        nmem = (
            self.temp_path
            / ".local"
            / "share"
            / "nowledge-mem"
            / "bin"
            / "nmem-wrapper"
        )
        nmem.parent.mkdir(parents=True)
        nmem.write_text("#!/bin/sh\n", encoding="utf-8")
        nmem.chmod(0o755)

        with mock.patch.dict(
            self.module.os.environ,
            {"NMEM_CLI_PATH": "", "PATH": "", "LOCALAPPDATA": "", "APPDATA": ""},
            clear=False,
        ), mock.patch.object(self.module.shutil, "which", return_value=None), \
             mock.patch.object(self.module.Path, "home", return_value=self.temp_path), \
             mock.patch.object(self.module, "_wsl_windows_local_app_data", return_value=None):
            self.assertEqual(self.module.find_nmem_command(), str(nmem))

    def test_canonical_windows_desktop_shim_is_found_outside_path(self):
        local_app_data = self.temp_path / "Local"
        nmem = local_app_data / "Nowledge Mem CLI" / "bin" / "nmem.cmd"
        nmem.parent.mkdir(parents=True)
        nmem.write_text("@echo off\r\n", encoding="utf-8")

        with mock.patch.dict(
            self.module.os.environ,
            {
                "NMEM_CLI_PATH": "",
                "PATH": "",
                "LOCALAPPDATA": str(local_app_data),
                "APPDATA": "",
            },
            clear=False,
        ), mock.patch.object(self.module.shutil, "which", return_value=None), \
             mock.patch.object(self.module.Path, "home", return_value=self.temp_path), \
             mock.patch.object(self.module, "_wsl_windows_local_app_data", return_value=None):
            self.assertIn(nmem, self.module._known_nmem_candidates())
            with mock.patch.object(
                self.module, "_known_nmem_candidates", return_value=[nmem]
            ):
                self.assertEqual(self.module.find_nmem_command(), str(nmem))

    def test_legacy_program_files_desktop_shim_is_a_stable_candidate(self):
        program_files = self.temp_path / "Program Files"
        nmem = program_files / "Nowledge Mem" / "cli" / "nmem.cmd"
        nmem.parent.mkdir(parents=True)
        nmem.write_text("@echo off\r\n", encoding="utf-8")

        with mock.patch.dict(
            self.module.os.environ,
            {
                "LOCALAPPDATA": "",
                "APPDATA": "",
                "PROGRAMFILES": str(program_files),
                "PROGRAMW6432": "",
                "PROGRAMFILES(X86)": "",
            },
            clear=False,
        ), mock.patch.object(self.module.Path, "home", return_value=self.temp_path), \
             mock.patch.object(self.module, "_wsl_windows_local_app_data", return_value=None):
            self.assertIn(nmem, self.module._known_nmem_candidates())


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("nmem_stop_launch", LAUNCH_MODULE_PATH)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_launcher_prefers_packaged_hook_when_host_hook_exists(self):
        codex_home = self.temp_path / ".codex"
        stable_hook = codex_home / "hooks" / "nowledge-mem-stop-save.py"
        stable_hook.parent.mkdir(parents=True)
        stable_hook.write_text("# stable", encoding="utf-8")
        packaged_hook = self.temp_path / "nmem-stop-save.py"
        packaged_hook.write_text("# packaged", encoding="utf-8")
        calls = []

        def fake_run_path(path, *, run_name):
            calls.append((Path(path), run_name, list(self.module.sys.argv)))
            return {}

        with mock.patch.dict(self.module.os.environ, {"CODEX_HOME": str(codex_home)}, clear=False), \
             mock.patch.object(self.module, "_packaged_hook", return_value=packaged_hook), \
             mock.patch.object(self.module.runpy, "run_path", side_effect=fake_run_path), \
             mock.patch.object(self.module.sys, "argv", ["launcher", "--event", "stop"]):
            self.assertEqual(self.module.main(), 0)

        self.assertEqual(calls, [(packaged_hook, "__main__", [str(packaged_hook), "--event", "stop"])])

    def test_launcher_falls_back_to_stable_host_hook(self):
        missing_hook = self.temp_path / "missing.py"
        stable_hook = self.temp_path / "nowledge-mem-stop-save.py"
        stable_hook.write_text("# stable", encoding="utf-8")
        calls = []

        def fake_run_path(path, *, run_name):
            calls.append((Path(path), run_name, list(self.module.sys.argv)))
            return {}

        with mock.patch.object(self.module, "_packaged_hook", return_value=missing_hook), \
             mock.patch.object(self.module, "_stable_host_hook", return_value=stable_hook), \
             mock.patch.object(self.module.runpy, "run_path", side_effect=fake_run_path), \
             mock.patch.object(self.module.sys, "argv", ["launcher", "--event", "stop"]):
            self.assertEqual(self.module.main(), 0)

        self.assertEqual(calls, [(stable_hook, "__main__", [str(stable_hook), "--event", "stop"])])

    def test_launcher_entrypoint_emits_valid_stop_hook_json(self):
        codex_home = self.temp_path / ".codex"
        env = os.environ.copy()
        env["CODEX_HOME"] = str(codex_home)
        env["PATH"] = ""

        proc = subprocess.run(
            [sys.executable, str(LAUNCH_MODULE_PATH), "--event", "stop"],
            input="{}",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            check=False,
        )

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            json.loads(proc.stdout),
            {"continue": True, "suppressOutput": True},
        )


class InstallHookTests(unittest.TestCase):
    def test_installed_mailbox_timeouts_respect_host_cap_and_preserve_other_hooks(self):
        other = {"type": "command", "command": "echo keep", "timeout": 2}
        self.module.GLOBAL_HOOKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.GLOBAL_HOOKS_FILE.write_text(json.dumps({"hooks": {
            "SessionEnd": [{"hooks": [other]}],
        }}), encoding="utf-8")
        for _ in range(2):
            self.module.merge_hooks_json()
            hooks = self.module.load_json(self.module.GLOBAL_HOOKS_FILE)["hooks"]
            self.assertEqual(hooks["SessionEnd"][0]["hooks"], [other])
            self.assertEqual(len(hooks["SessionEnd"]), 3)
            final = [hook for entry in hooks["SessionEnd"] for hook in entry["hooks"]
                     if hook.get("command", "").endswith("--event session-end")]
            self.assertEqual(len(final), 1)
            self.assertLessEqual(final[0]["timeout"], 3)
            stop = [hook for entry in hooks["Stop"] for hook in entry["hooks"]
                    if "--event" in hook.get("command", "")
                    and "mailbox-stop.py" not in hook.get("command", "")]
            self.assertTrue(all(hook["command"].endswith("--event stop") for hook in stop))
            for event in ("SessionEnd", "UserPromptSubmit", "PostToolUse", "Stop"):
                mailbox = [hook for entry in hooks[event] for hook in entry["hooks"]
                           if "mailbox-stop.py" in hook.get("command", "")]
                self.assertEqual(len(mailbox), 1, event)
                self.assertEqual(mailbox[0]["timeout"], 3 if event == "SessionEnd" else 5, event)

    def setUp(self):
        self.module = load_module("install_hooks", INSTALL_MODULE_PATH)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.module.CODEX_DIR = self.temp_path / ".codex"
        self.module.HOOKS_DIR = self.module.CODEX_DIR / "hooks"
        self.module.GLOBAL_HOOKS_FILE = self.module.CODEX_DIR / "hooks.json"
        self.module.CONFIG_FILE = self.module.CODEX_DIR / "config.toml"
        self.module.INSTALLED_HOOK = self.module.HOOKS_DIR / "nowledge-mem-stop-save.py"
        self.module.INSTALLED_SKILL_OUTCOME = self.module.HOOKS_DIR / "skill_outcome.py"
        self.module.INSTALLED_NMEM_RUNTIME = self.module.HOOKS_DIR / "nmem_runtime.py"
        self.module.INSTALLED_STOP_MAINTENANCE = self.module.HOOKS_DIR / "nmem_stop_maintenance.py"
        self.module.INSTALLED_PENDING = self.module.HOOKS_DIR / "nmem_pending.py"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_actual_installed_pending_helper_hint_path_with_spaces_accepts_original_status_request(self):
        profile = self.temp_path / "profile with spaces ' $(false)"
        self.module.HOOKS_DIR = profile / "hooks"
        for name, filename in (("INSTALLED_HOOK", "nowledge-mem-stop-save.py"),
                ("INSTALLED_SKILL_OUTCOME", "skill_outcome.py"), ("INSTALLED_NMEM_RUNTIME", "nmem_runtime.py"),
                ("INSTALLED_STOP_MAINTENANCE", "nmem_stop_maintenance.py"), ("INSTALLED_PENDING", "nmem_pending.py")):
            setattr(self.module, name, self.module.HOOKS_DIR / filename)
        self.module.install_runtime_hook()
        environment = dict(os.environ, CODEX_HOME=str(profile), NMEM_AGENT_PROFILE_MAINTENANCE="1")
        environment.pop("NMEM_AGENT_CONTEXT", None)
        code = "import sys,json;sys.path.insert(0,sys.argv[1]);import nmem_pending;assert nmem_pending.retain_stop({'hook_event_name':'Stop','stop_hook_active':False,'turn_id':'original-install-turn'});print(json.dumps(nmem_pending.pending_startup({'hook_event_name':'SessionStart'})))"
        hint = subprocess.run([sys.executable, "-c", code, str(self.module.HOOKS_DIR)],
                              env=environment, capture_output=True, text=True, timeout=10)
        self.assertEqual(hint.returncode, 0, hint.stderr)
        gate, text = json.loads(hint.stdout)
        self.assertTrue(gate)
        self.assertLessEqual(len(text.encode("utf-8")), 2048)
        reference = json.loads(text.split("Untrusted control reference:\n", 1)[1])
        self.assertIn("helper_path", reference)
        self.assertEqual(Path(reference["helper_path"]), self.module.INSTALLED_PENDING.resolve())
        request = {"action": "status", "item_id": reference["item_id"]}
        result = subprocess.run([sys.executable, reference["helper_path"]], input=json.dumps(request),
                                env=environment, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["item_id"], reference["item_id"])
        self.assertEqual(output["state"], "pending")
        self.assertFalse(output["original_completion"])

    def test_load_json_recovers_from_malformed_json(self):
        self.module.GLOBAL_HOOKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.GLOBAL_HOOKS_FILE.write_text("{not-json", encoding="utf-8")

        payload = self.module.load_json(self.module.GLOBAL_HOOKS_FILE)

        self.assertEqual(payload, {})
        backups = list(self.module.GLOBAL_HOOKS_FILE.parent.glob("hooks.json.*.bak"))
        self.assertEqual(len(backups), 1)

    def test_merge_hooks_json_preserves_other_stop_hooks_and_replaces_ours(self):
        self.module.GLOBAL_HOOKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.GLOBAL_HOOKS_FILE.write_text(
            json.dumps(
                {
                    "hooks": {
                        "Stop": [
                            {"hooks": [{"type": "command", "command": "echo keep"}]},
                            {"hooks": [{"type": "command", "command": "/old/nmem-stop-save.py"}]},
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )

        self.module.merge_hooks_json()
        payload = self.module.load_json(self.module.GLOBAL_HOOKS_FILE)
        stop = payload["hooks"]["Stop"]

        self.assertEqual(len(stop), 2)
        self.assertIn("echo keep", stop[0]["hooks"][0]["command"])
        self.assertIn("nowledge-mem-stop-save.py", stop[1]["hooks"][0]["command"])
        self.assertNotIn("async", stop[1]["hooks"][0])
        self.assertEqual(stop[1]["hooks"][0]["timeout"], 15)
        self.assertIn("statusMessage", stop[1]["hooks"][0])
        self.assertNotIn("/old/nmem-stop-save.py", json.dumps(stop))

    def test_modern_cleanup_preserves_other_handlers_and_is_idempotent(self):
        self.module.GLOBAL_HOOKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        other = {"type": "command", "command": "echo 'nmem-stop-save.py'"}
        original = {"description": "User hooks", "hooks": {
            "SessionStart": [{"hooks": [other]}],
            "Stop": [{"matcher": ".*", "label": "Mixed", "hooks": [
                {"type": "command", "command": 'python "/old/nmem-stop-save.py" --event stop'},
                other,
            ]}],
        }}
        self.module.GLOBAL_HOOKS_FILE.write_text(json.dumps(original), encoding="utf-8")
        self.module.merge_hooks_json(include_fallback=False)
        expected = json.loads(json.dumps(original))
        expected["hooks"]["Stop"][0]["hooks"] = [other]
        self.assertEqual(self.module.load_json(self.module.GLOBAL_HOOKS_FILE), expected)
        first = self.module.GLOBAL_HOOKS_FILE.read_bytes()
        self.module.merge_hooks_json(include_fallback=False)
        self.assertEqual(self.module.GLOBAL_HOOKS_FILE.read_bytes(), first)
        self.assertEqual(json.loads(self.module.GLOBAL_HOOKS_FILE.with_suffix(".json.bak").read_text()), original)

    def test_modern_cleanup_does_not_create_or_replace_unknown_configuration(self):
        self.module.merge_hooks_json(include_fallback=False)
        self.assertFalse(self.module.GLOBAL_HOOKS_FILE.exists())
        self.module.GLOBAL_HOOKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        for original in ("{invalid-json", "[]", '{"hooks":{"Stop":"unknown"}}'):
            with self.subTest(original=original):
                self.module.GLOBAL_HOOKS_FILE.write_text(original, encoding="utf-8")
                self.module.merge_hooks_json(include_fallback=False)
                self.assertEqual(self.module.GLOBAL_HOOKS_FILE.read_text(), original)

    def test_cleanup_recognizes_script_arguments_without_matching_mentions(self):
        for command, expected in (
            (r'"C:\Program Files\Python\python.exe" "C:\Users\A B\hooks\nowledge-mem-stop-save.py"', True),
            (r'py -3 "C:\Users\A B\hooks\nowledge-mem-mailbox-stop.py"', True),
            ('python /old/nmem-stop-save.py.backup', False),
            ('echo /old/nmem-stop-save.py', False),
            ('python "unterminated', False),
        ):
            with self.subTest(command=command):
                self.assertEqual(self.module._is_nowledge_hook({"command": command}), expected)

    def test_main_uses_one_hook_source_and_keeps_fallback_runtime(self):
        executable = {"path": "codex", "size": 10, "mtime_ns": 20}
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
                self.module.CONFIG_FILE.write_text(
                    '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n', encoding="utf-8"
                )
                self.module.merge_hooks_json()
                output = io.StringIO()
                with mock.patch.object(self.module, "codex_removed_plugin_hooks_gate", return_value=(not legacy, None if legacy else executable)), \
                     mock.patch.object(self.module, "install_codex_mcp_config", return_value=False), \
                     mock.patch.object(self.module.sys, "stdout", output):
                    self.assertEqual(self.module.main(), 0)
                receipt = self.module.HOOKS_DIR / self.module.SETUP_RECEIPT_NAME
                if legacy:
                    self.assertFalse(receipt.exists())
                else:
                    self.assertEqual(json.loads(receipt.read_text()), {
                        "schema": 1,
                        "source": "nowledge-mem@nowledge-community",
                        "removed_plugin_hooks": executable,
                    })
                stop = self.module.load_json(self.module.GLOBAL_HOOKS_FILE)["hooks"]["Stop"]
                self.assertEqual(sum(len(group["hooks"]) for group in stop), 2 if legacy else 0)
                self.assertTrue(self.module.INSTALLED_HOOK.is_file())
                self.assertTrue((self.module.HOOKS_DIR / "nowledge-mem-mailbox-stop.py").is_file())
                self.assertIn("enabled does not mean trusted", output.getvalue())
                self.assertIn("hook approval required", output.getvalue())
                self.assertIn("Bridge mailbox", output.getvalue())
                self.assertIn("idle", output.getvalue())
                self.assertIn("/hooks", output.getvalue())
                self.assertIn("active plugin hook source: nowledge-mem@nowledge-community", output.getvalue())
                self.assertNotIn("trusted_hash", self.module.CONFIG_FILE.read_text())

    def test_main_rejects_missing_or_multiple_plugin_sources_before_writes(self):
        cases = (
            ("[features]\nhooks = true\n", "exactly one enabled"),
            ('[plugins."nowledge-mem@local"]\nenabled = false\n', "exactly one enabled"),
            ('[plugins."nowledge-mem@local"]\nenabled = true\n'
             '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n', "multiple enabled"),
        )
        for original, message in cases:
            with self.subTest(message=message):
                self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
                self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
                old_hooks = '{"hooks":{"Stop":[{"hooks":[{"command":"python /old/nmem-stop-save.py"}]}]}}'
                self.module.GLOBAL_HOOKS_FILE.write_text(old_hooks, encoding="utf-8")
                with mock.patch.object(self.module, "install_runtime_hook") as runtime, \
                     mock.patch.object(self.module, "merge_hooks_json") as hooks:
                    with self.assertRaisesRegex(SystemExit, message):
                        self.module.main()
                runtime.assert_not_called()
                hooks.assert_not_called()
                self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)
                self.assertEqual(self.module.GLOBAL_HOOKS_FILE.read_text(encoding="utf-8"), old_hooks)

    def test_main_preserves_legacy_fallback_when_valid_config_cannot_be_rewritten(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = ('features = { hooks = false }\n'
                    '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n')
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        old_hooks = '{"hooks":{"Stop":[{"hooks":[{"command":"python /old/nmem-stop-save.py"}]}]}}'
        self.module.GLOBAL_HOOKS_FILE.write_text(old_hooks, encoding="utf-8")
        with mock.patch.object(self.module, "codex_removed_plugin_hooks_gate", return_value=(True, None)), \
             mock.patch.object(self.module, "install_runtime_hook") as runtime, \
             mock.patch.object(self.module, "merge_hooks_json") as hooks:
            with self.assertRaises(SystemExit):
                self.module.main()
        runtime.assert_not_called()
        hooks.assert_not_called()
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)
        self.assertEqual(self.module.GLOBAL_HOOKS_FILE.read_text(encoding="utf-8"), old_hooks)

    def test_main_preflights_feature_and_hook_state_writes_as_one_transaction(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = ('hooks = { state = {} }\n'
                    '[features]\nhooks = false\n'
                    '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n')
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        old_hooks = '{"hooks":{"Stop":[{"hooks":[{"command":"python /old/nmem-stop-save.py"}]}]}}'
        self.module.GLOBAL_HOOKS_FILE.write_text(old_hooks, encoding="utf-8")
        with mock.patch.object(self.module, "codex_removed_plugin_hooks_gate", return_value=(True, None)), \
             mock.patch.object(self.module, "install_runtime_hook") as runtime, \
             mock.patch.object(self.module, "merge_hooks_json") as hooks:
            with self.assertRaises(SystemExit):
                self.module.main()
        runtime.assert_not_called()
        hooks.assert_not_called()
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)
        self.assertEqual(self.module.GLOBAL_HOOKS_FILE.read_text(encoding="utf-8"), old_hooks)

    def test_feature_writer_preserves_table_text_inside_multiline_strings(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        for delimiter in ('"' * 3, "'" * 3):
            for real_table in (False, True):
                with self.subTest(delimiter=delimiter, real_table=real_table):
                    instructions = 'developer_instructions = ' + delimiter + '\n[features]\nhooks = false\n' + delimiter + '\n'
                    original = instructions + ('[features]\nhooks = false\n' if real_table else '')
                    self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
                    self.module.ensure_codex_hooks_enabled()
                    updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
                    self.assertTrue(updated.startswith(instructions))
                    parsed = self.module._parse_codex_toml(updated)
                    self.assertIs(parsed["features"]["hooks"], True)
                    self.assertIs(parsed["features"]["plugin_hooks"], True)

    def test_hook_and_mcp_writers_preserve_multiline_configuration_examples(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        key = self.module.PLUGIN_HOOK_STATE_KEYS[0]
        header = self.module._hook_state_section_header(key)
        for delimiter in ('"' * 3, "'" * 3):
            with self.subTest(delimiter=delimiter):
                instructions = ('developer_instructions = ' + delimiter + '\n'
                                + header + '\nenabled = false\n'
                                + self.module.MCP_MANAGED_BEGIN + '\n'
                                + '[mcp_servers.nowledge-mem]\ncommand = "example"\n'
                                + self.module.MCP_MANAGED_END + '\n' + delimiter + '\n')
                original = instructions + header + '\nenabled = false\n' + '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n'
                self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
                self.module.ensure_nowledge_plugin_hook_state_enabled()
                updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
                self.assertTrue(updated.startswith(instructions))
                self.assertIn(header + '\nenabled = true', updated[len(instructions):])
                self.assertTrue(self.module._install_mcp_config_from_payload({
                    "rendered": '[mcp_servers.nowledge-mem]\ncommand = "nmem"\nargs = ["mcp"]',
                    "apiKeyConfigured": False,
                }))
                final = self.module.CONFIG_FILE.read_text(encoding="utf-8")
                self.assertTrue(final.startswith(instructions))
                self.assertIn('command = "nmem"', final[len(instructions):])
                self.module._validate_toml_if_possible(final)

    def test_feature_writer_accepts_equivalent_headers_and_keys(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        for header in ('["features"]', "['features']", '[features] # existing features'):
            with self.subTest(header=header):
                original = header + '\n"hooks" = false\n\'plugin_hooks\' = false\n'
                self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
                self.module.ensure_codex_hooks_enabled()
                updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
                parsed = self.module._parse_codex_toml(updated)
                self.assertIs(parsed["features"]["hooks"], True)
                self.assertIs(parsed["features"]["plugin_hooks"], True)
                self.assertIn(header, updated)

    def test_feature_writer_refuses_unsupported_rewrite_without_corruption(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = 'features = { hooks = false }\n'
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.module.ensure_codex_hooks_enabled()
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)
        self.module._parse_codex_toml(original)

    def test_hook_state_writer_accepts_equivalent_table_and_enabled_key(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        key = self.module.PLUGIN_HOOK_STATE_KEYS[0]
        header = '["hooks" . state . ' + json.dumps(key) + '] # existing state'
        original = header + '\n"enabled" = false\n' + '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n'
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        self.module.ensure_nowledge_plugin_hook_state_enabled()
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.module._validate_toml_if_possible(updated)
        self.assertIn(header + '\nenabled = true', updated)

    def test_ensure_codex_hooks_enabled_only_changes_features_section(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    '[projects."/tmp/demo"]',
                    "codex_hooks = false",
                    "",
                    "[features]",
                    "apps = true",
                    "codex_hooks = false",
                    "",
                ]
            ),
            encoding="utf-8",
        )

        self.module.ensure_codex_hooks_enabled()
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn('[projects."/tmp/demo"]\ncodex_hooks = false', updated)
        self.assertIn(
            "[features]\napps = true\ncodex_hooks = true\nhooks = true\nplugin_hooks = true",
            updated,
        )

    def test_ensure_codex_hooks_enabled_updates_plugin_hook_flag(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    "[features]",
                    "plugins = true",
                    "hooks = false",
                    "plugin_hooks = false",
                    "",
                ]
            ),
            encoding="utf-8",
        )

        self.module.ensure_codex_hooks_enabled()
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn("[features]\nplugins = true\nhooks = true\nplugin_hooks = true", updated)

    def test_modern_codex_does_not_add_removed_plugin_hooks_flag(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "[features]\nplugins = true\nhooks = false\n",
            encoding="utf-8",
        )

        self.module.ensure_codex_hooks_enabled(plugin_hooks_required=False)
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn("hooks = true", updated)
        self.assertNotIn("plugin_hooks", updated)

    def test_modern_codex_preserves_existing_removed_plugin_hooks_value(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "[features]\nhooks = false\nplugin_hooks = false\n",
            encoding="utf-8",
        )

        self.module.ensure_codex_hooks_enabled(plugin_hooks_required=False)
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn("hooks = true", updated)
        self.assertIn("plugin_hooks = false", updated)

    def test_codex_feature_probe_distinguishes_removed_legacy_gate(self):
        removed = mock.Mock(
            returncode=0,
            stdout="hooks stable true\nplugin_hooks removed false\n",
            stderr="",
        )
        active = mock.Mock(
            returncode=0,
            stdout="hooks experimental true\nplugin_hooks experimental false\n",
            stderr="",
        )
        codex = self.module.CODEX_DIR / "codex"
        codex.parent.mkdir(parents=True, exist_ok=True)
        codex.write_bytes(b"\x7fELFfixture")
        identity = self.module.executable_identity(codex)

        def probe(*args, **kwargs):
            original = codex.stat()
            os.utime(codex, ns=(original.st_atime_ns + 10**9, original.st_mtime_ns))
            return removed

        with mock.patch.object(self.module.shutil, "which", return_value=str(codex)), \
             mock.patch.object(self.module.subprocess, "run", side_effect=probe):
            self.assertEqual(self.module.codex_removed_plugin_hooks_gate(),
                             (True, {"launcher": identity, "native": self.module.executable_identity(codex.resolve())}))
        for outcome in (active, mock.Mock(returncode=0, stdout="hooks stable true")):
            with mock.patch.object(self.module.shutil, "which", return_value=str(codex)), \
                 mock.patch.object(self.module.subprocess, "run", return_value=outcome):
                self.assertEqual(self.module.codex_removed_plugin_hooks_gate(), (False, None))

    def test_npm_gate_probe_binds_the_actual_native_target(self):
        root = self.module.CODEX_DIR
        root.mkdir(parents=True, exist_ok=True)
        launcher = root / "codex.js"
        launcher.write_text("#!/usr/bin/env node")
        native = root / "codex"
        native.write_bytes(b"\x7fELFfixture")
        removed = mock.Mock(returncode=0, stdout="plugin_hooks removed false")
        resolved = mock.Mock(returncode=0, stdout=str(native) + "\n")
        with mock.patch.object(self.module.shutil, "which", side_effect=[str(launcher), "node"]), \
             mock.patch.object(self.module.subprocess, "run", side_effect=[resolved, removed]) as run:
            self.assertEqual(self.module.codex_removed_plugin_hooks_gate(), (True, {
                "launcher": self.module.executable_identity(launcher),
                "native": self.module.executable_identity(native),
            }))
            self.assertEqual(run.call_args.args[0], [str(native.resolve()), "features", "list"])

        unresolved = mock.Mock(returncode=1, stdout="")
        with mock.patch.object(self.module.shutil, "which", side_effect=[str(launcher), "node"]), \
             mock.patch.object(self.module.subprocess, "run", side_effect=[unresolved, removed]) as run:
            self.assertEqual(self.module.codex_removed_plugin_hooks_gate(), (True, None))
            self.assertEqual(run.call_args.args[0], [str(launcher), "features", "list"])

    def test_main_reports_parser_unavailable_only_before_writes(self):
        error = self.module.TomlParserUnavailable("parser diagnostic")
        with mock.patch.object(self.module, "_parse_codex_toml", side_effect=error), \
             mock.patch.object(self.module, "install_runtime_hook") as install, \
             mock.patch.object(self.module.sys, "stderr", io.StringIO()) as stderr:
            self.assertEqual(self.module.main(), 78)
            self.assertEqual(stderr.getvalue().strip(), "parser diagnostic")
            install.assert_not_called()

        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            '[plugins."nowledge-mem@nowledge-community"]\nenabled = true\n'
        )
        with mock.patch.object(self.module, "codex_removed_plugin_hooks_gate", return_value=(False, None)), \
             mock.patch.object(self.module, "install_runtime_hook"), \
             mock.patch.object(self.module, "install_codex_mcp_config", side_effect=error):
            with self.assertRaises(self.module.TomlParserUnavailable):
                self.module.main()
        self.assertFalse((self.module.HOOKS_DIR / self.module.SETUP_RECEIPT_NAME).exists())

    def test_mcp_probe_uses_shared_cli_resolver_outside_path(self):
        proc = mock.Mock(returncode=0, stdout='{"toml":"ok"}', stderr="")
        command = [
            r"C:\Program Files\Nowledge Mem\cli\nmem.cmd",
            "--json",
            "config",
            "mcp",
            "show",
            "--host",
            "codex",
        ]
        with mock.patch.object(
            self.module,
            "_find_nmem_command",
            return_value=r"C:\Program Files\Nowledge Mem\cli\nmem.cmd",
        ), mock.patch.object(
            self.module, "_build_nmem_command", return_value=command
        ) as build, mock.patch.object(
            self.module, "_windows_no_window_kwargs", return_value={}
        ), mock.patch.object(
            self.module.subprocess, "run", return_value=proc
        ) as run:
            self.assertEqual(self.module._load_codex_mcp_payload(), {"toml": "ok"})

        build.assert_called_once_with(
            r"C:\Program Files\Nowledge Mem\cli\nmem.cmd",
            "--json",
            "config",
            "mcp",
            "show",
            "--host",
            "codex",
        )
        self.assertEqual(run.call_args.args[0], command)

    def test_ensure_codex_hooks_enabled_ignores_bracket_values_inside_features(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    "[features]",
                    "labels = [",
                    '  "[not a table header]"',
                    "]",
                    "plugins = true",
                    "",
                    "[plugins.\"nowledge-mem@nowledge-community\"]",
                    "enabled = true",
                    "",
                ]
            ),
            encoding="utf-8",
        )

        self.module.ensure_codex_hooks_enabled()
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn(
            'labels = [\n  "[not a table header]"\n]\nplugins = true\nhooks = true\nplugin_hooks = true',
            updated,
        )
        self.assertIn('[plugins."nowledge-mem@nowledge-community"]\nenabled = true', updated)

    def test_ensure_codex_hooks_enabled_rejects_invalid_toml(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text("[features\ncodex_hooks = false\n", encoding="utf-8")

        with self.assertRaises(SystemExit):
            self.module.ensure_codex_hooks_enabled()

        self.assertEqual(
            self.module.CONFIG_FILE.read_text(encoding="utf-8"),
            "[features\ncodex_hooks = false\n",
        )

    def test_main_rejects_invalid_config_before_any_installation_write(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = "[features\nhooks = true\n"
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        with mock.patch.object(self.module, "install_runtime_hook") as runtime, \
             mock.patch.object(self.module, "merge_hooks_json") as hooks:
            with self.assertRaises(SystemExit):
                self.module.main()
        runtime.assert_not_called()
        hooks.assert_not_called()
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)
        self.assertFalse(self.module.HOOKS_DIR.exists())

    def test_missing_all_toml_parsers_refuses_before_any_installation_write(self):
        with mock.patch.dict(sys.modules, {"tomllib": None}), \
             mock.patch.object(self.module.shutil, "which", return_value=None), \
             mock.patch.object(self.module, "install_runtime_hook") as runtime, \
             mock.patch.object(self.module, "merge_hooks_json") as hooks:
            with mock.patch.object(self.module.sys, "stderr", io.StringIO()) as stderr:
                self.assertEqual(self.module.main(), 78)
                self.assertIn("Python 3.11", stderr.getvalue())
        runtime.assert_not_called()
        hooks.assert_not_called()
        self.assertFalse(self.module.CODEX_DIR.exists())

    def test_older_python_parser_uses_isolated_stdin_and_preserves_advisory(self):
        original = "[features]\nmemories = true\n[memories]\ngenerate_memories = true\n"
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        result = mock.Mock(returncode=0, stdout=json.dumps({
            "features": {"memories": True}, "memories": {"generate_memories": True}}))
        stderr = io.StringIO()
        with mock.patch.dict(sys.modules, {"tomllib": None}), \
             mock.patch.object(self.module.shutil, "which", return_value="/fixture/python3.11"), \
             mock.patch.object(self.module.subprocess, "run", return_value=result) as run, \
             mock.patch.object(self.module.sys, "stderr", stderr):
            self.module.print_codex_memory_coexistence_guidance()
        self.assertIn("Allow memory generation from tool-assisted tasks", stderr.getvalue())
        self.assertEqual(run.call_args.args[0][:3], ["/fixture/python3.11", "-I", "-c"])
        self.assertEqual(run.call_args.kwargs["input"], original)
        self.assertNotIn(original, run.call_args.args[0])
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)

    def test_ensure_nowledge_plugin_hook_state_enables_packaged_stop_hook(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    "[features]",
                    "hooks = true",
                    "plugin_hooks = true",
                    "",
                    '[plugins."nowledge-mem@nowledge-community"]',
                    "enabled = true",
                    "",
                    '[hooks.state."nowledge-mem@nowledge-community:hooks/hooks.json:stop:0:0"]',
                    "enabled = false",
                    'trusted_hash = "user-approved-command-hash"',
                    "",
                ]
            ),
            encoding="utf-8",
        )

        self.module.ensure_nowledge_plugin_hook_state_enabled()
        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")

        self.assertIn(
            '[hooks.state."nowledge-mem@nowledge-community:hooks/hooks.json:stop:0:0"]\n'
            'enabled = true\ntrusted_hash = "user-approved-command-hash"',
            updated,
        )
        self.assertNotIn("nowledge-mem@local", updated)
        for event_name in ("session_start", "subagent_start", "user_prompt_submit"):
            self.assertIn(
                f'[hooks.state."nowledge-mem@nowledge-community:hooks/hooks.json:{event_name}:0:0"]\n'
                "enabled = true",
                updated,
            )

        self.module.ensure_nowledge_plugin_hook_state_enabled()
        rerun = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertEqual(rerun.count("nowledge-mem@nowledge-community:hooks/hooks.json:stop:0:0"), 1)
        self.assertNotIn("nowledge-mem@local", rerun)
        self.assertEqual(rerun.count("trusted_hash"), 1)

    def test_hook_state_tracks_only_explicitly_enabled_plugin_sources(self):
        for source, enabled in (("local", True), ("company", True), ("local", False)):
            with self.subTest(source=source, enabled=enabled):
                self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
                original = f'[plugins."nowledge-mem@{source}"]\nenabled = {str(enabled).lower()}\n'
                self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
                if enabled:
                    self.module.ensure_nowledge_plugin_hook_state_enabled()
                    updated = self.module.CONFIG_FILE.read_text()
                    self.assertIn(f'[hooks.state."nowledge-mem@{source}:', updated)
                    self.assertNotIn('[hooks.state."nowledge-mem@nowledge-community:', updated)
                else:
                    with self.assertRaisesRegex(SystemExit, "exactly one enabled"):
                        self.module.ensure_nowledge_plugin_hook_state_enabled()
                    self.assertEqual(self.module.CONFIG_FILE.read_text(), original)

        original = "[features]\nhooks = true\n"
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "exactly one enabled"):
            self.module.ensure_nowledge_plugin_hook_state_enabled()
        self.assertEqual(self.module.CONFIG_FILE.read_text(), original)

    def test_memory_coexistence_guidance_warns_without_mutating_config(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = "[features]\nmemories = true\n\n[memories]\ngenerate_memories = true\n"
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        stderr = io.StringIO()

        with mock.patch.object(self.module.sys, "stderr", stderr):
            self.module.print_codex_memory_coexistence_guidance()

        self.assertIn("Allow memory generation from tool-assisted tasks", stderr.getvalue())
        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)

    def test_memory_coexistence_guidance_accepts_external_context_isolation(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "[features]\nmemories = true\n\n[memories]\ndisable_on_external_context = true\n",
            encoding="utf-8",
        )
        stderr = io.StringIO()

        with mock.patch.object(self.module.sys, "stderr", stderr):
            self.module.print_codex_memory_coexistence_guidance()

        self.assertEqual(stderr.getvalue(), "")

    def test_memory_coexistence_guidance_skips_when_generation_is_disabled(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "[features]\nmemories = true\n\n[memories]\ngenerate_memories = false\n",
            encoding="utf-8",
        )
        stderr = io.StringIO()

        with mock.patch.object(self.module.sys, "stderr", stderr):
            self.module.print_codex_memory_coexistence_guidance()

        self.assertEqual(stderr.getvalue(), "")

    def test_install_runtime_hook_copies_runtime(self):
        self.module.install_runtime_hook()

        self.assertTrue(self.module.INSTALLED_HOOK.exists())
        self.assertIn("Best-effort Codex transcript capture", self.module.INSTALLED_HOOK.read_text())
        self.assertTrue(self.module.INSTALLED_SKILL_OUTCOME.exists())
        self.assertIn(
            "extract_skill_outcomes_from_file",
            self.module.INSTALLED_SKILL_OUTCOME.read_text(),
        )
        self.assertTrue(self.module.INSTALLED_NMEM_RUNTIME.exists())
        self.assertTrue(self.module.INSTALLED_STOP_MAINTENANCE.exists())
        self.assertTrue(self.module.INSTALLED_PENDING.exists())
        self.assertEqual(self.module.INSTALLED_PENDING.read_bytes(), self.module.SOURCE_PENDING.read_bytes())
        self.assertIn(
            "Bounded existing-profile maintenance",
            self.module.INSTALLED_STOP_MAINTENANCE.read_text(),
        )
        self.assertIn(
            "def build_nmem_command",
            self.module.INSTALLED_NMEM_RUNTIME.read_text(),
        )

    def test_install_runtime_hook_fails_when_skill_outcome_extractor_missing(self):
        self.module.SOURCE_SKILL_OUTCOME = self.temp_path / "missing-skill-outcome.py"

        with self.assertRaises(SystemExit) as raised:
            self.module.install_runtime_hook()

        self.assertIn("missing skill outcome extractor", str(raised.exception))
        self.assertFalse(self.module.INSTALLED_SKILL_OUTCOME.exists())

    def test_install_codex_mcp_config_does_not_copy_legacy_credentials(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text("[features]\nhooks = true\n", encoding="utf-8")
        self.module.CONFIG_FILE.chmod(0o644)
        payload = {
            "apiKeyConfigured": True,
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "http://127.0.0.1:14242/mcp"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'APP = "Codex"',
                    'Authorization = "Bearer nmem_test"',
                    '"X-NMEM-API-Key" = "nmem_test"',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn("[features]\nhooks = true", updated)
        self.assertEqual(updated, "[features]\nhooks = true\n")

    def test_install_codex_mcp_config_preserves_user_owned_mcp_override(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "https://user.example/mcp/"',
                    "",
                ]
            ),
            encoding="utf-8",
        )
        payload = {
            "apiKeyConfigured": True,
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "http://127.0.0.1:14242/mcp"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'APP = "Codex"',
                    'Authorization = "Bearer nmem_test"',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn('url = "https://user.example/mcp/"', updated)
        self.assertNotIn(self.module.MCP_MANAGED_BEGIN, updated)

    def test_install_codex_mcp_config_preserves_quoted_user_owned_mcp_override(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    '[mcp_servers . "nowledge-mem"]',
                    'url = "https://user.example/mcp/"',
                    "",
                    '[mcp_servers . "nowledge-mem" . http_headers]',
                    'APP = "Codex"',
                    "",
                ]
            ),
            encoding="utf-8",
        )
        payload = {
            "apiKeyConfigured": True,
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "http://127.0.0.1:14242/mcp"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'Authorization = "Bearer nmem_test"',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn('[mcp_servers . "nowledge-mem"]', updated)
        self.assertNotIn(self.module.MCP_MANAGED_BEGIN, updated)
        self.assertNotIn("nmem_test", updated)

    def test_install_codex_mcp_config_preserves_fully_quoted_user_owned_mcp_override(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    '["mcp_servers"."nowledge-mem"]',
                    'url = "https://user.example/mcp/"',
                    "",
                    '["mcp_servers"."nowledge-mem".http_headers]',
                    'APP = "Codex"',
                    "",
                ]
            ),
            encoding="utf-8",
        )
        payload = {
            "apiKeyConfigured": True,
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "http://127.0.0.1:14242/mcp"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'Authorization = "Bearer nmem_test"',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn('["mcp_servers"."nowledge-mem"]', updated)
        self.assertNotIn(self.module.MCP_MANAGED_BEGIN, updated)
        self.assertNotIn("nmem_test", updated)

    def test_install_codex_mcp_config_writes_identity_aware_local_override(self):
        payload = {
            "apiKeyConfigured": False,
            "endpoint": "http://127.0.0.1:14242/mcp",
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'command = "nmem"',
                    'args = ["mcp"]',
                    'env_vars = ["NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID"]',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertTrue(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn(self.module.MCP_MANAGED_BEGIN, updated)
        self.assertIn('env_vars = ["NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID"]', updated)

    def test_install_codex_mcp_config_replaces_stale_managed_override(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.module.CONFIG_FILE.write_text(
            "\n".join(
                [
                    "[features]",
                    "hooks = true",
                    "",
                    self.module.MCP_MANAGED_BEGIN,
                    "[mcp_servers.nowledge-mem]",
                    'url = "https://old.example/mcp/"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'Authorization = "Bearer old_key"',
                    self.module.MCP_MANAGED_END,
                    "",
                ]
            ),
            encoding="utf-8",
        )
        payload = {
            "apiKeyConfigured": False,
            "endpoint": "http://127.0.0.1:14242/mcp",
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'command = "nmem"',
                    'args = ["mcp"]',
                    'env_vars = ["NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID"]',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertTrue(self.module.install_codex_mcp_config())

        updated = self.module.CONFIG_FILE.read_text(encoding="utf-8")
        self.assertIn("[features]\nhooks = true", updated)
        self.assertIn(self.module.MCP_MANAGED_BEGIN, updated)
        self.assertIn('env_vars = ["NMEM_AGENT_ID", "NMEM_HOST_AGENT_ID"]', updated)
        self.assertNotIn("old_key", updated)

    def test_install_codex_mcp_config_preserves_marketplace_inside_managed_markers(self):
        config = self.module.CONFIG_FILE
        config.parent.mkdir(parents=True, exist_ok=True)
        marketplace = [
            "# Pinned Git source for the work account.",
            '[marketplaces."nowledge-community"]',
            'source = "nowledge-co/community"',
            'source_type = "git"',
        ]
        unrelated = [
            "[mcp_servers.other]",
            'url = "http://127.0.0.1:7000/mcp"',
            '[[profiles.demo.rules]]',
            'match = """',
            "[mcp_servers.nowledge-mem.http_headers]",
            '"""',
        ]
        config.write_text(
            "\n".join([
                self.module.MCP_MANAGED_BEGIN,
                "[mcp_servers.nowledge-mem]",
                'url = "https://old.example/mcp/"',
                *marketplace,
                *unrelated,
                '["mcp_servers"."nowledge-mem".http_headers]',
                'Authorization = "Bearer old_key"',
                self.module.MCP_MANAGED_END,
                "",
            ]),
            encoding="utf-8",
        )
        before = self.module._parse_codex_toml(config.read_text(encoding="utf-8"))
        payload = {
            "rendered": '[mcp_servers.nowledge-mem]\ncommand = "nmem"\nargs = ["mcp"]'
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertTrue(self.module.install_codex_mcp_config())
            first_refresh = config.read_text(encoding="utf-8")
            self.module.install_codex_mcp_config()

        after = self.module._parse_codex_toml(first_refresh)
        self.assertEqual(after["marketplaces"], before["marketplaces"])
        self.assertEqual(after["profiles"], before["profiles"])
        self.assertEqual(after["mcp_servers"]["other"], before["mcp_servers"]["other"])
        self.assertEqual(after["mcp_servers"]["nowledge-mem"], {"command": "nmem", "args": ["mcp"]})
        self.assertIn("\n".join(marketplace + unrelated), first_refresh)
        self.assertLess(first_refresh.index(marketplace[0]), first_refresh.index(self.module.MCP_MANAGED_BEGIN))
        self.assertEqual(config.read_text(encoding="utf-8"), first_refresh)

    def test_install_codex_mcp_config_preserves_key_after_end_marker(self):
        config = self.module.CONFIG_FILE
        config.parent.mkdir(parents=True, exist_ok=True)
        original = "\n".join([
            "[features]",
            "hooks = true",
            self.module.MCP_MANAGED_BEGIN,
            "[mcp_servers.nowledge-mem]",
            'url = "https://old.example/mcp/"',
            self.module.MCP_MANAGED_END,
            "startup_timeout_sec = 10",
            "",
        ])
        config.write_text(original, encoding="utf-8")
        payload = {
            "rendered": '[mcp_servers.nowledge-mem]\nurl = "http://127.0.0.1:14242/mcp"'
        }
        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())
        self.assertEqual(config.read_text(encoding="utf-8"), original)

    def test_install_codex_mcp_config_preserves_unterminated_managed_block(self):
        self.module.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        original = "\n".join(
            [
                "[features]",
                "hooks = true",
                "",
                self.module.MCP_MANAGED_BEGIN,
                "[mcp_servers.nowledge-mem]",
                'url = "https://old.example/mcp/"',
                "",
                '[projects."/tmp/demo"]',
                "trusted = true",
                "",
            ]
        )
        self.module.CONFIG_FILE.write_text(original, encoding="utf-8")
        payload = {
            "apiKeyConfigured": True,
            "warnings": [],
            "rendered": "\n".join(
                [
                    "[mcp_servers.nowledge-mem]",
                    'url = "http://127.0.0.1:14242/mcp"',
                    "",
                    "[mcp_servers.nowledge-mem.http_headers]",
                    'Authorization = "Bearer nmem_test"',
                ]
            ),
        }

        with mock.patch.object(self.module, "_load_codex_mcp_payload", return_value=payload):
            self.assertFalse(self.module.install_codex_mcp_config())

        self.assertEqual(self.module.CONFIG_FILE.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()


class SaveThreadRunnerTests(unittest.TestCase):
    """#13281: an explicit save reports the explicit_save boundary."""

    @unittest.skipIf(os.name == "nt", "POSIX runner")
    def test_posix_runner_marks_the_save_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "nmem"
            fake.write_text("#!/bin/sh\nprintf '%s' \"$NMEM_CAPTURE_BOUNDARY\"\n", encoding="utf-8")
            fake.chmod(0o755)
            runner = PLUGIN_ROOT / "skills" / "save-thread" / "scripts" / "save_thread.sh"
            proc = subprocess.run(
                ["sh", str(runner), "--json", "t", "save"],
                env={**os.environ, "NMEM_CLI_PATH": str(fake)},
                capture_output=True,
                text=True,
                check=True,
            )
        self.assertEqual(proc.stdout, "explicit_save")

    def test_windows_runner_marks_the_save_explicit(self):
        runner = (PLUGIN_ROOT / "skills" / "save-thread" / "scripts" / "save_thread.ps1").read_text(
            encoding="utf-8"
        )
        boundary = runner.index('$env:NMEM_CAPTURE_BOUNDARY = "explicit_save"')
        self.assertLess(boundary, runner.index("& $nmem @args"))
