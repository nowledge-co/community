import { bridgeSessionHint, closeLocalBridgeSession, readBridgeHookInput, bridgeNoticeHint } from './agent-bridge-notices.mjs';
import { bridgeAutomaticSessionHint, bridgeStartupEnabled } from './agent-bridge-startup.mjs';

const input = readBridgeHookInput();
const session = input.conversation_id || input.session_id;
let hint = '';
if (input.hook_event_name === 'sessionEnd') {
  closeLocalBridgeSession('cursor', session);
} else if (input.hook_event_name === 'sessionStart') {
  const parts = [];
  if (bridgeStartupEnabled(process.env)) {
    const sessionHint = bridgeSessionHint('cursor', session);
    if (sessionHint) parts.push(sessionHint);
  }
  const autoHint = bridgeAutomaticSessionHint('cursor', session, process.env);
  if (autoHint) parts.push(autoHint);
  hint = parts.join('\n\n');
} else if (input.hook_event_name === 'postToolUse') {
  hint = bridgeNoticeHint('cursor', session, process.env, undefined, 'tool');
}

process.stdout.write(JSON.stringify(hint ? {additional_context: hint} : {}) + '\n');
