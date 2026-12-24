// Display only. The workflow lives in skills/ and the gates in gate.py, so both work without this.
import { atom, read, update } from 'claude-code'
import type { Hook, Register } from 'claude-code'

import type { Card, Feature, Status } from '../types'

const PANE = 'factory'
const status = atom({ plugin: 'factory', key: 'status' } as const, null, { shape: 'status-2' })

type Dollar = Parameters<Hook<'session.start'>>[0]

const readText = ($: Dollar, path: string) => $.fs.read(path).then(String, () => undefined)

// `root` is '' for the session's directory, or a feature worktree's path with a trailing slash.
async function currentFeature($: Dollar, root: string): Promise<string | undefined> {
  const pointer = await readText($, `${root}.specify/feature.json`)
  try {
    const dir = pointer && (JSON.parse(pointer) as { feature_directory?: string }).feature_directory
    if (dir) return dir
  } catch {}
  const entries = await $.fs.list(`${root}specs`).catch(() => [])
  const names = entries.filter(e => e.kind === 'dir').map(e => e.name).sort()
  const last = names[names.length - 1]

  return last && `specs/${last}`
}

// Card keys sit under their phase heading in tasks.md as `Jira: KEY-123`.
function parseCards(tasks: string): Card[] {
  return tasks.split(/^(?=## )/m).flatMap(section => {
    const key = /^\s*Jira:\s*([A-Z][A-Z0-9]*-\d+)/m.exec(section)?.[1]
    if (!key) return []
    const phase = section.split('\n')[0]?.replace(/^##\s*/, '') ?? ''
    const boxes = section.match(/^\s*- \[[ xX]\]/gm) ?? []
    const done = boxes.filter(b => /[xX]/.test(b)).length

    return [{ key, phase, done, total: boxes.length, pr: '' }]
  })
}

async function loadFeature($: Dollar, root: string): Promise<Feature | undefined> {
  const dir = await currentFeature($, root)
  const path = dir && (dir.startsWith('/') ? dir : `${root}${dir}`)
  const spec = path && (await readText($, `${path}/spec.md`))
  if (!dir || !path || !spec) return undefined

  const plan = await readText($, `${path}/plan.md`)
  const tasks = await readText($, `${path}/tasks.md`)
  const cards = tasks ? parseCards(tasks) : []

  if (cards.length) {
    const listed = await $.process
      .run(['gh', 'pr', 'list', '--state', 'all', '--limit', '100', '--json', 'headRefName,state'])
      .then(
        r => (r.exitCode === 0 ? (JSON.parse(r.stdout) as { headRefName: string; state: string }[]) : null),
        () => null,
      )
    for (const card of cards) {
      card.pr = listed
        ? (listed.find(p => p.headRefName.startsWith(`${card.key}-`))?.state.toLowerCase() ?? 'no PR')
        : 'PR unknown'
    }
  }

  const progress = (await readText($, `${path}/factory.json`)) ?? ''
  const stage = !plan
    ? progress.includes('"clarify"') ? 'plan' : 'clarify'
    : !tasks ? 'tasks'
    : cards.length ? 'build'
    : progress.includes('"analyze"') ? 'cards' : 'analyze'
  const epic = /^\W*Epic:\W*([A-Z][A-Z0-9]*-\d+)/m.exec(spec)?.[1] ?? ''

  return { feature: dir.replace(/^.*specs\//, ''), epic, stage, cards }
}

// From the main checkout the features live in worktrees; inside one, there are none below it.
async function load($: Dollar): Promise<Status | null> {
  if ((await readText($, '.factory.json')) === undefined) return null
  const trees = await $.fs.list('.claude/worktrees').catch(() => [])
  const roots = trees.filter(e => e.kind === 'dir').map(e => `.claude/worktrees/${e.name}/`)
  const found = await Promise.all((roots.length ? roots : ['']).map(root => loadFeature($, root)))

  return { features: found.filter(f => f !== undefined) }
}

const STEPS = ['specify', 'clarify', 'plan', 'tasks', 'analyze', 'cards', 'build']

// Every step with its mark: done, current, or still to come. A feature whose cards are all merged is finished.
function timeline(f: Feature): { name: string; mark: string; isCurrent: boolean }[] {
  const merged = f.cards.filter(c => c.pr === 'merged').length
  const isFinished = f.cards.length > 0 && merged === f.cards.length
  const at = isFinished ? STEPS.length : STEPS.indexOf(f.stage)

  return STEPS.map((step, i) => ({
    name: step === 'build' && f.cards.length ? `build (${merged}/${f.cards.length} merged)` : step,
    mark: i < at ? '✓' : i === at ? '▶' : '○',
    isCurrent: i === at,
  }))
}

// The factory command that moves a feature on, matching the table in skills/next.
function actions(f: Feature): { command: string; label: string }[] {
  if (f.stage !== 'build') return [{ command: 'factory:next', label: `Next: ${f.stage}` }]
  const unbuilt = f.cards.filter(c => c.pr === 'no PR').length
  if (!unbuilt) return [{ command: 'factory:sync', label: 'Sync board' }]

  return [
    { command: 'factory:build', label: 'Build next card' },
    ...(unbuilt > 1 ? [{ command: 'factory:build all', label: `Build all ${unbuilt}` }] : []),
  ]
}

// Queues the command as if typed; the skill asks for anything it needs.
async function run($: Dollar, line: string) {
  const [command = '', args] = line.split(' ')
  await $.command.run({ command, args }).catch(() => $.ui.toast(`Could not run it. Type /${line}`))
}

async function refresh($: Dollar) {
  const next = await load($)
  await update($, status, () => next)

  return next
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'factory-status', description: 'Show the factory status pane' })
    if (await refresh($)) void $.ui.open({ id: PANE, title: 'Factory' })

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    await refresh($)

    return next(e)
  })

  on('command.run', { command: 'factory-status' }, async $ => {
    if (!(await refresh($))) return { text: 'No .factory.json here. Run /factory:setup.' }
    await $.ui.open({ id: PANE, title: 'Factory' })

    return { text: 'Factory pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const now = await read($, status)
    if (!now) return <Text dimColor>No factory in this directory.</Text>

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
                {card.key} {card.done}/{card.total} {card.pr} · {card.phase}
              </Text>
            ))}
            <Box gap={2}>
              {actions(f).map(a => (
                <Button key={`${f.feature}:${a.command}`} label={a.label} onPress={() => run($, a.command)} />
              ))}
            </Box>
          </Box>
        ))}
        <Box>
          <Button key="feature" label="New feature" onPress={() => run($, 'factory:feature')} />
        </Box>
      </Box>
    )
  })
}
