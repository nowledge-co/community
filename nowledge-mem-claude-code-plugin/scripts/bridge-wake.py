#!/usr/bin/env python3
"""Launch one Claude Code window with a Bridge event server, without editing settings."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, help="Saved receiving Agent Context")
    parser.add_argument("--from-contact", required=True, help="Exact approved sender session contact")
    args = parser.parse_args()
    cli = shutil.which(os.environ.get("NMEM_CLI_PATH") or "nmem")
    claude = shutil.which("claude")
    if not cli or not claude:
        parser.error("Install Claude Code and the nmem CLI first.")
    if not args.context.strip() or not args.from_contact.strip() or "$" in args.from_contact:
        parser.error("Both a named context and an approved sender are required.")
    if any(k in os.environ for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID",
                                     "NMEM_HOST_AGENT_ID", "NMEM_BRIDGE_WAKE_FROM", "NMEM_BRIDGE_EVENT_SESSION_ID",
                                     "NMEM_BRIDGE_EVENT_HOST")):
        parser.error("Launch from a fresh terminal outside an existing agent window.")
    env = dict(os.environ, NMEM_AGENT_CONTEXT=args.context, NMEM_BRIDGE_SESSION_MAILBOX="prepare",
               CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS="1", NMEM_CLI_PATH=cli)
    with tempfile.TemporaryDirectory(prefix="nmem-bridge-") as root:
        config = Path(root) / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"nowledge-bridge": {
            "command": cli, "args": ["mcp"], "env": {"NMEM_BRIDGE_WAKE_FROM": args.from_contact}
        }}}), encoding="utf-8")
        print("After startup, verify receiving is ready. Ask Claude to subscribe to New Bridge mail "
              "and review the approval. This can start paid turns.", flush=True)
        return subprocess.call([claude, "--mcp-config", str(config)], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
