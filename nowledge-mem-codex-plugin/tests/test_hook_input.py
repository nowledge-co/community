"""The Codex hook pipe carries UTF-8 JSON even under a Windows locale."""

import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch


class HookInputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hook = Path(__file__).resolve().parents[1] / "hooks" / "nmem-stop-save.py"
        mod = runpy.run_path(str(hook))
        cls.read_hook = staticmethod(mod["_read_hook_input"])
        cls.limit = mod["MAX_HOOK_INPUT_BYTES"]

    def read_pipe(self, data, encoding="cp1252", errors="strict"):
        self.log = Mock()
        with io.TextIOWrapper(io.BytesIO(data), encoding=encoding, errors=errors) as stream:
            with patch.object(sys, "stdin", stream):
                with patch.dict(self.read_hook.__globals__, {"_log": self.log}):
                    return self.read_hook()

    def test_windows_pipe_preserves_workspace_and_transcript(self):
        event = {"session_id": "abc", "cwd": "C:/中文工作区",
                 "transcript_path": "C:/中文工作区/会话.jsonl"}
        raw = json.dumps(event, ensure_ascii=False).encode("utf-8")
        self.assertEqual(self.read_pipe(raw), event)

    def test_windows_isolated_python_surrogateescape(self):
        # The UTF-8 for 码 ends in 0x81, undefined in cp1252. Windows
        # Python -I preserves it as a surrogate that cannot encode as UTF-8.
        event = {"session_id": "abc", "cwd": "C:/中文代码开发",
                 "transcript_path": "C:/中文代码开发/对话.jsonl"}
        raw = json.dumps(event, ensure_ascii=False).encode("utf-8")
        self.assertEqual(self.read_pipe(raw, errors="surrogateescape"), event)
        self.log.assert_not_called()

    def test_windows_dbcs_does_not_consume_json_path_escape(self):
        # A legacy decoder can pair the last UTF-8 byte of 中 with the
        # first backslash, leaving an invalid JSON escape before project.
        event = {"session_id": "abc", "cwd": r"C:\中\project",
                 "transcript_path": r"C:\logs\a.jsonl"}
        raw = json.dumps(event, ensure_ascii=False).encode("utf-8")
        for encoding in ("cp936", "cp950"):
            with self.subTest(encoding=encoding):
                self.assertEqual(self.read_pipe(raw, encoding), event)

    def test_multibyte_input_is_limited_in_wire_bytes(self):
        event = {"session_id": "abc", "last_assistant_message": "中" * 50000}
        raw = json.dumps(event, ensure_ascii=False).encode("utf-8")
        self.assertEqual(self.read_pipe(raw).get("session_id"), "abc")
        boundary = raw.ljust(self.limit)
        self.assertEqual(self.read_pipe(boundary).get("session_id"), "abc")
        self.assertEqual(self.read_pipe(boundary + b" "), {})

    def test_invalid_utf8_never_supplies_a_session(self):
        self.assertEqual(self.read_pipe(b'{"session_id":"bad\xff"}'), {})

    def test_rejections_log_only_reason_and_read_size(self):
        for raw, reason in (
            (b" ", "empty"),
            (b'{"private":', "invalid_json"),
            (b'["private"]', "not_object"),
            (b'{"private":"\xff"}', "invalid_utf8"),
            (b"x" * (self.limit + 50), "oversized"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(self.read_pipe(raw), {})
                size = min(len(raw), self.limit + 1)
                self.log.assert_called_once_with(
                    f"hook input rejected: {reason} bytes_read={size}"
                )
