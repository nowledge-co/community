"""Run the actual prompt hook and its private commands in a disposable Codex home."""

import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest


HOOKS = Path(__file__).resolve().parents[1] / "hooks"
HELPER = HOOKS / "nmem_skill_usage.py"


class UsageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "Codex Home"
        self.env = dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID="s1")

    def invoke(self, *args, status=0):
        result = subprocess.run([sys.executable, "-I", str(HELPER), *args],
                                env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(result.stderr, "")
        if args[0] == "report":
            self.assertEqual(result.stdout, "")
        return result.stdout

    def prompt(self, turn):
        event = dict(hook_event_name="UserPromptSubmit", session_id="s1",
                     turn_id=turn, prompt="secret prompt")
        result = subprocess.run([sys.executable, "-I", str(HOOKS / "nmem-context.py")],
                                env=self.env, input=json.dumps(event), text=True,
                                capture_output=True, check=True, timeout=5)
        data = json.loads(result.stdout)
        self.assertTrue(data["suppressOutput"])
        return data["hookSpecificOutput"]["additionalContext"]

    @unittest.skipIf(os.name == "nt", "POSIX shell parsing")
    def test_prompt_commands(self):
        context = self.prompt("t1")
        report = re.search(r"`([^`]+ report s1 t1) SKILL_ID VERSION NAME`", context)[1]
        query = re.search(r"`([^`]+ list s1)`", context)[1]
        self.assertIn("never for search", context)
        self.assertEqual(json.loads(self.invoke("list", "s1")), [])
        self.assertFalse((self.home / "nowledge-mem").exists())
        self.assertEqual(subprocess.check_output(shlex.split(report) + ["skill_demo", "1", "demo skill"],
                                                 env=self.env), b"")
        rows = json.loads(subprocess.check_output(shlex.split(query), env=self.env))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"], "agent_report")
        self.assertEqual(set(rows[0]), {"source", "host", "name", "skill_id", "version", "session_id",
                                       "turn_id", "recorded_at"})

    def test_replay_and_turn_filter(self):
        for turn, skill, version in [("a", "skill_one", "1"), ("b", "skill_one", "2"),
                                     ("a", "skill_one", "2"), ("a", "skill_two", "1")]:
            self.invoke("report", "s1", turn, skill, version, "demo")
        rows = json.loads(self.invoke("list", "s1", "a"))
        self.assertEqual([(r["skill_id"], r["version"]) for r in rows],
                         [("skill_one", 1), ("skill_two", 1)])
        self.assertEqual(len(json.loads(self.invoke("list", "s1"))), 3)
        self.env["CODEX_THREAD_ID"] = "s2"
        self.invoke("list", "s1", status=2)
        self.assertEqual(json.loads(self.invoke("list", "s2")), [])

    def test_unknown_and_malformed(self):
        for turn in (None, "bad;turn", 123):
            self.assertNotIn("nmem_skill_usage.py", self.prompt(turn))
        for session, turn, skill, version in [
            ("s2", "a", "skill_a", "1"), ("s1", "", "skill_a", "1"),
            ("s1", "a", "SKILL.md", "1"), ("s1", "a", "skill_a", "0")
        ]:
            self.invoke("report", session, turn, skill, version, "demo", status=2)
        self.assertEqual(json.loads(self.invoke("list", "s1")), [])

    def test_storage_failure_is_quiet(self):
        self.home.touch()
        self.invoke("report", "s1", "a", "skill_a", "1", "demo", status=1)
