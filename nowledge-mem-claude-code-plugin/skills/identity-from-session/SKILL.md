---
name: identity-from-session
description: Turn this session into an AI Identity in Nowledge Mem. Use only when the user asks to keep this session's role as an AI Identity ("make an identity from this session", "save who you are in this work"). Never create one unasked.
---

Write who an AI needs to be to continue this kind of work, as one `nmem-identity v1` block, and create it in Mem only after the user agrees.

## Write the block

Never include API keys, tokens, passwords, private keys or any other secret, even if they appear in this session. Leave out personal data that is not needed to describe the work. Base every point on what actually happened in this session; do not invent facts.

````text
```nmem-identity v1
# <a short name for this AI identity, 2 to 6 words>

## Responsibilities
- <3 to 6 specific points>

## Domains
- <3 to 6 specific points>

## Current goals
- <3 to 6 specific points>

## Voice
- <3 to 6 specific points>

## Preferences
- <3 to 6 specific points>
```
````

- Keep the five headings exactly as written (in English), in this order.
- Write the name and the points in the language this session mostly uses.
- Each point is concrete: what to do, check, ask or avoid. No generic filler.
- If the session gives nothing for a section, write one point saying so.
- No links, no images, no HTML.

Show the block to the user and ask whether to create the identity. Do not create it without a yes.

## Create it

If this session exposes the Nowledge Mem tool `create_identity_from_session` (Nowledge Mem Cloud):

1. After the user agrees, call it with `identity` set to the block and `request_id` set to a new UUID. Pass `space_id` only when the user named a team space; otherwise the identity goes in their private space.
2. To retry the same call after a network error, send the same `request_id`. For a changed block, use a new one.
3. On `identity_soul_invalid` with `reason: "secret"`, remove the named line, show the user the change, and ask again before calling with a new `request_id`. For another `reason`, fix what it names.
4. Tell the user the identity was created (its name, and how many related Memories were attached) and that they can edit or delete it in Mem under Identities. Mention `search_failed` or `audience_limited_left_out` when present.

Otherwise (local Mem, or the tool is not offered): tell the user to open Mem, choose New AI Identity, then Extract from Codex / Claude Code, and paste your whole answer there. Mem shows it for review before anything is saved. Do not try to create the identity another way.
