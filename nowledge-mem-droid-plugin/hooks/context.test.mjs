import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync, chmodSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const entry = fileURLToPath(new URL('./context.mjs', import.meta.url))

test('lifecycle registrations use the cross-platform entrypoint', () => {
  const hooks = JSON.parse(readFileSync(fileURLToPath(new URL('./hooks.json', import.meta.url)), 'utf8')).hooks
  const items = [...hooks.SessionStart, ...hooks.UserPromptSubmit].flatMap(group => group.hooks)
  const modes = items.filter(hook => hook.args?.[0]?.endsWith('/context.mjs')).map(hook => hook.args[1]).sort()
  assert.deepEqual(modes, ['bridge-startup', 'compact', 'prompt', 'startup'])
  assert.ok(items.filter(hook => hook.args?.[0]?.endsWith('/context.mjs')).every(hook => hook.command === 'node'))
})

test('missing Node is detectable before upgrading and recovery is documented', () => {
  const emptyPath = mkdtempSync(join(tmpdir(), 'droid-no-node-'))
  const result = spawnSync('node', ['--version'], { env: { ...process.env, PATH: emptyPath }, encoding: 'utf8' })
  assert.equal(result.error?.code, 'ENOENT')
  const readme = readFileSync(fileURLToPath(new URL('../README.md', import.meta.url)), 'utf8')
  assert.match(readme, /before.{0,30}updating/is)
  assert.match(readme, /node --version/)
  assert.match(readme, /nmem wm read/)
  assert.match(readme, /restart Droid/i)
})

test('startup returns context and passes identity and space', () => {
  const dir = mkdtempSync(join(tmpdir(), 'droid-context-'))
  const windows = process.platform === 'win32'
  const cli = join(dir, windows ? 'nmem.cmd' : 'nmem')
  const capture = join(dir, 'args')
  writeFileSync(cli, windows
    ? '@echo off\r\necho %* > "%CAPTURE%"\r\necho {"rendered_markdown":"context marker"}\r\n'
    : '#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURE"\nprintf \'{"rendered_markdown":"context marker"}\'\n')
  chmodSync(cli, 0o755)
  const result = spawnSync(process.execPath, [entry, 'startup'], { encoding: 'utf8', env: { ...process.env, NMEM_CLI_PATH: cli, NMEM_AGENT_ID: 'agent', NMEM_SPACE: 'space', CAPTURE: capture } })
  assert.equal(result.status, 0)
  assert.equal(result.stdout, 'context marker\n')
  assert.match(readFileSync(capture, 'utf8').replaceAll('"', ''), /--agent-id\s+agent\s+--space\s+space/)
})

test('bridge startup hint is enabled by default with context and respects opt-out', () => {
  const expected = readFileSync(fileURLToPath(new URL('./bridge-startup.txt', import.meta.url)), 'utf8')
  const baseEnv = { ...process.env, NMEM_AGENT_CONTEXT: 'approved' }
  delete baseEnv.NMEM_BRIDGE_INBOX_ON_START
  assert.equal(spawnSync(process.execPath, [entry, 'bridge-startup'], { encoding: 'utf8', env: baseEnv }).stdout, expected)
  assert.equal(spawnSync(process.execPath, [entry, 'bridge-startup'], { encoding: 'utf8', env: { ...baseEnv, NMEM_BRIDGE_INBOX_ON_START: '1' } }).stdout, expected)
  assert.equal(spawnSync(process.execPath, [entry, 'bridge-startup'], { encoding: 'utf8', env: { ...baseEnv, NMEM_BRIDGE_INBOX_ON_START: '0' } }).stdout, '')
  assert.equal(spawnSync(process.execPath, [entry, 'bridge-startup'], { encoding: 'utf8', env: { ...baseEnv, NMEM_AGENT_CONTEXT: '' } }).stdout, '')
})

test('compact uses Working Memory after context fails', () => {
  const dir = mkdtempSync(join(tmpdir(), 'droid-fallback-'))
  const windows = process.platform === 'win32'
  const cli = join(dir, windows ? 'nmem.cmd' : 'nmem')
  writeFileSync(cli, windows
    ? '@echo off\r\nif "%~2"=="context" exit /b 1\r\necho {"exists":true,"content":"working memory marker"}\r\n'
    : '#!/bin/sh\nif [ "$2" = context ]; then exit 1; fi\nprintf \'{"exists":true,"content":"working memory marker"}\'\n')
  chmodSync(cli, 0o755)
  const result = spawnSync(process.execPath, [entry, 'compact'], { encoding: 'utf8', env: { ...process.env, NMEM_CLI_PATH: cli } })
  assert.equal(result.status, 0)
  assert.match(result.stdout, /working memory marker/)
  assert.match(result.stdout, /Context was compacted/)
})
