---
name: explore-graph
description: Claude Code graph entry point. Load claude-memory-graph first for host and connector checks, including direct graph requests and progressive expansion.
---

# Explore the memory graph in Claude Code

Before every graph rendering or expansion, load `claude-memory-graph` and
apply its host and connector pairing checks, even when no plugin hooks are installed.
Terminal sessions keep text unless the user explicitly asks to see the graph.
Do not send IDs to a connector until those checks pass, including for an
explicit graph request. If the companion skill is unavailable, keep the text
answer and explain that the graph checks are unavailable.

Once admitted, follow [the shared graph contract](references/graph-contract.md)
for exact ranked seeds, scope enforcement, bounds, standalone fallback and
progressive expansion. The Claude host restrictions and connector checks
override the automatic trigger and fallback in that shared reference. They
also apply before each expansion or refreshed view.
