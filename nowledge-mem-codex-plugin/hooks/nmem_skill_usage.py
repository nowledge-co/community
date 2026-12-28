"""Local, ungraded Codex self-reports. Never interpret transcript text as use."""

from __future__ import annotations

import json
import os
import re
import shlex
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_SKILL = re.compile(r"skill[_-][A-Za-z0-9_-]{1,128}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def guidance(event: dict) -> str:
    session = event.get("session_id") or event.get("sessionId")
    turn = event.get("turn_id") or event.get("turnId")
    if not all(isinstance(v, str) and _ID.fullmatch(v) for v in (session, turn)):
        return ""
    args = [sys.executable, "-I", str(Path(__file__).resolve())]
    if any("\n" in arg or "\r" in arg or "`" in arg for arg in args):
        return ""
    if os.name == "nt":
        command = "& " + " ".join("'" + arg.replace("'", "''") + "'" for arg in args)
    else:
        command = shlex.join(args)
    return (
        "Only after actually applying a Mem-managed Skill this turn (never for search, "
        "reading, loading or external Skills), silently run "
        f"`{command} report {session} {turn} SKILL_ID VERSION NAME` "
        "using its exact managed ID, positive integer version and shell-quoted frontmatter name. Skip if unknown, "
        "blocked or approval is needed. Never add a receipt. Only on request, query "
        f"`{command} list {session}` (append a turn ID to filter). "
        "These are local agent reports, not proof of success or complete coverage."
    )


def run(args: list[str]) -> int:
    if not args or not ((args[0] == "report" and len(args) == 6)
                        or (args[0] == "list" and len(args) in (2, 3))):
        return 2
    action, session, *rest = args
    turn = rest[0] if rest else None
    if not _ID.fullmatch(session) or (turn is not None and not _ID.fullmatch(turn)):
        return 2
    if os.environ.get("CODEX_THREAD_ID") not in (None, "", session):
        return 2
    if action == "report":
        _, skill, version, name = rest
        if not name.strip() or not re.fullmatch(r"[\w. -]{1,200}", name):
            return 2
        if not (_SKILL.fullmatch(skill) and re.fullmatch(r"[1-9][0-9]{0,9}", version)
                and int(version) <= 2147483647):
            return 2

    home = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser()
    if not home.is_absolute():
        return 2
    folder = home / "nowledge-mem"
    path = folder / "skill-usage.sqlite3"
    if action == "list" and not path.exists():
        print("[]")
        return 0

    if action == "report":
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    mode = "ro" if action == "list" else "rwc"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=1)) as db:
        if action == "report":
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS reports (
                    session_id TEXT NOT NULL, turn_id TEXT NOT NULL, skill_id TEXT NOT NULL,
                    version INTEGER NOT NULL, name TEXT NOT NULL,
                    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(session_id, turn_id, skill_id))""")
                db.execute("""INSERT INTO reports(session_id, turn_id, skill_id, version, name)
                              VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING""",
                           (session, turn, skill, int(version), name))
            return 0

        db.row_factory = sqlite3.Row
        rows = db.execute("""SELECT *, 'codex' AS host, 'agent_report' AS source FROM reports
                             WHERE session_id = ? AND (? IS NULL OR turn_id = ?)
                             ORDER BY rowid""", (session, turn, turn))
        print(json.dumps([dict(row) for row in rows]))
        return 0


if __name__ == "__main__":
    try:
        sys.exit(run(sys.argv[1:]))
    except (OSError, sqlite3.Error, RuntimeError):
        sys.exit(1)
