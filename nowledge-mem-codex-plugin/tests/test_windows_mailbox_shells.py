import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def commands():
    hooks = json.loads((ROOT / 'hooks/hooks.json').read_text())['hooks']
    for event, entries in hooks.items():
        for entry in entries:
            for hook in entry['hooks']:
                if hook.get('statusMessage') == 'Checking cached Nowledge Bridge mail...':
                    yield event, hook['commandWindows']


class WindowsMailboxShellTest(unittest.TestCase):
    def test_encoded_launcher_matches_reviewable_source(self):
        source = (ROOT / 'hooks/mailbox-windows.ps1').read_text()
        found = list(commands())
        self.assertTrue(found)
        for event, command in found:
            script = base64.b64decode(command.split()[-1]).decode('utf-16le')
            state = 'subscriptions.json' if event == 'SessionEnd' else 'enabled'
            self.assertEqual(script, source.replace('__STATE_FILE__', state))

    @unittest.skipUnless(os.name == 'nt', 'Windows shell integration')
    def test_shells_skip_disabled_and_invoke_enabled_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            hooks = root / 'plugin' / 'hooks'
            hooks.mkdir(parents=True)
            (hooks / 'nmem-mailbox-stop.py').write_text('print("runtime reached")\n')
            cache = root / 'config' / 'bridge-notices-v1'
            cache.mkdir(parents=True)
            env = {**os.environ, 'PLUGIN_ROOT': str(root / 'plugin'), 'NMEM_CLI_CONFIG_DIR': str(root / 'config')}
            for shell in ('cmd.exe', 'powershell.exe', 'pwsh.exe'):
                executable = shutil.which(shell)
                if not executable:
                    self.fail(f'{shell} is required for Windows coverage')
                for event, command in commands():
                    state = cache / ('subscriptions.json' if event == 'SessionEnd' else 'enabled')
                    args = [executable, '/d', '/s', '/c', command] if shell == 'cmd.exe' else [executable, '-NoProfile', '-Command', command]
                    disabled = subprocess.run(args, env=env, text=True, capture_output=True, timeout=20)
                    self.assertEqual(disabled.returncode, 0, disabled.stderr)
                    self.assertNotIn('runtime reached', disabled.stdout)
                    state.touch()
                    enabled = subprocess.run(args, env=env, text=True, capture_output=True, timeout=20)
                    self.assertEqual(enabled.returncode, 0, enabled.stderr)
                    self.assertIn('runtime reached', enabled.stdout)
                    state.unlink()
