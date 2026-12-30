import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLOUD = ROOT / "nowledge-mem-claude-cloud-plugin"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ClaudeCloud(unittest.TestCase):
    def test_standalone_bundle_matches_registry_without_local_install_offer(self):
        entries = read_json(ROOT / "integrations.json")["integrations"]
        host = next(row for row in entries if row["id"] == "claude-cloud")
        bundle = host["directoryBundle"]
        manifest = read_json(CLOUD / ".claude-plugin/plugin.json")
        self.assertEqual(bundle["directory"], CLOUD.name)
        for key in ("name", "version"):
            self.assertEqual(manifest[key], bundle[key])
        self.assertIn(manifest["version"], (CLOUD / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertEqual(host["threadSave"]["method"], "none")
        self.assertFalse(host["capabilities"]["autoCapture"])
        guide = host["install"]["agentGuide"]
        self.assertNotIn("per-reply original Thread sync", guide["prompt"])
        self.assertNotIn("每次回复时同步", guide["promptZh"])
        local = read_json(ROOT / "nowledge-mem-claude-code-plugin/.claude-plugin/plugin.json")
        self.assertNotEqual(manifest["name"], local["name"])
        market = read_json(ROOT / ".claude-plugin/marketplace.json")
        self.assertNotIn(manifest["name"], [p["name"] for p in market["plugins"]])
        self.assertGreaterEqual(len((CLOUD / "README.md").read_text(encoding="utf-8").split()), 40)

    def test_published_bundle_is_the_cloud_setup_path_and_reads_by_default(self):
        entries = read_json(ROOT / "integrations.json")["integrations"]
        host = next(row for row in entries if row["id"] == "claude-cloud")
        self.assertEqual(host["directoryBundle"]["status"], "published")
        listing = ("https://claude.ai/customize/plugins/id/"
                   "98f66f9c-4e85-4311-968a-0b9e6baf4131%40anthropic-plugin-directory?via=directory")
        guide = host["install"]["agentGuide"]
        for text, app_route, read_only in (
            (guide["prompt"], "For an App workspace", "read-only unless"),
            (guide["promptZh"], "App 工作区则", "按只读连接处理"),
        ):
            self.assertIn(listing, text)
            self.assertLess(text.index(listing), text.index(app_route))
            self.assertIn(read_only, text)

    def test_privacy_and_write_access_guidance(self):
        manifest = read_json(CLOUD / ".claude-plugin/plugin.json")
        readme = (CLOUD / "README.md").read_text(encoding="utf-8")
        policy = "https://mem.nowledge.co/privacy"
        self.assertEqual(manifest["privacyPolicyUrl"], policy)
        self.assertIn(f"[Privacy]({policy})", readme)
        self.assertNotIn("/cloud/privacy", readme)
        for text in (manifest["description"], readme):
            self.assertIn("Saving decisions requires write access", text)
            self.assertIn("Claude chat may connect read-only by default", text)

    def test_bundle_includes_mit_grant_and_disclaimer(self):
        manifest = read_json(CLOUD / ".claude-plugin/plugin.json")
        self.assertEqual(manifest["license"], "MIT")
        notice = " ".join((CLOUD / "LICENSE").read_text(encoding="utf-8").split())
        for clause in ("MIT License", "Nowledge Labs", "Permission is hereby granted, free of charge",
                       "this permission notice shall be included", "WITHOUT WARRANTY OF ANY KIND",
                       "IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE"):
            self.assertIn(clause, notice)

    def test_one_remote_server_and_no_executable_components(self):
        self.assertEqual(read_json(CLOUD / ".mcp.json"), {"mcpServers": {
            "nowledge-mem-cloud": {"type": "http", "url": "https://cloud.nowledge.co/mcp"}
        }})
        manifest = read_json(CLOUD / ".claude-plugin/plugin.json")
        self.assertFalse({"hooks", "mcpServers", "userConfig", "agents"} & manifest.keys())
        expected = {".claude-plugin/plugin.json", ".claude-plugin/icon.png", ".mcp.json",
                    "README.md", "LICENSE", "CHANGELOG.md"}
        expected.update(f"skills/{name}/SKILL.md" for name in ("recall-context", "save-decision"))
        for path in CLOUD.rglob("*"):
            self.assertFalse(path.is_symlink(), path)
        self.assertEqual({p.relative_to(CLOUD).as_posix() for p in CLOUD.rglob("*") if p.is_file()}, expected)

    def test_each_skill_handles_missing_authorization_and_local_coexistence(self):
        entries = read_json(ROOT / "integrations.json")["integrations"]
        bundle = next(row for row in entries if row["id"] == "claude-cloud")["directoryBundle"]
        self.assertCountEqual(bundle["skills"], ["recall-context", "save-decision"])
        for name in bundle["skills"]:
            skill = (CLOUD / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(f"name: {name}\n", skill)
            for marker in ("Connectors", "stop", "local", "space_id", "token"):
                self.assertIn(marker, skill)
            for command in ("sync_thread", "nmem ", "localhost", "127.0.0.1"):
                self.assertNotIn(command, skill)
            if name == "recall-context":
                self.assertNotIn("memory_add", skill)
            else:
                for marker in ("memory_add", "once", "unknown", "do not retry", "share_hint"):
                    self.assertIn(marker, skill)

    def test_receipt_reuse_requires_resolved_destination(self):
        skill = (CLOUD / "skills/save-decision/SKILL.md").read_text(encoding="utf-8")
        self.assertLess(skill.index("list_spaces"), skill.index("reuse a receipt"))
        self.assertIn("workspace, exact `space_id` and decision all match", skill)
        self.assertIn("different or unknown, stop", skill)
        self.assertIn("Never copy between Spaces automatically", skill)
        self.assertLess(skill.index("reuse a receipt"), skill.index("memory_add"))
