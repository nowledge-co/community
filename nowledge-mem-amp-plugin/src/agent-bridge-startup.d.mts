type BridgeEnvironment = Readonly<Record<string, string | undefined>>

export const MAILBOX_TIMEOUT_MS: number
export function bridgeStartupEnabled(env?: BridgeEnvironment): boolean
export function automaticBridgeEnabled(env?: BridgeEnvironment): boolean
export function bridgeAutomaticSessionHint(host: string, sessionId: unknown, env?: BridgeEnvironment): string
export function bridgeStartupHint(env?: BridgeEnvironment, host?: string, sessionId?: unknown): string
type BridgeHint = ((sessionId: unknown, env?: BridgeEnvironment) => string) & { forget(sessionId: string): boolean }
export function createBridgeStartupHint(host?: string, consumeNotices?: boolean): BridgeHint
