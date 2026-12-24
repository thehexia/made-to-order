// Display only. The workflow lives in skills/ and the gates in gate.py, so both work without this.
import { atom, read, update } from 'claude-code'
import type { Hook, Register } from 'claude-code'

import type { Activity, Feature, Status } from '../types'

const PANE = 'factory'
const status = atom({ plugin: 'factory', key: 'status' } as const, null, { shape: 'status-6' })
const IDLE: Activity = { isBusy: false, isQueued: false, startedAmong: null }
const activity = atom({ plugin: 'factory', key: 'activity' } as const, IDLE, { shape: 'activity-1' })

const TICK_MS = 3000
const PULL_REQUEST_TICKS = 20 // GitHub is asked once a minute, and whenever a turn ends

type Dollar = Parameters<Hook<'session.start'>>[0]

type PullRequest = { headRefName: string; state: string }

// Kept by the module: a reload only costs one more look.
let pullRequests: PullRequest[] | null | undefined
let latest = 0
let shown = ''
let names: string[] = []
let timer: { cancel: () => void } | undefined
let ticks = 0

// The stage, cards and lint problems come from factory.py, which the skills use too.
// Null outside a factory repo; undefined if this look failed, which says nothing about the repo.
async function load($: Dollar, askGitHub: boolean): Promise<Status | null | undefined> {
  const script = `${$.plugin.root}/hooks/factory.py`
  const out = await $.process.run(['python3', '-I', script, 'stage']).catch(() => undefined)
  if (out?.exitCode === 2) return null
  if (out?.exitCode !== 0) return undefined
  const { features } = JSON.parse(out.stdout) as Status
  const cards = features.flatMap(f => f.cards)
  if (cards.length && (askGitHub || pullRequests === undefined)) pullRequests = await listPullRequests($)
  for (const card of cards) {
    card.pr = pullRequests
      ? (pullRequests.find(p => p.headRefName.startsWith(`${card.key}-`))?.state.toLowerCase() ?? 'no PR')
      : 'PR unknown'
  }

  return { features }
}

async function listPullRequests($: Dollar): Promise<PullRequest[] | null> {
  return $.process
    .run(['gh', 'pr', 'list', '--state', 'all', '--limit', '100', '--json', 'headRefName,state'])
    .then(
      r => (r.exitCode === 0 ? (JSON.parse(r.stdout) as PullRequest[]) : null),
      () => null,
    )
}

const STEPS = ['propose', 'cards', 'build', 'archive']

// Every step with its mark: done, current, or still to come. Once every card is merged, only the archive is left.
function timeline(f: Feature): { name: string; mark: string; isCurrent: boolean }[] {
  const merged = f.cards.filter(c => c.pr === 'merged').length
  const isFinished = f.cards.length > 0 && merged === f.cards.length
  const at = !isFinished ? STEPS.indexOf(f.stage) : f.archived ? STEPS.length : STEPS.indexOf('archive')

  return STEPS.map((step, i) => ({
    name:
      step === 'build' && f.cards.length ? `build (${merged}/${f.cards.length} merged)`
      : step === 'propose' && i === at && f.written.length ? `propose (written: ${f.written.join(', ')})`
      : step,
    mark: i < at ? '✓' : i === at ? '▶' : '○',
    isCurrent: i === at,
  }))
}

// The factory command that moves a feature on from its stage.
function actions(f: Feature): { command: string; label: string }[] {
  if (f.stage !== 'build') return [{ command: 'factory:next', label: `Next: ${f.stage}` }]
  const unbuilt = f.cards.filter(c => c.pr === 'no PR').length
  if (!unbuilt) return [{ command: 'factory:sync', label: 'Sync board' }]

  return [
    { command: 'factory:build', label: 'Build next card' },
    ...(unbuilt > 1 ? [{ command: 'factory:build all', label: `Build all ${unbuilt}` }] : []),
  ]
}

// Queues the command as if typed; the skill asks for anything it needs. Its turn then keeps the buttons gray.
async function run($: Dollar, line: string) {
  const [command = '', args] = line.split(' ')
  const release = () => update($, activity, a => ({ ...a, isQueued: false }))
  await update($, activity, a => ({ ...a, isQueued: true }))
  $.clock.after(10_000, () => void release())
  if (command === 'factory:feature') await noteStart($)
  await $.command.run({ command, args }).catch(async () => {
    await update($, activity, a => ({ ...a, isQueued: false, startedAmong: null }))
    $.ui.toast(`Could not run it. Type /${line}`)
  })
}

