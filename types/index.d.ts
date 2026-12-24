export type Card = { key: string; group: string; depends: string[] | null; done: number; total: number; pr: string }
export type Feature = {
  feature: string
  worktree: string
  epic: string
  stage: string
  archived: boolean
  cards: Card[]
  problems: string[]
}
export type Status = { features: Feature[] }

declare module 'claude-code' {
  interface PluginState {
    factory: { status: Shaped<Status | null> }
  }
}
