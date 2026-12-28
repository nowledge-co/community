# Nowledge Mem Cloud

Find the decision behind a project change in your personal or shared Space. This bundle adds two skills to Claude and uses the Nowledge Mem remote connector. You can use it without a desktop app or local CLI.

## Connect

In Claude chat or Cowork, open the plugin’s **Connectors** section. Use your existing Nowledge Mem connection if it points to the intended workspace. Otherwise choose Connect, sign in to Nowledge Mem and review the requested permissions. Your organization may need to enable the connector first. Each member connects their own account. Signing in to Claude alone does not grant access to Nowledge Mem.

If the workspace is unclear, check the connection before continuing. Claude chat may connect read-only by default. You can still search with read access. Saving decisions requires write access (`mem:write`) and the `memory_add` tool. If either is missing, the plugin cannot save. Never paste credentials into chat.

## Try it

- **Recall context** — “What did I decide about moving my weekly review to Friday? Look only in my personal Space.”
- **Save a decision (write access required)** — “Save our decision to keep the rollback window at 24 hours in the Release Team Space.” If several Spaces match, choose the destination before saving.

A private note belongs in your own Space. A shared Space makes the decision available to others with access. A successful save should identify where it landed. This bundle does not capture conversations or automatically sync Threads.

## Already using the Claude Code plugin?

Keep the local plugin for its existing hooks. It uses its own connection and may point to a different workspace. For each save, choose one integration. Use a previous receipt only for the same decision in the same workspace and Space. A personal receipt does not confirm a Team save. If the destination differs or is unclear, pause and verify it before sharing.

Claude Code can connect directly to a plugin server and may prompt for separate authorization. Check `/mcp` if you see two connections or a hidden connector. A URL with a query string can be a different server to Claude Code. This bundle does not reconfigure local hooks or share credentials with them.

[Setup and support](https://mem.nowledge.co/docs/integrations/claude-cloud) · [Privacy](https://mem.nowledge.co/privacy)
