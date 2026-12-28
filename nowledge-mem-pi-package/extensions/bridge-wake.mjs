// One explicit subscription per window. The CLI owns registration proof,
// sender filtering and cooldown. No remote text enters the host prompt.
import { spawn } from "node:child_process";
import { validBridgeSession } from "./agent-bridge-notices.mjs";

const ext = "io.modelcontextprotocol/events";
const name = "bridge.new_mail";
const meta = {
  "io.modelcontextprotocol/protocolVersion": "2026-07-28",
  "io.modelcontextprotocol/clientInfo": { name: "nowledge-mem-pi", version: "1" },
  "io.modelcontextprotocol/clientCapabilities": { extensions: { [ext]: {} } },
};

export function subscribe(session, wake, status, env = process.env, launch = spawn, onStop = () => {}) {
  if (!validBridgeSession(session) || !env.NMEM_BRIDGE_WAKE_FROM || !env.NMEM_AGENT_CONTEXT ||
      env.NMEM_BRIDGE_SESSION_MAILBOX === "0" || env.NMEM_HOST_AGENT_ID !== undefined) {
    status("Set a named context and approved Bridge sender, then prepare this window first.");
    return;
  }
  const child = launch(env.NMEM_CLI_PATH || "nmem", ["mcp"], {
    env: { ...env, NMEM_BRIDGE_EVENT_HOST: "pi", NMEM_BRIDGE_EVENT_SESSION_ID: session },
    stdio: ["pipe", "pipe", "ignore"], windowsHide: true,
  });
  let stopped = false, active = false, buffer = "", stage = 1;
  const seen = new Set();
  const stop = (failed = false) => {
    if (stopped) return;
    stopped = true;
    onStop();
    clearTimeout(timer);
    child.stdin.destroy();
    child.kill();
    if (failed) status("Bridge wake stopped. Check the inbox and reconnect with /bridge-wake.");
  };
  const timer = setTimeout(() => stop(true), 30000);
  const send = (method, params = {}) => child.stdin.write(JSON.stringify({
    jsonrpc: "2.0", id: stage, method, params: { ...params, _meta: meta },
  }) + "\n");
  for (const source of [child, child.stdin, child.stdout]) source.on("error", () => stop(true));
  child.once("exit", () => stop(true));
  child.stdout.setEncoding("utf8");
  child.stdout.on("data", chunk => {
    if (stopped) return;
    buffer += chunk;
    if (buffer.length > 65536) return stop(true);
    while (!stopped && buffer.includes("\n")) {
      const end = buffer.indexOf("\n");
      let msg;
      try { msg = JSON.parse(buffer.slice(0, end)); } catch { return stop(true); }
      buffer = buffer.slice(end + 1);
      if (msg?.jsonrpc !== "2.0" || msg.error) return stop(true);
      if (stage === 1 && msg.id === 1 && msg.result?.capabilities?.extensions?.[ext]) {
        stage++;
        send("events/list");
      } else if (stage === 2 && msg.id === 2 && Array.isArray(msg.result?.events) &&
                 msg.result.events.some(e => e?.name === name && e.delivery?.includes("push"))) {
        stage++;
        send("events/stream", { name, arguments: {}, cursor: null });
      } else if (stage === 3 && msg.params?._meta?.["io.modelcontextprotocol/subscriptionId"] === 3) {
        if (msg.method === "notifications/events/active") {
          clearTimeout(timer);
          active = true;
          status("Bridge wake is on for this window.");
        } else if (active && msg.method === "notifications/events/event" && msg.params.name === name) {
          const id = msg.params.eventId;
          if (typeof id !== "string" || !id) return stop(true);
          if (seen.has(id)) continue;
          if (seen.size >= 256) seen.delete(seen.values().next().value);
          seen.add(id);
          try { wake(); } catch { return stop(true); }
        } else if (msg.method !== "notifications/events/heartbeat") return stop(true);
      } else return stop(true);
    }
  });
  send("server/discover");
  return () => stop();
}

// Keep busy mail in the subscription, outside Pi's non-cancellable follow-up queue.
export function windowWake(session, current, idle, wake, waitForIdle) {
  let pending = false, stopped = false, waiting = false;
  function settle(aborted) {
    if (stopped || aborted || current() !== session) {
      pending = false;
    } else if (pending && idle()) {
      pending = false;
      wake();
    }
  }
  return {
    mail() {
      pending = true;
      settle(false);
      // Manual /compact can finish or be cancelled without agent_settled.
      // For normal runs Pi delivers agent_settled (including abort) first.
      if (!pending || waiting || !waitForIdle) return;
      waiting = true;
      waitForIdle().then(() => {
        waiting = false;
        settle(false);
      }).catch(() => {
        waiting = false;
        pending = false;
      });
    },
    settle,
    stop() { stopped = true; pending = false; },
  };
}
