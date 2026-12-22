import { execFileSync } from 'node:child_process'
import { accessSync, constants, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { delimiter, isAbsolute, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { windowsCommandLine, windowsComspec } from './bridge-windows-command.mjs'

function run(args) {
  const executable = cliExecutable()
  if (!executable) throw new Error('nmem executable not found')
  const options = { encoding: 'utf8', timeout: 10000, maxBuffer: 1024 * 1024, windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'] }
  if (process.platform === 'win32' && /\.(cmd|bat)$/i.test(executable)) {
    return execFileSync(windowsComspec(process.env), ['/d', '/s', '/c', `"${windowsCommandLine([executable, ...args])}"`], { ...options, windowsVerbatimArguments: true })
  }
  return execFileSync(executable, args, options)
}

function cliExecutable() {
  const names = process.env.NMEM_CLI_PATH ? [process.env.NMEM_CLI_PATH] : process.platform === 'win32' ? ['nmem.exe', 'nmem.cmd'] : ['nmem']
  for (const name of names) {
    const candidates = isAbsolute(name) ? [name] : (process.env.PATH || '').split(delimiter).map(dir => join(dir, name))
    for (const path of candidates) {
      try { accessSync(path, process.platform === 'win32' ? constants.F_OK : constants.X_OK); return path } catch { /* Try the next candidate. */ }
    }
  }
  return null
}

function context() {
  const args = ['--json', 'context', '--source-app', 'droid']
  for (const [flag, value] of [['--agent-id', process.env.NMEM_AGENT_ID], ['--host-agent-id', process.env.NMEM_HOST_AGENT_ID], ['--space', process.env.NMEM_SPACE || process.env.NMEM_SPACE_ID]]) {
    if (value) args.push(flag, value)
  }
  try {
    const value = JSON.parse(run(args))
    const content = value.rendered_markdown || value.markdown || value.content
    if (typeof content === 'string' && content) return content
  } catch { /* Fall back to Working Memory. */ }
  try {
    const value = JSON.parse(run(['--json', 'wm', 'read']))
    if (value.exists && typeof value.content === 'string' && value.content) return value.content
  } catch { /* Fall back to the legacy local file. */ }
  try { return readFileSync(join(homedir(), 'ai-now', 'memory.md'), 'utf8') } catch { return '' }
}

const mode = process.argv[2]
if (mode === 'startup' || mode === 'compact') {
  const content = context()
  if (content) process.stdout.write(content + '\n')
  if (mode === 'compact') process.stdout.write('\n---\nContext was compacted. If you discovered important insights, distill them before continuing:\n  nmem --json m add "<insight>" -t "<short title>" -i 0.8 -s droid\n')
} else if (mode === 'bridge-startup') {
  const flag = String(process.env.NMEM_BRIDGE_INBOX_ON_START ?? '').trim().toLowerCase()
  if (!['0', 'false', 'no', 'off'].includes(flag) && process.env.NMEM_AGENT_CONTEXT?.trim()) process.stdout.write(readFileSync(fileURLToPath(new URL('./bridge-startup.txt', import.meta.url)), 'utf8'))
} else if (mode === 'prompt') {
  if (cliExecutable()) {
    process.stdout.write('[Nowledge Mem] Search past knowledge with nmem --json m search "query". Search prior sessions with nmem --json t search "query" -n 5. Save durable insights with nmem --json m add "content" -t "Title" -i 0.8 -s droid. For resumable checkpoints, use nmem --json t create -t "Session Handoff - <topic>" -c "Goal: ... Decisions: ... Files: ... Risks: ... Next: ..." -s droid. Do not claim save-thread unless a real Droid transcript importer exists.')
  }
}
