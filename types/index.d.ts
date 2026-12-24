export type Card = { key: string; phase: string; done: number; total: number; pr: string }
export type Feature = { feature: string; epic: string; stage: string; cards: Card[] }
export type Status = { features: Feature[] }

declare module 'claude-code' {
  interface PluginState {
    factory: { status: Shaped<Status | null> }
  }
}
