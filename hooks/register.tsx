// Display only. The workflow lives in skills/ and the gates in gate.py, so both work without this.
import { atom, read, update } from 'claude-code'
import type { Hook, Register } from 'claude-code'

import type { Feature, Status } from '../types'

const PANE = 'factory'
const status = atom({ plugin: 'factory', key: 'status' } as const, null, { shape: 'status-4' })

type Dollar = Parameters<Hook<'session.start'>>[0]

// The stage, cards and lint problems come from factory.py, which the skills use too. Null outside a factory repo.
async function load($: Dollar): Promise<Status | null> {
  const script = `${$.plugin.root}/hooks/factory.py`
  const out = await $.process.run(['python3', '-I', script, 'stage']).catch(() => undefined)
  if (out?.exitCode !== 0) return null
  const { features } = JSON.parse(out.stdout) as Status
  if (features.some(f => f.cards.length)) await addPullRequests($, features)

  return { features }
}

async function addPullRequests($: Dollar, features: Feature[]) {
  const listed = await $.process
    .run(['gh', 'pr', 'list', '--state', 'all', '--limit', '100', '--json', 'headRefName,state'])
    .then(
      r => (r.exitCode === 0 ? (JSON.parse(r.stdout) as { headRefName: string; state: string }[]) : null),
      () => null,
    )
  for (const card of features.flatMap(f => f.cards)) {
    card.pr = listed
      ? (listed.find(p => p.headRefName.startsWith(`${card.key}-`))?.state.toLowerCase() ?? 'no PR')
      : 'PR unknown'
  }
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
            <Text dimColor>{f.epic || 'no Epic'} · {f.status || 'no status'}</Text>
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
            {f.problems.map(problem => (
              <Text color="warning">! {problem}</Text>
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
