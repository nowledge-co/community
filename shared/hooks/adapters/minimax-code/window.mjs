import { statSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { bridgeNoticeHint, closeLocalBridgeSession, hasBridgeNoticeCache, readBridgeHookInput, validBridgeSession } from './agent-bridge-notices.mjs'

const event = readBridgeHookInput()
const id = event.session_id
function noticesEnabled() {
  try {
    return statSync(join(homedir(), '.nowledge-mem', 'bridge-hooks', 'minimax-notices')).isFile()
  } catch { return false }
}
if (!event.agent_id && !event.agent_type && validBridgeSession(id) && noticesEnabled()) {
  if (event.hook_event_name === 'SessionEnd') {
    closeLocalBridgeSession('minimax', id)
  } else if (event.hook_event_name === 'UserPromptSubmit' && hasBridgeNoticeCache()) {
    const additionalContext = bridgeNoticeHint('minimax', id)
    if (additionalContext) process.stdout.write(JSON.stringify({
      hookSpecificOutput: {hookEventName: 'UserPromptSubmit', additionalContext},
    }))
  }
}
