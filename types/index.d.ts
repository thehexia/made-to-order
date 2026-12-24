export type Card = { key: string; group: string; depends: string[] | null; done: number; total: number; pr: string }
export type Feature = {
  feature: string
  worktree: string
  branch: string
  epic: string
  stage: string
  written: string[]
  archived: boolean
  cards: Card[]
  problems: string[]
}
export type Status = { features: Feature[] }
export type Activity = {
  isBusy: boolean // a turn is running
  isQueued: boolean // a button was pressed and its turn has not started yet
  startedAmong: string[] | null // the features there were when a new one was started, until its proposal is written
}

declare module 'claude-code' {
  interface PluginState {
    factory: { status: Shaped<Status | null>; activity: Shaped<Activity> }
  }
}
