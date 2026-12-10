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

    def test_single_shot_prepare_cloud_only_skips_status_and_publishes_contact(self):
        self.assertEqual(STARTUP.MAILBOX_TIMEOUT_SECONDS, 3.0)
        selection = {
            'scope': {'store_id': 'store', 'store_incarnation': 'incarnation', 'workspace_id': None, 'space_id': 'team-space'},
            'address': {'agent_id': 'ducter', 'identity_birth': 'birth', 'custodian_id': 'member', 'attachment_id': 'attachment', 'attachment_generation': 1},
        }
        address = {
            'schema_version': 2, 'scope': selection['scope'], 'agent': selection['address'],
            'session_id': 'allocated', 'registration_id': 'registration', 'mailbox_id': '019b2334-5678-7123-8123-123456789abc', 'binding_generation': 1,
        }
        contact = 'nowledgemem://mailbox/019b2334-5678-7123-8123-123456789abc'
        reply = {
            'schema_version': 1, 'state': 'prepared', 'backend': 'cloud',
            'host': 'codex', 'native_session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5',
            'context': 'auto-context', 'selection': selection, 'resumed': False, 'delivery_ready': True,
            'contact': contact,
            'receiving_capability': {'protocol_version': 2, 'receive_mode': 'auto', 'recovery_owner': 'server'},
            'registration': {'address': address, 'state': 'active', 'closed_at': None, 'registered_at': 1, 'observed_at': 2, 'lease_expires_at': 3},
        }
        calls = []
        def run(_bin, args, **kw):
            calls.append(args)
            return (0, reply, '')
        with patch.dict(os.environ, {}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection, run_result=run,
            )
        self.assertEqual(calls, [['bridge', 'session', '--host=codex', '--session-id=01a23a93-90b8-73c0-8ed2-2fe38ff472e5', 'prepare', '--cloud-only']])
        self.assertTrue(value['delivery_ready'])
        self.assertEqual(value['contact'], contact)
        rendered = STARTUP.render_automatic_session_context(value)
        self.assertIn(contact, rendered)

    def test_prepare_timeout_reports_explicit_phase_and_reason(self):
        with patch.dict(os.environ, {}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection,
                run_result=lambda _bin, args, **kw: (None, None, 'timeout'),
            )
        self.assertIsNone(value['delivery_ready'])
        self.assertEqual(value['phase'], 'prepare')
        self.assertEqual(value['reason'], 'prepare_timeout')
        self.assertEqual(value['prepare_args'], ['--json', 'bridge', 'session', '--host=codex',
            '--session-id=01a23a93-90b8-73c0-8ed2-2fe38ff472e5', 'prepare'])
        rendered = STARTUP.render_automatic_session_context(value)
        self.assertIn('prepare_timeout', rendered)
        self.assertIn('timed out', rendered)
        self.assertIn('NMEM_CLI_PATH', rendered)
        self.assertIn('prepare_args', rendered)

    def test_context_timeout_preserves_agent_context_in_prepare_args(self):
        with patch.dict(os.environ, {'NMEM_AGENT_CONTEXT': 'approved-role'}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection,
                run_result=lambda _bin, args, **kw: (None, None, 'timeout'),
            )
        self.assertIsNone(value['delivery_ready'])
        self.assertEqual(value['phase'], 'context')
        self.assertEqual(value['reason'], 'context_timeout')
        self.assertEqual(value['prepare_args'], ['--json', '--agent-context=approved-role', 'bridge', 'session',
            '--host=codex', '--session-id=01a23a93-90b8-73c0-8ed2-2fe38ff472e5', 'prepare'])
        rendered = STARTUP.render_automatic_session_context(value)
        self.assertIn('context_timeout', rendered)
        self.assertIn('--agent-context=approved-role', rendered)

    def test_invalid_or_unready_contact_is_never_published(self):
        selection = {
            'scope': {'store_id': 'store', 'store_incarnation': 'incarnation', 'workspace_id': None, 'space_id': 'team-space'},
            'address': {'agent_id': 'ducter', 'identity_birth': 'birth', 'custodian_id': 'member', 'attachment_id': 'attachment', 'attachment_generation': 1},
        }
        address = {
            'schema_version': 2, 'scope': selection['scope'], 'agent': selection['address'],
            'session_id': 'allocated', 'registration_id': 'registration', 'mailbox_id': 'mailbox-1', 'binding_generation': 1,
        }
        base_reply = {
            'schema_version': 1, 'state': 'prepared', 'backend': 'cloud',
            'host': 'codex', 'native_session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5',
            'context': 'auto-context', 'selection': selection, 'resumed': False, 'delivery_ready': True,
            'receiving_capability': {'protocol_version': 2, 'receive_mode': 'auto', 'recovery_owner': 'server'},
            'registration': {'address': address, 'state': 'active', 'closed_at': None, 'registered_at': 1, 'observed_at': 2, 'lease_expires_at': 3},
        }
        bad_contacts = [
            'https://evil.invalid/mailbox',
            'nowledgemem://mailbox/wrong-mailbox',
            'nowledgemem://mailbox/mailbox-1 inject',
            'bsc1:' + ('a' * 4097),
            'bsc1:bad space',
            123,
        ]
        for bad in bad_contacts:
            with self.subTest(bad=bad), patch.dict(os.environ, {}, clear=True):
                value = STARTUP.automatic_session_observation(
                    {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                    host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection,
                    run_result=lambda _bin, args, **kw: (0, base_reply | {'contact': bad}, ''),
                )
                self.assertTrue(value['delivery_ready'])
                self.assertNotIn('contact', value)
        # Valid contact must also be omitted when delivery_ready is False.
        with patch.dict(os.environ, {}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection,
                run_result=lambda _bin, args, **kw: (0, base_reply | {'delivery_ready': False, 'contact': 'nowledgemem://mailbox/mailbox-1'}, ''),
            )
            self.assertFalse(value['delivery_ready'])
            self.assertNotIn('contact', value)

    def test_legacy_cli_falls_back_to_status_and_reports_status_timeout(self):
        calls = []
        def run(_bin, args, **kw):
            calls.append(args)
            if '--cloud-only' in args:
                return (2, None, 'unsupported_flag')
            if args == ['status']:
                return (None, None, 'timeout')
            raise AssertionError(f'unexpected call: {args}')
        with patch.dict(os.environ, {}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'session_id': '01a23a93-90b8-73c0-8ed2-2fe38ff472e5'},
                host='codex', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection, run_result=run,
            )
        self.assertEqual(calls[1], ['status'])
        self.assertIsNone(value['delivery_ready'])
        self.assertEqual(value['phase'], 'status')
        self.assertEqual(value['reason'], 'status_timeout')
        self.assertIn('status_timeout', STARTUP.render_automatic_session_context(value))

    def test_antigravity_host_prepares_without_identity_using_conversation_id(self):
        selection = {
            'scope': {'store_id': 'store', 'store_incarnation': 'incarnation', 'workspace_id': None, 'space_id': 'team-space'},
            'address': {'agent_id': 'default-agent', 'identity_birth': 'birth', 'custodian_id': 'member', 'attachment_id': 'attachment', 'attachment_generation': 1},
        }
        address = {
            'schema_version': 2, 'scope': selection['scope'], 'agent': selection['address'],
            'session_id': 'allocated', 'registration_id': 'registration', 'mailbox_id': 'mailbox', 'binding_generation': 1,
        }
        reply = {
            'schema_version': 1, 'state': 'prepared', 'backend': 'cloud',
            'host': 'antigravity', 'native_session_id': 'conv-123',
            'context': 'auto-context', 'selection': selection, 'resumed': False, 'delivery_ready': True,
            'contact': 'bsc1:abc_123-XYZ',
            'receiving_capability': {'protocol_version': 2, 'receive_mode': 'auto', 'recovery_owner': 'server'},
            'registration': {'address': address, 'state': 'active', 'closed_at': None, 'registered_at': 1, 'observed_at': 2, 'lease_expires_at': 3},
        }
        with patch.dict(os.environ, {}, clear=True):
            value = STARTUP.automatic_session_observation(
                {'source': 'startup', 'hook_event_name': 'SessionStart', 'conversationId': 'conv-123'},
                host='antigravity', find_nmem=lambda: 'nmem', validate_selection=STARTUP.valid_selection,
                run_result=lambda _bin, args, **kw: (0, reply, ''),
            )
        self.assertTrue(value['delivery_ready'])
        self.assertEqual(value['host'], 'antigravity')
        self.assertEqual(value['native_session_id'], 'conv-123')
        self.assertEqual(value['contact'], 'bsc1:abc_123-XYZ')

if __name__=='__main__':
    unittest.main()
