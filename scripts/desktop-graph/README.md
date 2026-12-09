# Build the chat renderer

The static bundle contains the MiniGraph component from Nowledge Mem and its browser dependencies. Both desktop plugins load the same file. The build takes no graph data.

Use a Nowledge Mem checkout with its locked frontend dependencies installed. Run `node scripts/desktop-graph/build.cjs /path/to/mem`. The source revision for this build is `4dff21e16bcc24ae00484ecf06be64c2bb2f65cb`. Commit the generated file before you update the widget helper. Pin the CDN URL to that commit and set the SHA-384 integrity digest to the digest of that file.
