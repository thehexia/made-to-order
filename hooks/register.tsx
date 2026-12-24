// Display only. The workflow lives in skills/ and the gates in gate.py, so both work without this.
import { atom, read, update } from 'claude-code'
import type { Hook, Register } from 'claude-code'

import type { Card, Status } from '../types'

const PANE = 'factory'
const status = atom({ plugin: 'factory', key: 'status' } as const, null, { shape: 'status-1' })

type Dollar = Parameters<Hook<'session.start'>>[0]

const readText = ($: Dollar, path: string) => $.fs.read(path).then(String, () => undefined)

async function currentFeature($: Dollar): Promise<string | undefined> {
  const pointer = await readText($, '.specify/feature.json')
  try {
    const dir = pointer && (JSON.parse(pointer) as { feature_directory?: string }).feature_directory
    if (dir) return dir
  } catch {}
  const entries = await $.fs.list('specs').catch(() => [])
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

async function load($: Dollar): Promise<Status | null> {
  if ((await readText($, '.factory.json')) === undefined) return null
  const dir = await currentFeature($)
  const spec = dir && (await readText($, `${dir}/spec.md`))
  if (!dir || !spec) return { feature: '', epic: '', stage: 'start', cards: [] }

  const plan = await readText($, `${dir}/plan.md`)
  const tasks = await readText($, `${dir}/tasks.md`)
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

  const progress = (await readText($, `${dir}/factory.json`)) ?? ''
  const stage = !plan
    ? progress.includes('"clarify"') ? 'plan' : 'clarify'
    : !tasks ? 'tasks'
    : cards.length ? 'build'
    : progress.includes('"analyze"') ? 'cards' : 'analyze'
  const epic = /^\W*Epic:\W*([A-Z][A-Z0-9]*-\d+)/m.exec(spec)?.[1] ?? ''

  return { feature: dir.replace(/^.*specs\//, ''), epic, stage, cards }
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
    const { Box, Text } = $.ui.resolve(e)
    const now = await read($, status)
    if (!now) return <Text dimColor>No factory in this directory.</Text>

    return (
      <Box flexDirection="column">
        <Text bold>{now.feature || 'No feature yet: /factory:feature'}</Text>
        {now.feature !== '' && (
          <Text>
            {now.epic || 'no Epic'} · {now.stage}
          </Text>
        )}
        {now.cards.map(card => (
          <Text dimColor={card.pr === 'merged'}>
            {card.key} {card.done}/{card.total} {card.pr} · {card.phase}
          </Text>
        ))}
      </Box>
    )
  })
}
