// Display only. The workflow lives in skills/ and the gates in gate.py, so both work without this.
import { atom, read, update } from 'claude-code'
import type { Hook, Register } from 'claude-code'

import type { Activity, Card, Feature, Status } from '../types'

const PANE = 'factory'
const status = atom({ plugin: 'factory', key: 'status' } as const, null, { shape: 'status-7' })
const IDLE: Activity = { isBusy: false, isChecking: false, isQueued: false, startedAmong: null }
const activity = atom({ plugin: 'factory', key: 'activity' } as const, IDLE, { shape: 'activity-2' })

const TICK_MS = 3000
const PULL_REQUEST_TICKS = 20 // GitHub is asked once a minute, and whenever a turn ends

type Dollar = Parameters<Hook<'session.start'>>[0]

type PullRequest = { headRefName: string; state: string; url: string }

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
    const pr = pullRequests?.find(p => p.headRefName.startsWith(`${card.key}-`))
    card.pr = pr?.state.toLowerCase() ?? (pullRequests ? 'no PR' : 'PR unknown')
    card.url = pr?.url ?? ''
  }

  return { features }
}

async function listPullRequests($: Dollar): Promise<PullRequest[] | null> {
  return $.process
    .run(['gh', 'pr', 'list', '--state', 'all', '--limit', '100', '--json', 'headRefName,state,url'])
    .then(
      r => (r.exitCode === 0 ? (JSON.parse(r.stdout) as PullRequest[]) : null),
      () => null,
    )
}

const STEPS = ['propose', 'cards', 'build', 'archive']
const FILES = ['proposal', 'specs', 'design', 'tasks']

const title = (word: string) => word.charAt(0).toUpperCase() + word.slice(1)

// How many steps are behind the feature. Once every card is merged, only the archive is left.
function stepsDone(f: Feature): number {
  if (!f.cards.length || f.cards.some(c => c.pr !== 'merged')) return STEPS.indexOf(f.stage)

  return f.archived ? STEPS.length : STEPS.indexOf('archive')
}

type Look = { mark: string; text: string; color: string | undefined }

const PR_LOOKS: Record<string, Look> = {
  merged: { mark: '✓', text: 'merged', color: 'success' },
  open: { mark: '●', text: 'in review', color: 'suggestion' },
  closed: { mark: '✗', text: 'PR closed', color: 'error' },
  'PR unknown': { mark: '○', text: 'PR unknown', color: undefined },
}

// What a card's row says. Without a color it is drawn dim: nothing is happening there.
function look(card: Card, f: Feature): Look {
  const known = PR_LOOKS[card.pr]
  if (known) return known
  if (f.branch.startsWith(`${card.key}-`)) return { mark: '▶', text: 'in progress', color: 'claude' }
  const first = card.depends?.find(key => f.cards.some(c => c.key === key && c.pr === 'no PR'))

  return { mark: '○', text: first ? `after ${first}` : 'to do', color: undefined }
}

