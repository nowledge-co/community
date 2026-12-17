import * as api from '@deepseek-ai/dsh-session'

// DSH 0.3 separates the event log, attached store and session interface.
const legacy = typeof api.Session?.create === 'function'
const store = legacy ? api : await import('@deepseek-ai/dsh-session-store')
const data = legacy ? null : await import('@deepseek-ai/dsh-session-data')

export async function mountSessions(mount) {
  if (!legacy) {
    await mount(class extends data.SessionDataService {})
    await mount((await import('@deepseek-ai/dsh-session-projection')).default)
  }
  await mount(store.default)
}

export function createSession(id, ctx, meta) {
  if (legacy) return ctx ? ctx.sessions.create(id, { meta }) : api.Session.create(id)
  const log = api.checkSessionLog(id, api.buildSessionHeader(id, meta), [], 0, 'detached')
  const records = new data.ArraySessionData(log, ctx?.sessionData)
  const options = { mode: 'create' }
  if (!ctx) return store.Session.fromData(records, options)
  const session = ctx.sessions.prepare(records, options)
  ctx.sessions.enter(session)
  ctx.sessions.announce(session)
  return session
}
