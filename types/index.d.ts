export type Card = { key: string; phase: string; done: number; total: number; pr: string }
export type Status = { feature: string; epic: string; stage: string; cards: Card[] }

declare module 'claude-code' {
  interface PluginState {
    factory: { status: Shaped<Status | null> }
  }
}
