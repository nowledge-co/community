import importlib.util
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

spec = importlib.util.spec_from_file_location(
    "bridge_wake", Path(__file__).parents[1] / "scripts/bridge_wake.py"
)
wake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wake)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.loaded = {"data": [self.thread]}
        self.window = dict(
            id=self.thread,
            sessionId=self.thread,
            canAcceptDirectInput=True,
            status={"type": "idle"},
        )
        self.sent = []

    def call(self, method, **args):
        if method == "thread/loaded/list":
            return self.loaded
        if method == "thread/read":
            return {"thread": self.window}
        self.assertEqual(method, "thread/queue/add")
        self.sent.append(args)
        return {"queuedSubmission": args}

    def test_fixed_notice_only(self):
        wake.deliver(self.call, self.thread, lambda: True)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["threadId"], self.thread)
        self.assertEqual(self.sent[0]["input"], [dict(type="text", text=wake.NOTICE)])

    def test_busy_switched_unloaded_and_closed_never_enqueue(self):
        for change in [
            dict(status={"type": "active"}),
            dict(sessionId="changed"),
            dict(canAcceptDirectInput=None),
            dict(id="other"),
        ]:
            with patch.dict(self.window, change), self.assertRaises(ValueError):
                wake.deliver(self.call, self.thread, lambda: True)
        for ids in [[], [self.thread, "other"], [str(uuid.uuid4())]]:
            with patch.dict(self.loaded, data=ids), self.assertRaises(ValueError):
                wake.deliver(self.call, self.thread, lambda: True)
        with self.assertRaises(ValueError):
            wake.deliver(self.call, self.thread, lambda: False)
        self.assertFalse(self.sent)

    def test_ambiguous_receipt_no_retry(self):
        def call(method, **args):
            result = self.call(method, **args)
            if method == "thread/queue/add":
                raise TimeoutError()
            return result

        with self.assertRaises(TimeoutError):
            wake.deliver(call, self.thread, lambda: True)
        self.assertEqual(len(self.sent), 1)

    @unittest.skipUnless(os.name == "posix", "Unix pipe")
    def test_one_signal_even_when_replayed(self):
        def frame(kind, **fields):
            return (
                json.dumps(
                    dict(
                        jsonrpc="2.0",
                        method="notifications/events/" + kind,
                        params={
                            "_meta": {"io.modelcontextprotocol/subscriptionId": 1},
                            **fields,
                        },
                    )
                ).encode()
                + b"\n"
            )

        event = frame("event", name="bridge.new_mail", eventId="event", data={})
        active = frame("active")
        for frames, ok in [
            (active + frame("heartbeat") + event + event, True),
            (event, False),
            (active + event.replace(b"{}", b'{"body":"raw"}'), False),
            (active, False),
        ]:
            r, w = os.pipe()
            with os.fdopen(r, "rb") as source:
                os.write(w, frames)
                os.close(w)
                stream = SimpleNamespace(stdin=io.BytesIO(), stdout=source)
                if ok:
                    self.assertTrue(wake.listen(stream, lambda: True))
                else:
                    with self.assertRaises(ValueError):
                        wake.listen(stream, lambda: True)

    @unittest.skipUnless(os.name == "posix", "POSIX launcher")
    def test_refusal_never_starts_a_process(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(
                wake.sys, "argv", ["wake", "--context", "named", "--from-contact", "a"]
            ),
            patch.object(wake.sys, "stdin", Mock(isatty=lambda: True)),
            patch("builtins.input", return_value=""),
            patch.object(wake.subprocess, "Popen") as spawn,
        ):
            wake.main()
            spawn.assert_not_called()
