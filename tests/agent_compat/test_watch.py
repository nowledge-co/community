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
        self.assertIn(mock, plan["releases"])
        for host, key in watch.CHANNELS.items():
            plan["releases"][key] = dict(version=plan["registry"][host])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for host in watch.HOSTS:
                for lane in ["latest", "locked"]:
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
