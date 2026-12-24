import assert from "node:assert/strict";
import { resolve } from "node:path";
import { DefaultResourceLoader } from "@earendil-works/pi-coding-agent";

const path = resolve(import.meta.dirname, "../../../nowledge-mem-pi-package/extensions/nowledge-mem.ts");
const loader = new DefaultResourceLoader({
  cwd: process.env.HOME,
  agentDir: resolve(process.env.HOME, ".pi/agent"),
  additionalExtensionPaths: [path],
  noSkills: true, noContextFiles: true, noPromptTemplates: true, noThemes: true,
});
await loader.reload();
const { errors, extensions } = loader.getExtensions();
assert.deepEqual(errors, []);
const mem = extensions.find(ext => ext.path === path);
assert.ok(mem, "Mem extension missing");
for (const event of ["session_start", "before_agent_start", "session_shutdown", "agent_settled"]) {
  assert.ok(mem.handlers.get(event)?.length, event);
}
assert.ok(mem.commands.has("bridge-wake"));
