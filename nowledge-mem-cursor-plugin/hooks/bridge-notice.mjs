import { bridgeSessionHint, closeLocalBridgeSession, readBridgeHookInput, bridgeNoticeHint } from './agent-bridge-notices.mjs';

const BRIDGE_DISABLE_VALUES = new Set(['0', 'false', 'no', 'off']);
const bridgeStartupEnabled = (env = process.env) =>
  !BRIDGE_DISABLE_VALUES.has(String(env.NMEM_BRIDGE_INBOX_ON_START ?? '').trim().toLowerCase()) &&
  Boolean(env.NMEM_AGENT_CONTEXT?.trim());

const input = readBridgeHookInput();
const session = input.conversation_id || input.session_id;
let hint = '';
if (input.hook_event_name === 'sessionEnd') {
  closeLocalBridgeSession('cursor', session);
} else if (input.hook_event_name === 'sessionStart' && bridgeStartupEnabled(process.env)) {
  hint = bridgeSessionHint('cursor', session);
} else if (input.hook_event_name === 'postToolUse') {
  hint = bridgeNoticeHint('cursor', session, process.env, undefined, 'tool');
}

process.stdout.write(JSON.stringify(hint ? {additional_context: hint} : {}) + '\n');
