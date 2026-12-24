import errno
import json
import smoke
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil

import watch
from probe import install
from report import classify, receipt, report, summary


class Watch(unittest.TestCase):
    def test_pr_routes_by_surface_not_actor(self):
        for path, host in (
            ("nowledge-mem-claude-code-plugin/hooks/hooks.json", "claude-code"),
            (".agents/plugins/marketplace.json", "codex-cli"),
            ("tests/agent_compat/dsh/package-lock.json", "deepseek-harness"),
            ("tests/agent_compat/requirements.txt", "openhands"),
            ("tests/agent_compat/pi/package.json", "pi"),
            ("tests/agent_compat/probe.js", "opencode"),
        ):
            self.assertEqual(watch.affected([path], {}), {host})
        self.assertEqual(
            watch.affected(["tests/agent_compat/smoke.py"], {}), set(watch.HOSTS)
        )
        deps = dict(
            watch.baseline("codex-cli"),
            **watch.baseline("opencode"),
            **watch.baseline("claude-code"),
        )
        files = [
            "tests/agent_compat/package.json",
            "tests/agent_compat/package-lock.json",
        ]
        for host in ("claude-code", "opencode", "codex-cli"):
            before = {**deps, watch.HOSTS[host][0]: "0.0.1"}
            self.assertEqual(watch.affected(files, before), {host})
        self.assertEqual(
            watch.affected(files[1:], deps), {"claude-code", "opencode", "codex-cli"}
        )

    def test_share_only_identical_npm_artifacts(self):
        host = "deepseek-harness"
        controls = watch.baseline(host)
        packages = watch.read(watch.HERE / "dsh/package-lock.json")["packages"]
        releases = {p: dict(packages["node_modules/" + p]) for p in controls}
        self.assertTrue(watch.matches_lock(host, controls, releases))
        releases[watch.HOSTS[host][1]]["integrity"] = "different"
        self.assertFalse(watch.matches_lock(host, controls, releases))
        self.assertFalse(
            watch.matches_lock("openhands", watch.baseline("openhands"), {})
        )

    def test_pr_is_offline_and_matrix_is_unique(self):
        with patch("watch.lookup", side_effect=AssertionError("external request")):
            plan = watch.freeze({"pi"})
        self.assertEqual(watch.matrix(plan), [{"host": "pi", "lane": "locked"}])
        with patch("watch.lookup", return_value={"error": "offline"}):
            plan = watch.freeze()
        plan["shared"] = ["pi"]
        lanes = watch.matrix(plan)
        self.assertEqual(len(lanes), 2 * len(watch.HOSTS) - 1)
        self.assertNotIn({"host": "pi", "lane": "latest"}, lanes)
        with tempfile.TemporaryDirectory() as tmp:
            result = report(plan, Path(tmp), "success")
            self.assertIn("pi:incomplete", result["incidents"])

    def test_job_token_is_only_for_initial_github_request(self):
        with (
            patch.dict("os.environ", GH_TOKEN="fixture"),
            patch("urllib.request.urlopen") as fetch,
        ):
            fetch.side_effect = OSError()
            for key in (
                "pi",
                "pypi:bub",
                "agy:linux_amd64",
                "github:NousResearch/hermes-agent",
            ):
                with self.assertRaises(OSError):
                    watch.resolve(key)
                req = fetch.call_args.args[0]
                self.assertNotIn("Authorization", req.headers)
                expected = "Bearer fixture" if key.startswith("github:") else None
                self.assertEqual(req.get_header("Authorization"), expected)

    def test_background_clone_cleanup_does_not_replay_turn(self):
        with (
            patch("smoke.tempfile.TemporaryDirectory") as directory,
            patch("smoke.time.sleep"),
        ):
            cleanup = directory.return_value.cleanup
            cleanup.side_effect = [OSError(errno.ENOTEMPTY, "clone"), None]
            with self.assertRaisesRegex(AssertionError, "turn"):
                with smoke.disposable_home():
                    raise AssertionError("turn")
            self.assertEqual(cleanup.call_count, 2)
            cleanup.side_effect = PermissionError()
            with self.assertRaises(PermissionError), smoke.disposable_home():
                pass

    def test_control(self):
        self.assertEqual(classify("smoke-failed", "pass"), "suspected-upstream")
        self.assertEqual(classify("smoke-failed", "smoke-failed"), "both-failed")
        self.assertEqual(classify("pass", "smoke-failed"), "control-failed")
        for state, expected in [
            ("install-failed", "installation"),
            ("invalid-lock", "installation"),
            ("missing", "incomplete"),
            ("invalid", "incomplete"),
            ("smoke-timeout", "timeout"),
            ("unresolved", "discovery"),
        ]:
            self.assertEqual(classify(state, "pass"), expected)
        self.assertEqual(classify("pass", "pass"), "pass")

    def test_version(self):
        for version in [
            "--global",
            "file:evil",
            "1\n::error::",
            "1/../../",
            "latest",
            None,
        ]:
            with self.assertRaises(ValueError):
                watch.checked(version)

    def test_malformed_and_replayed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            target = folder / "pi-latest/pi-latest.json"
            target.parent.mkdir()

            def check():
                return receipt(folder, "pi", "latest", "correct")

            self.assertEqual(check(), "missing")
            for body in [
                "[]",
                "{",
                " " * 1030,
                json.dumps(dict(plan="old", host="pi", lane="latest", result="pass")),
                json.dumps(
                    dict(
                        plan="correct",
                        host="pi",
                        lane="latest",
                        result="::error::injected",
                    )
                ),
            ]:
                target.write_text(body)
                self.assertEqual(check(), "invalid")

    def test_integrity_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp, patch("probe.HERE", Path(tmp)):
            folder = Path(tmp) / "pi"
            folder.mkdir()
            for name in ["package.json", "package-lock.json"]:
                shutil.copy(watch.HERE / "pi" / name, folder)
            original = (folder / "package.json").read_bytes()
            calls = []
            with self.assertRaisesRegex(ValueError, "mismatch"):
                install(
                    "pi",
                    {watch.HOSTS["pi"][0]: dict(version="9.9.9", integrity="wrong")},
                    lambda *args, **kwargs: calls.append(args),
                )
            self.assertEqual(len(calls), 1)
            self.assertIn("--ignore-scripts", calls[0])
            self.assertEqual(original, (folder / "package.json").read_bytes())

    def test_inventory_and_recovery(self):
        cli, mock = watch.HOSTS["deepseek-harness"]

        def lookup(key, target="latest"):
            if key == mock:
                self.assertEqual(target, "1.2.3-rc.4")
            return dict(version="1.2.3-rc.4")

        with patch("watch.lookup", side_effect=lookup):
            plan = watch.freeze()
        plan["shared"] = ["pi"]
        self.assertIn(mock, plan["releases"])
        for host, key in watch.CHANNELS.items():
            plan["releases"][key] = dict(version=plan["registry"][host])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for host in watch.HOSTS:
                for lane in ["latest", "locked"]:
                    if host == "pi" and lane == "latest":
                        continue
                    name = host + "-" + lane
                    (folder / name).mkdir()
                    (folder / name / (name + ".json")).write_text(
                        json.dumps(
                            dict(
                                host=host,
                                lane=lane,
                                plan=watch.digest(plan),
                                result="pass",
                                log="untrusted",
                            )
                        )
                    )
            good = report(plan, folder, "success")
            self.assertFalse(good["incidents"])
            self.assertIn("same artifact", summary(good))
            self.assertTrue(
                next(row for row in good["rows"] if row["id"] == "pi")["reused_control"]
            )
            self.assertEqual(len(good["rows"]), len(plan["registry"]))
            self.assertNotIn("untrusted", json.dumps(good))
            self.assertIn("No live probe", summary(good))
            broken = report(plan, folder, "failure")
            self.assertEqual(
                report(plan, folder, "failure", broken)["recurring"], ["fixture-suite"]
            )
            self.assertEqual(
                report(plan, folder, "success", broken)["not_repeated"],
                ["fixture-suite"],
            )
            plan["releases"][watch.CHANNELS["pi"]] = dict(version="0.0.0")
            plan["releases"][cli] = dict(error="TimeoutError")
            offline = report(plan, folder, "success")
            self.assertIn("pi:release-drift", offline["incidents"])
            self.assertIn(cli + ":unavailable", offline["incidents"])
