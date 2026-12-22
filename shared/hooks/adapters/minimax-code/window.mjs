import { bridgeNoticeHint, closeLocalBridgeSession, hasBridgeNoticeCache, readBridgeHookInput, validBridgeSession } from './agent-bridge-notices.mjs'

const event = readBridgeHookInput()
const id = event.session_id
if (!event.agent_id && !event.agent_type && validBridgeSession(id)) {
  if (event.hook_event_name === 'SessionEnd') {
    closeLocalBridgeSession('minimax', id)
  } else if (event.hook_event_name === 'UserPromptSubmit' && hasBridgeNoticeCache()) {
    const additionalContext = bridgeNoticeHint('minimax', id)
    if (additionalContext) process.stdout.write(JSON.stringify({
      hookSpecificOutput: {hookEventName: 'UserPromptSubmit', additionalContext},
    }))
  }
}
