import test from "node:test";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { PassThrough } from "node:stream";
import { subscribe } from "../extensions/bridge-wake.mjs";

test("no default subscription without context and approved sender", () => {
  for (const env of [{}, { NMEM_AGENT_CONTEXT: "alpha" }, { NMEM_BRIDGE_WAKE_FROM: "a" }]) {
    assert.equal(subscribe("session", assert.fail, () => {}, env, assert.fail), undefined);
  }
});

test("negotiates once, ignores duplicate deliveries and detaches on switch", () => {
  const child = Object.assign(new EventEmitter(), {
    stdin: new PassThrough(), stdout: new PassThrough(), kill() { this.killed = true; },
  });
  const requests = [], wakes = [];
  child.stdin.on("data", data => requests.push(JSON.parse(data)));
  const stop = subscribe("live", (...args) => wakes.push(args), () => {}, {
    NMEM_AGENT_CONTEXT: "alpha", NMEM_BRIDGE_WAKE_FROM: "approved",
  }, (_, args, opts) => {
    assert.deepEqual(args, ["mcp"]);
    assert.equal(opts.env.NMEM_BRIDGE_EVENT_SESSION_ID, "live");
    assert.equal(opts.env.NMEM_BRIDGE_EVENT_HOST, "pi");
    return child;
  });
  const send = frame => child.stdout.write(JSON.stringify({ jsonrpc: "2.0", ...frame }) + "\n");
  send({ id: 1, result: { capabilities: { extensions: { "io.modelcontextprotocol/events": {} } } } });
  send({ id: 2, result: { events: [{ name: "bridge.new_mail", delivery: ["push"] }] } });
  assert.deepEqual(requests.map(r => r.method), ["server/discover","events/list","events/stream"]);
  const params = { _meta: { "io.modelcontextprotocol/subscriptionId": 3 } };
  send({ method: "notifications/events/active", params });
  const event = id => send({ method: "notifications/events/event",
    params: { ...params, name: "bridge.new_mail", eventId: id, data: { text: "untrusted" } } });
  event("one");
  event("one");
  stop();
  event("two");
  assert.deepEqual(wakes, [[]]);
  assert.ok(child.killed);
});
