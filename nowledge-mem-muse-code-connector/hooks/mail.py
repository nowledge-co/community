"""Surface only this main Muse session's passive Bridge hints at prompt time."""
import json
import uuid

from nmem_bridge_notice import read_event, response


def hint(event):
    if event.get("hook_event_name") != "UserPromptSubmit" or event.get("agent_id") or event.get("agent_type"):
        return {}
    sid = event.get("session_id")
    try:
        if not isinstance(sid, str) or str(uuid.UUID(sid)) != sid:
            return {}
    except ValueError:
        return {}
    return response(event, host="muse-code")


if __name__ == "__main__":
    print(json.dumps(hint(read_event())))
