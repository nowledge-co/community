import json
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


class Launcher(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch("shutil.which", side_effect=lambda name: "/bin/" + name)
    def test_scopes_sender_to_single_server_and_removes_configuration(self, _):
        config = []
        def launch(argv, env):
            self.assertEqual(argv[:2], ["/bin/claude", "--mcp-config"])
            self.assertNotIn("NMEM_BRIDGE_WAKE_FROM", env)
            self.assertEqual(env["NMEM_AGENT_CONTEXT"], "reviewer")
            self.assertEqual(env["NMEM_BRIDGE_SESSION_MAILBOX"], "prepare")
            path = Path(argv[2])
            config.append(path)
            server = json.loads(path.read_text())["mcpServers"]["nowledge-bridge"]
            self.assertEqual(server["args"], ["mcp"])
            self.assertEqual(server["env"]["NMEM_BRIDGE_WAKE_FROM"], "synthetic")
            return 0
        script = Path(__file__).parents[1] / "scripts/bridge-wake.py"
        with patch("sys.argv", ["wake", "--context", "reviewer", "--from-contact", "synthetic"]), \
                patch("subprocess.call", side_effect=launch):
            self.assertEqual(runpy.run_path(str(script))["main"](), 0)
        self.assertFalse(config[0].exists())
