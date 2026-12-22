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

## Automatically save completed conversations

MCP alone does not capture sessions. To send completed text conversations to your configured Mem workspace, install the optional native plugin from this checkout and explicitly approve its Stop hook:

```sh
muse plugins install ./nowledge-mem-muse-code-connector --scope user
muse plugins approve nowledge-mem-sync:hook:save-thread
```

Start a new Muse Code session, finish a turn, then run `nmem t list --source muse-code`. The hook needs Python 3, Muse and nmem on PATH. Configure the intended workspace in the CLI profile available to the hook, not just in a temporary shell environment. Later turns use the same Thread ID. The hook uses the exact retained session, never the last session. It sends main-session human text and committed assistant text, not raw trajectories, tool results, model requests or reasoning. Copied sessions and logs with a history gap are skipped. Use the MCP-only setup if you don't want your conversations saved.

The hook runs synchronously, has no offline queue, and refuses exports larger than 24 MiB. After a transient failure a later completed turn retries the conversation snapshot. To stop capture, run `muse plugins remove nowledge-mem-sync`. This does not delete existing Threads.

### Bridge notices (host adapter preview)

To prepare an exact Cloud window on the first main prompt, separately approve
`muse plugins approve nowledge-mem-sync:hook:bridge-prepare` and start a new session.
This requires native `muse-code` support on both sides. If the CLI rejects this
host, preparation is skipped and the next prompt retries the compatibility check.
Muse strips shell overrides. Only if the default CLI profile is the intended
one, also create the empty file `~/.nowledge-mem/bridge-hooks/muse-code-prepare`
(create the parent directory first). Remove this file to stop future preparation.
Do not rely on shell opt-outs or custom CLI paths in Muse hooks.
Preparation does not subscribe the session, open mail, or authorize sending.

The separate `bridge-mail` hook checks for a fresh local Bridge notice addressed to this exact Muse session when you submit a prompt. It adds an instruction for opening the original, not the message body. It does not receive or acknowledge mail, wake an idle session, or register an identity. Thread saving does not require this hook.

This requires a Mem client and backend that recognize the native host `muse-code`. If your CLI reports “Unsupported Bridge host”, keep your existing MCP and Agent mailbox configuration; approving the hook cannot enable native session delivery. Do not register the window as a different host.

See Meta's [configuration](https://dev.meta.ai/docs/muse-code/configuration) and [extension guide](https://dev.meta.ai/docs/muse-code/extending).
