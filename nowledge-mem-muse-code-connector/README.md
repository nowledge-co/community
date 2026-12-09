# Nowledge Mem for Muse Code

Connect Meta's terminal coding agent to the same Mem workspace as your CLI. This setup is separate from the Muse web connector and does not require a public tunnel to a local Mem App.

1. On the machine running Muse Code, run `nmem status` and confirm it points to the intended App or Cloud workspace. Run `nmem mcp --help` to confirm the bridge is installed (nmem 0.10.126 or newer).
2. Run `muse mcp list` from your project. If a Mem server already exists (including an imported or project-specific entry), inspect it locally and keep it unless you intend to replace it. Do not paste its headers or environment into chat.
3. If absent, register it once:

   ```sh
   muse mcp add nowledge-mem --user -- nmem mcp
   ```

4. Run `muse mcp get nowledge-mem --json`: expect an enabled user-scoped stdio server, command `nmem`, arguments `["mcp"]`, and no configured key or URL. Start a **new** Muse Code session and ask it to search Mem for a known memory. If the server cannot start, make sure Muse Code's own PATH includes the real nmem executable.

The bridge selects its workspace when the MCP session starts. After changing the CLI connection, open a new Muse Code session. To undo this registration, run `muse mcp remove nowledge-mem --user`. This removes the host entry, not Mem data.

This connector does not install hooks or automatically upload conversations. See Meta's [configuration](https://dev.meta.ai/docs/muse-code/configuration) and [extension guide](https://dev.meta.ai/docs/muse-code/extending) for host capabilities.