async function refresh($: Dollar, askGitHub = true) {
  const mine = ++latest
  const next = await load($, askGitHub)
  // A slower, older look must not replace a newer one, and an unchanged one needs no redraw.
  if (next === undefined || mine !== latest) return next
  const text = JSON.stringify(next)
  if (text !== shown) {
    shown = text
    await update($, status, () => next)
  }
  // The feature that was started is on its way once its proposal is written, and dropped if its worktree is gone.
  const before = names
  names = next?.features.map(f => f.feature) ?? []
  const { startedAmong } = await read($, activity)
  const started = next?.features.find(f => !startedAmong?.includes(f.feature))
  const isDropped = !started && before.some(name => !startedAmong?.includes(name))
  if (startedAmong && (isDropped || (started && started.stage !== 'propose'))) {
    await update($, activity, a => ({ ...a, startedAmong: null }))
  }

  return next
}

// Remembers which features there were, so the one being started can be told apart.
async function noteStart($: Dollar) {
  const now = await refresh($)
  if (!now) return
  await update($, activity, a => ({ ...a, startedAmong: now.features.map(f => f.feature) }))
  void $.ui.open({ id: PANE, title: 'Factory' })
  track($)
}

// Looks every few seconds while the pane is open, in whatever worktree the session is in by then.
function track($: Dollar) {
  if (timer) return
  let isLooking = false
  timer = $.clock.every(TICK_MS, async () => {
    if (isLooking) return
    isLooking = true
    try {
      const panes = await $.ui.panes()
      if (panes.some(p => p.id === PANE)) await refresh($, ++ticks % PULL_REQUEST_TICKS === 0)
    } catch {
      // The next tick looks again.
    } finally {
      isLooking = false
    }
  })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'factory-status', description: 'Show the factory status pane' })
    await update($, activity, () => IDLE)
    if (await refresh($)) {
      void $.ui.open({ id: PANE, title: 'Factory' })
      track($)
    }

    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) await update($, activity, a => ({ ...a, isBusy: true, isQueued: false }))

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId !== undefined) return next(e)
    await update($, activity, a => ({ ...a, isBusy: false, isQueued: false }))
    const now = await refresh($)
    // Interrupted before it had a worktree: nothing was started after all.
    if (e.reason === 'aborted') {
      await update($, activity, a =>
        now?.features.some(f => !a.startedAmong?.includes(f.feature)) ? a : { ...a, startedAmong: null },
      )
    }

    return next(e)
  })

  // Typed. The button's own command does not come through here, so `run` notes that one.
  on('command.run', { command: 'factory:feature' }, async ($, e, next) => {
    await noteStart($)

    return next(e)
  })

  on('command.run', { command: 'factory-status' }, async $ => {
    if (!(await refresh($))) return { text: 'No .factory.json here. Run /factory:setup.' }
    await update($, activity, a => ({ ...a, startedAmong: null }))
    await $.ui.open({ id: PANE, title: 'Factory' })
    track($)

    return { text: 'Factory pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const now = await read($, status)
    if (!now) return <Text dimColor>No factory in this directory.</Text>
    const { isBusy, isQueued, startedAmong } = await read($, activity)
    const isWaiting = isBusy || isQueued
    const isUnseen = startedAmong !== null && now.features.every(f => startedAmong.includes(f.feature))
    // Buttons have no disabled state, so one that cannot be used is drawn as gray text that takes no press.
    const button = (key: string, label: string, command: string, isOff: boolean) =>
      isOff ? <Text dimColor>[ {label} ]</Text> : <Button key={key} label={label} onPress={() => run($, command)} />

    return (
      <Box flexDirection="column" gap={1}>
        {now.features.map(f => (
          <Box flexDirection="column">
            <Text bold>{f.feature}</Text>
            <Text dimColor>{f.epic || 'no Epic'}</Text>
            <Box flexDirection="column">
              {timeline(f).map(step => (
                <Text bold={step.isCurrent} dimColor={!step.isCurrent}>
                  {step.mark} {step.name}
                </Text>
              ))}
            </Box>
            {f.cards.map(card => (
              <Text dimColor={card.pr === 'merged'}>
                {card.pr === 'no PR' && f.branch.startsWith(`${card.key}-`) ? '▶ ' : ''}
                {card.key} {card.done}/{card.total} {card.pr} · {card.group}
              </Text>
            ))}
            {f.problems.map(problem => (
              <Text color="warning">! {problem}</Text>
            ))}
            <Box gap={2}>
              {actions(f).map(a => button(`${f.feature}:${a.command}`, a.label, a.command, isWaiting))}
            </Box>
          </Box>
        ))}
        {isUnseen && <Text>▶ Starting a new feature…</Text>}
        <Box gap={2}>
          {button('feature', 'New feature', 'factory:feature', isWaiting || startedAmong !== null)}
          {isWaiting && <Text dimColor>working…</Text>}
        </Box>
      </Box>
    )
  })
}