// The factory command that moves a feature on from its stage.
function actions(f: Feature): { command: string; label: string }[] {
  if (f.stage !== 'build') return [{ command: 'factory:next', label: f.stage === 'cards' ? 'Create cards' : 'Continue proposal' }]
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

// A turn ends while its reviewer still works in the background, so the end of a turn is not the end of a build.
// The session's own state covers both. Undefined where it is not known.
async function isSessionBusy($: Dollar): Promise<boolean | undefined> {
  const state = await $.session.info().then(i => i.state, () => undefined)

  return state && state.status !== 'idle'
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
      const isBusy = await isSessionBusy($)
      if (isBusy !== undefined && isBusy !== (await read($, activity)).isBusy) {
        await update($, activity, a => ({ ...a, isBusy }))
      }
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
    // Also runs when the plugin reloads, which can be in the middle of a build.
    const isBusy = (await isSessionBusy($)) ?? false
    await update($, activity, () => ({ ...IDLE, isBusy }))
    if (await refresh($)) {
      void $.ui.open({ id: PANE, title: 'Factory' })
      track($)
    }

    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) await update($, activity, a => ({ ...a, isBusy: true, isChecking: false, isQueued: false }))

    return next(e)
  })

  on('session.state', async ($, e, next) => {
    await update($, activity, a => ({ ...a, isBusy: e.status !== 'idle' }))

    return next(e)
  })

  // The session's state leaves out background commands. Only the checks count: a dev server may run for good.
  on('classic.Stop', async ($, e, next) => {
    const isChecking = (e.background_tasks ?? []).some(t => /factory\.py\W+verify\b/.test(t.command ?? ''))
    await update($, activity, a => ({ ...a, isChecking }))

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId !== undefined) return next(e)
    const isBusy = (await isSessionBusy($)) ?? false
    await update($, activity, a => ({ ...a, isBusy, isQueued: false }))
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
    await update($, activity, a => ({ ...a, isChecking: false, startedAmong: null }))
    await $.ui.open({ id: PANE, title: 'Factory' })
    track($)

    return { text: 'Factory pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Link, Progress } = $.ui.resolve(e)
    const now = await read($, status)
    if (!now) return <Text dimColor>No factory in this directory.</Text>
    const { isBusy, isChecking, isQueued, startedAmong } = await read($, activity)
    const isWaiting = isBusy || isChecking || isQueued
    const isUnseen = startedAmong !== null && now.features.every(f => startedAmong.includes(f.feature))
    const isNarrow = e.props.bodyColumns < 48

    // A minimized pane: what reads at a glance, and nothing to press.
    if (e.props.placement === 'widget') {
      return (
        <Box flexDirection="column">
          {now.features.map(f => (
            <Box gap={1} justifyContent="space-between">
              <Text bold wrap="truncate-end">{f.feature}</Text>
              <Text dimColor>{title(STEPS[stepsDone(f)] ?? 'complete')}</Text>
            </Box>
          ))}
          <Text color={isWaiting ? 'claude' : undefined} dimColor={!isWaiting}>{isWaiting ? '● Working' : '○ Ready'}</Text>
        </Box>
      )
    }

    // Buttons have no disabled state, so one that cannot be used is drawn as gray text that takes no press.
    const button = (key: string, label: string, command: string, isOff: boolean, isMain: boolean) =>
      isOff ? (
        <Text dimColor>[ {label} ]</Text>
      ) : (
        <Button key={key} label={label} variant={isMain ? 'primary' : 'secondary'} onPress={() => run($, command)} />
      )

    const steps = (done: number) => (
      <Box columnGap={isNarrow ? 1 : 2} flexWrap="wrap">
        {STEPS.map((step, i) => (
          <Text bold={i === done} color={i < done ? 'success' : i === done ? 'claude' : undefined} dimColor={i > done}>
            {i < done ? '✓' : i === done ? '●' : '○'} {title(step)}
          </Text>
        ))}
      </Box>
    )

    // Counts and statuses each keep a column of one width, so the rows read as a table.
    const cardRows = (f: Feature) => {
      const rows = f.cards.map(card => {
        const { mark, text, color } = look(card, f)
        const number = card.url.split('/').pop()

        return { card, mark, color, text: number ? `${text} #${number}` : text, count: `${card.done}/${card.total}` }
      })
      const width = (texts: string[]) => Math.max(...texts.map(text => text.length))
      const keyWidth = width(rows.map(row => row.card.key))
      const countWidth = width(rows.map(row => row.count))
      const textWidth = width(rows.map(row => row.text))

      return rows.map(({ card, mark, color, text, count }) => {
        const isQuiet = !color || card.pr === 'merged'
        const label = <Text color={color} dimColor={!color}>{text}</Text>

        return (
          <Box gap={1}>
            <Box flexShrink={0}>
              <Text color={color} dimColor={!color}>{mark}</Text>
            </Box>
            <Box flexShrink={0} minWidth={keyWidth}>
              <Text bold={!isQuiet} dimColor={isQuiet}>{card.key}</Text>
            </Box>
            <Box flexGrow={1} flexShrink={1} minWidth={0}>
              <Text wrap="truncate-end" dimColor={isQuiet}>{card.group.replace(/^\d+\.\s*/, '')}</Text>
            </Box>
            {!isNarrow && (
              <Box flexShrink={0} minWidth={countWidth} justifyContent="flex-end">
                <Text dimColor tabular>{count}</Text>
              </Box>
            )}
            <Box flexShrink={0} minWidth={textWidth}>
              {/* A terminal that cannot draw links would print the whole address here. */}
              {card.url && e.surface !== 'terminal' ? <Link href={card.url}>{label}</Link> : label}
            </Box>
          </Box>
        )
      })
    }

    const bar = (value: number, max: number) => {
      if (e.surface !== 'terminal') return <Progress label="Tasks" value={value} max={max} valueText={`${value} of ${max}`} />
      const room = Math.max(1, e.props.bodyColumns - 4) // the card's border and padding
      const filled = max ? Math.round((value / max) * room) : 0

      return (
        <Text wrap="truncate-end">
          <Text color="claude">{'━'.repeat(filled)}</Text>
          <Text color="promptBorder">{'─'.repeat(room - filled)}</Text>
        </Text>
      )
    }

    const panel = (f: Feature) => {
      const done = stepsDone(f)
      const isComplete = done === STEPS.length
      const total = f.cards.reduce((sum, c) => sum + c.total, 0)
      const ticked = f.cards.reduce((sum, c) => sum + c.done, 0)
      const merged = f.cards.filter(c => c.pr === 'merged').length

      return (
        <Box flexDirection="column" rowGap={1} borderStyle="round" borderColor="promptBorder" paddingX={1}>
          <Box flexDirection="column">
            <Box gap={2} justifyContent="space-between">
              <Box flexShrink={1} minWidth={0}>
                <Text bold wrap="truncate-end">{f.feature}</Text>
              </Box>
              <Box flexShrink={0}>
                <Text dimColor>{f.epic || 'no Epic'}</Text>
              </Box>
            </Box>
            {isComplete ? <Text color="success">✓ Complete · {merged} merged</Text> : steps(done)}
          </Box>
          {f.stage === 'propose' && (
            <Box columnGap={isNarrow ? 1 : 2} flexWrap="wrap">
              {FILES.map(file => (
                <Text dimColor={!f.written.includes(file)}>{f.written.includes(file) ? '✓' : '·'} {file}</Text>
              ))}
            </Box>
          )}
          {!isComplete && f.cards.length > 0 && (
            <Box flexDirection="column">
              {bar(ticked, total)}
              <Box gap={2} justifyContent="space-between">
                <Text dimColor>{ticked}/{total} tasks</Text>
                <Text dimColor>{merged}/{f.cards.length} merged</Text>
              </Box>
            </Box>
          )}
          {!isComplete && f.cards.length > 0 && <Box flexDirection="column">{cardRows(f)}</Box>}
          {f.problems.length > 0 && (
            <Box flexDirection="column">
              <Text bold color="warning">Needs attention</Text>
              {f.problems.map(problem => (
                <Box gap={1}>
                  <Text color="warning">!</Text>
                  <Box flexShrink={1} minWidth={0}>
                    <Text>{problem.replace(/^\S*openspec\/changes\/(archive\/)?[^/\s]+\//, '')}</Text>
                  </Box>
                </Box>
              ))}
            </Box>
          )}
          <Box columnGap={2} flexWrap="wrap">
            {actions(f).map((a, i) =>
              button(`${f.feature}:${a.command}`, a.label, a.command, isWaiting, i === 0 && !isComplete),
            )}
          </Box>
        </Box>
      )
    }

    return (
      <Box flexDirection="column" rowGap={1}>
        {now.features.map(panel)}
        {isUnseen && <Text color="claude">● Starting a new feature…</Text>}
        {!now.features.length && !isUnseen && (
          <Box flexDirection="column">
            <Text bold>No features yet</Text>
            <Text dimColor>Describe one to get an Epic, a proposal and cards.</Text>
          </Box>
        )}
        <Box gap={2} justifyContent="space-between" paddingX={1}>
          {button('feature', 'New feature', 'factory:feature', isWaiting || startedAmong !== null, !now.features.length)}
          <Text color={isWaiting ? 'claude' : undefined} dimColor={!isWaiting}>
            {isChecking && !isBusy ? '● Running checks' : isWaiting ? '● Working' : '○ Ready'}
          </Text>
        </Box>
      </Box>
    )
  })
}
