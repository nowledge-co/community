"""Exercise the installed hosts with a disposable home and no inherited credentials."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def codex(home, run):
    requests = []

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if not self.path.endswith("/responses"):
                self.send_error(404)
                return
            requests.append(json.loads(body))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for event in [
                {"type": "response.created", "response": {"id": "resp_fixture"}},
                {
                    "type": "response.output_item.done",
                    "item": {
                        "type": "message",
                        "role": "assistant",
                        "id": "msg_fixture",
                        "content": [{"type": "output_text", "text": "fixture-ok"}],
                    },
                },
                {"type": "response.completed", "response": {"id": "resp_fixture"}},
            ]:
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        marketplace = home / "marketplace"
        shutil.copytree(ROOT / ".agents/plugins", marketplace / ".agents/plugins")
        plugin = marketplace / "nowledge-mem-codex-plugin"
        shutil.copytree(ROOT / plugin.name, plugin)
        # Never contact the developer's local MCP server.
        manifest = plugin / ".mcp.json"
        config = json.loads(manifest.read_text())
        config["mcpServers"]["nowledge-mem"]["url"] = base + "/mcp"
        manifest.write_text(json.dumps(config))
        (home / ".codex/config.toml").write_text(f"""
model_provider = "fixture"
model = "gpt-5"
[model_providers.fixture]
name = "Fixture"
base_url = "{base}/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
[features]
plugins = true
hooks = true
""")
        run("codex", "plugin", "marketplace", "add", str(marketplace))
        run("codex", "plugin", "add", "nowledge-mem@nowledge-community")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(
                "codex",
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--dangerously-bypass-hook-trust",
                "Reply OK.",
            )
        finally:
            server.shutdown()
    assert requests and "fixture-working-memory" in json.dumps(requests[0]["input"]), (
        "Missing SessionStart memory in the first model request"
    )


def opencode(home, run):
    plugin = home / "plugin"
    plugin.mkdir()
    (plugin / "node_modules").symlink_to(
        HERE / "node_modules", target_is_directory=True
    )
    shutil.copy(
        ROOT / "nowledge-mem-opencode-plugin/dist/index.js", plugin / "bundle.mjs"
    )
    shutil.copy(HERE / "probe.js", plugin / "index.js")
    config = home / ".config/opencode"
    config.mkdir(parents=True, exist_ok=True)
    (config / "opencode.json").write_text(json.dumps({"plugins": [plugin.as_uri()]}))
    run("opencode", "debug", "agents", "--standalone")
    marker = home / "registered"
    if not marker.exists():
        for log in (home / ".local/share/opencode/log").glob("*.log"):
            print(log.read_text(errors="replace")[-4000:], file=sys.stderr)
        raise AssertionError("OpenCode did not complete the plugin probe")
    assert marker.read_text() == "nowledge-mem"


def main(host):
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        (home / ".codex").mkdir()
        nmem = home / "nmem"
        nmem.write_text("""#!/bin/sh
if [ "$1" = "--json" ] && [ "$2" = "t" ] && [ "$3" = "create" ]; then
  [ "$#" = 9 ] && [ "$4" = "-t" ] && [ "$5" = "Session Handoff - fixture" ] &&
    [ "$6" = "-c" ] && [ "$7" = "two words" ] &&
    [ "$8" = "-s" ] && [ "$9" = "opencode" ] || exit 1
  echo '{"id":"fixture-thread"}'
  exit 0
fi
case "$*" in
  "--json m search fixture") echo '{"result":"fixture-match"}' ;;
  *"context --source-app codex"*) echo '{"content":"fixture-working-memory"}' ;;
  *) echo '{}' ;;
esac
""")
        nmem.chmod(0o755)
        env = {
            "HOME": str(home),
            "CODEX_HOME": str(home / ".codex"),
            "NMEM_CLI_PATH": str(nmem),
            "PATH": f"{home}:{HERE}/node_modules/.bin:{os.environ['PATH']}",
        }

        def run(binary, *args):
            exe = HERE / "node_modules/.bin" / binary
            subprocess.run([exe, *args], env=env, cwd=home, check=True, timeout=60)

        if host == "openhands":
            env["PATH"] = f"{home}:{Path(sys.executable).parent}:/usr/bin:/bin"
            env["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
            subprocess.run(
                [sys.executable, HERE / "sdk.py"],
                env=env,
                cwd=home,
                check=True,
                timeout=90,
            )
            return
        run(host, "--version")
        {"codex": codex, "opencode": opencode}[host](home, run)


if __name__ == "__main__":
    main(sys.argv[1])
