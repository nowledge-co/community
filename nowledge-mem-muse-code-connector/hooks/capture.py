"""Muse Stop adapter: never import the complete trajectory or guess a session."""
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


def messages(doc, sid):
    roots = [s for s in doc["sessions"] if s["session_id"] == sid]
    if doc["export_schema_version"] != 1 or len(roots) != 1:
        raise ValueError("unexpected export")
    root = roots[0]
    if root["root_session_id"] != sid or root["is_copied_context"] or root["saw_history_gap"]:
        return []
    rows = []
    human = set()
    for row in doc["events"]:
        e = row.get("envelope", {})
        if row.get("derived", {}).get("session_id") != sid or e.get("stream") != {"kind":"session","id":sid}:
            continue
        p = e.get("payload", {})
        if e.get("payload_type") == "runtime.user_intent.accepted" and p.get("surface") == "main" and p.get("source_session_id") == sid and p.get("semantic_kind") == {"kind":"chat"}:
            text = "\n".join(b["text"] for b in p["refill_blocks"] if b.get("kind") == "text")
            if text.strip():
                human.add(p["intent_id"])
                rows.append({"role":"user","content":text})
        elif e.get("payload_type") == "runtime.session" and p.get("kind") == "run" and p.get("run_id") in human:
            event = p["event"]
            if event.get("kind") == "assistant_message_committed" and event.get("text", "").strip():
                rows.append({"role":"assistant","content":event["text"]})
    return rows


def main():
    payload = json.load(sys.stdin)
    sid = str(uuid.UUID(payload["session_id"]))
    if payload.get("agent_id") or payload.get("agent_type"):
        return
    with tempfile.TemporaryDirectory(prefix="muse-mem-") as temp:
        raw = Path(temp, "export.json")
        log = payload.get("transcript_path")
        source = log if isinstance(log, str) and Path(log).name == "session.jsonl" and Path(log).parent.name == sid else sid
        env = os.environ.copy()
        # Muse strips XDG_DATA_HOME from hooks. Its own cached plugin and retained
        # sessions share the same data root; restore it for the exporter only.
        for parent in Path(__file__).resolve().parents:
            if parent.parts[-4:] == ("muse", "plugins", "cache", "local"):
                env["XDG_DATA_HOME"] = str(parent.parents[3])
                break
        subprocess.run(["muse","export","--session",source,"--out",str(raw)], check=True, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if raw.stat().st_size > 24 * 1024 * 1024:
            raise ValueError("export exceeds limit")
        rows = messages(json.loads(raw.read_bytes()), sid)
        if not rows or rows[-1]["role"] != "assistant":
            return
        clean = Path(temp, "messages.json")
        clean.write_text(json.dumps({"messages":rows, "title":rows[0]["content"].strip().splitlines()[0][:100]}), encoding="utf-8")
        result = subprocess.run(["nmem","--json","t","import","--source","muse-code","--id","muse-code-"+sid,
                        "--file",str(clean)], check=True, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, timeout=15)
        receipt = json.loads(result.stdout)
        items = receipt.get("results", [])
        if not (receipt.get("success") is True and len(items) == 1 and items[0].get("success") is True
                and items[0].get("thread_id") == "muse-code-"+sid):
            raise ValueError("import not acknowledged")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Muse Thread sync was not confirmed: {exc.cmd[0]} exited {exc.returncode}.")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Muse Thread sync was not confirmed ({type(exc).__name__}).")
