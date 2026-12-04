import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WindowsMailboxShellTest(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows shell integration')
    def test_shells_skip_disabled_and_invoke_enabled_runtime(self):
        hooks = json.loads((ROOT / 'hooks/hooks.json').read_text())['hooks']
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script = root / 'plugin with spaces' / 'hooks' / 'nmem-mailbox-stop.py'
            script.parent.mkdir(parents=True)
            script.write_text('print("runtime reached")\n')
            state_dir = root / 'config with spaces' / 'bridge-notices-v1'
            state_dir.mkdir(parents=True)
            env = {**os.environ, 'PLUGIN_ROOT': str(script.parent.parent), 'NMEM_CLI_CONFIG_DIR': str(state_dir.parent)}
            for shell in ('cmd.exe', 'powershell.exe', 'pwsh.exe'):
                executable = shutil.which(shell)
                self.assertIsNotNone(executable, shell)
                for event, groups in hooks.items():
                    for group in groups:
                        for hook in group['hooks']:
                            if hook.get('statusMessage') != 'Checking cached Nowledge Bridge mail...':
                                continue
                            state = state_dir / ('subscriptions.json' if event == 'SessionEnd' else 'enabled')
                            command = hook['commandWindows']
                            args = [executable, '/d', '/s', '/c', command] if shell == 'cmd.exe' else [executable, '-NoProfile', '-Command', command]
                            result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=20)
                            self.assertEqual(result.returncode, 0, (shell, event, result.stderr))
                            self.assertNotIn('runtime reached', result.stdout)
                            state.touch()
                            result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=20)
                            self.assertEqual(result.returncode, 0, (shell, event, result.stderr))
                            self.assertIn('runtime reached', result.stdout)
                            state.unlink()
