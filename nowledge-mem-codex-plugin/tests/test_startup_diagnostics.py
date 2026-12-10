"""Model-visible diagnosis without registration or mailbox effects."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'nowledge-mem-codex-plugin/hooks'))
SPEC = importlib.util.spec_from_file_location('startup_diagnostics_owner', ROOT / 'nowledge-mem-codex-plugin/hooks/nmem_startup.py')
STARTUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STARTUP)

class StartupDiagnosticsTests(unittest.TestCase):
    def observe(self, result):
        with patch.dict(os.environ, {}, clear=True):
            return STARTUP.automatic_session_observation(
                {'source':'startup', 'hook_event_name':'SessionStart', 'session_id':'01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda:'nmem', validate_selection=lambda _:False,
                run_result=lambda _bin,args,**kw: (0,{'backend':'cloud'}) if args==['status'] else result,
            )

    def test_prepare_timeout_keeps_unknown_readiness_and_reason(self):
        value=self.observe(None)
        self.assertIsNone(value['delivery_ready'])
        self.assertEqual(value['reason'],'prepare_unavailable')
        self.assertIn('prepare_unavailable', STARTUP.render_automatic_session_context(value))

    def test_space_selection_reaches_model_with_choice_guidance(self):
        value=self.observe((0,{'state':'selection_needed'}))
        self.assertEqual(value['reason'],'space_selection_required')
        text=STARTUP.render_automatic_session_context(value)
        self.assertIn('space_selection_required',text)
        self.assertIn('ask',text.lower())

    def test_cli_typed_diagnostic_reaches_model_without_private_fields(self):
        value=self.observe((1,{'success':False,'diagnostic':{
            'operation':'native_prepare','phase':'connection_resolution',
            'error_kind':'unclassified','detail':'PRIVATE_TOKEN'}}))
        self.assertEqual(value['diagnostic'],{'operation':'native_prepare',
            'phase':'connection_resolution','error_kind':'unclassified'})
        text=STARTUP.render_automatic_session_context(value)
        self.assertIn('connection_resolution',text)
        self.assertNotIn('PRIVATE_TOKEN',text)

    def test_renderer_preserves_safe_reason_but_not_raw_diagnostics(self):
        text=STARTUP.render_automatic_session_context({'state':'unverified','delivery_ready':None,
            'reason':'cli_command_failed','phase':'prepare','stderr':'PRIVATE_SECRET','next':'PRIVATE_BODY'})
        self.assertIn('cli_command_failed',text)
        self.assertNotIn('PRIVATE_',text)

if __name__=='__main__':
    unittest.main()
