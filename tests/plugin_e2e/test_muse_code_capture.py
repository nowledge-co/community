import runpy
from pathlib import Path

project = runpy.run_path(str(Path(__file__).resolve().parents[2] /
    "nowledge-mem-muse-code-connector/hooks/capture.py"))["messages"]


def test_capture_only_human_text_and_matching_committed_reply():
    sid = "synthetic"
    def record(kind, payload):
        return {"derived": {"session_id": sid}, "envelope": {"stream": {"kind":"session","id":sid},
                "payload_type":kind, "payload":payload}}
    intent = {"source_session_id":sid,"intent_id":"human","surface":"main","semantic_kind":{"kind":"chat"},
              "refill_blocks":[{"kind":"text","text":"question"}],"model_messages":["private context"]}
    def reply(run):
        return record("runtime.session", {"kind":"run","run_id":run,
                      "event":{"kind":"assistant_message_committed","text":"answer"}})
    root = {"session_id":sid,"root_session_id":sid,"saw_history_gap":False,"is_copied_context":False}
    doc = {"export_schema_version":1,"sessions":[root],"events":[record("runtime.user_intent.accepted",intent),
           record("runtime.tool_result",{"text":"private tool output"}), reply("unrelated"),reply("human")]}
    assert project(doc,sid) == [{"role":"user","content":"question"},{"role":"assistant","content":"answer"}]
    for field in ("is_copied_context","saw_history_gap"):
        assert project(dict(doc,sessions=[dict(root,**{field:True})]),sid) == []
