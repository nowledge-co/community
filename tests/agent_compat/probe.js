import assert from "node:assert/strict"
import { writeFileSync } from "node:fs"
import plugin from "./bundle.mjs"

// Forward registrations to the real CLI, then exercise the same callbacks
// with fixture inputs. A successful CLI exit alone can hide plugin failures.
export default {
  ...plugin,
  async setup(ctx) {
    const tools = new Map()
    const hooks = new Map()
    const cleanup = await plugin.setup({
      ...ctx,
      tool: {
        ...ctx.tool,
        async transform(callback) {
          await ctx.tool.transform(callback)
          await callback({ add: (tool) => tools.set(tool.name, tool) })
        },
      },
      session: {
        ...ctx.session,
        async hook(name, callback) {
          await ctx.session.hook(name, callback)
          hooks.set(name, callback)
        },
      },
    })
    const event = { sessionID: "fixture", system: [] }
    await hooks.get("context")(event)
    assert.ok(event.system.some(({ text }) => text.includes("nowledge_mem_context_bundle")))
    assert.ok(hooks.has("compaction"))
    assert.ok(tools.has("nowledge_mem_save_thread"))
    const reply = await tools.get("nowledge_mem_search").execute({ query: "fixture" })
    assert.equal(JSON.parse(reply.content).result, "fixture-match")
    const handoff = await tools.get("nowledge_mem_save_handoff").execute({
      topic: "fixture",
      summary: "two words",
    })
    assert.equal(JSON.parse(handoff.content).id, "fixture-thread")
    writeFileSync(process.env.HOME + "/registered", plugin.id)
    return cleanup
  },
}
