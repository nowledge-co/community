"""Check the production plugin through the OpenHands SDK hook executor."""

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from openhands.sdk.hooks import HookManager
from openhands.sdk.plugin import Plugin, install_plugin


class Mem(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/context/bundle" or parse_qs(url.query).get("source_app") != [
            "openhands"
        ]:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"rendered_markdown":"fixture-bundle"}')


def check_openhands():
    source = Path(__file__).resolve().parents[2] / "nowledge-mem-openhands-plugin"
    installed = install_plugin(str(source), installed_dir=Path.cwd() / "plugins")
    assert installed.name == "nowledge-mem"
    root = Path.cwd() / "plugins" / installed.name
    plugin = Plugin.load(str(root))
    assert plugin.hooks and plugin.skills and "nowledge-mem" in plugin.mcp_config
    os.environ["OPENHANDS_PLUGIN_ROOT"] = str(root)
    manager = HookManager(
        config=plugin.hooks, working_dir=str(Path.cwd()), session_id="fixture"
    )
    allowed, context, results = manager.run_user_prompt_submit("Reply OK.")
    assert allowed and context and "fixture-bundle" in context, results
    allowed, context, results = manager.run_user_prompt_submit("Second turn.")
    assert allowed and context and "Use Nowledge Mem" in context, results
    assert "fixture-bundle" not in context
    os.environ["NMEM_DISABLE_PROMPT_INJECT"] = "1"
    allowed, context, results = manager.run_user_prompt_submit("Reply OK.")
    assert allowed and results and all(r.success for r in results) and not context, (
        results
    )


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Mem) as server:
        os.environ["NMEM_API_URL"] = f"http://127.0.0.1:{server.server_port}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            check_openhands()
        finally:
            server.shutdown()
