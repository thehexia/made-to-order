import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

const feature = (name: string, more: object = {}) => ({
  feature: name,
  worktree: '',
  branch: `spec/${name}`,
  epic: 'NZRO-1',
  stage: 'build',
  written: ['proposal', 'specs', 'tasks'],
  archived: false,
  cards: [{ key: 'NZRO-2', group: '1. Setup', depends: null, done: 1, total: 2 }],
  problems: [],
  ...more,
})

const PANE = {
  plugin: 'factory',
  component: 'Pane',
  requestId: 'factory',
  surface: 'terminal',
  props: {
    title: 'Factory',
    isFocused: false,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

// The world beneath the pane: what factory.py and gh answer, and the commands that were run.
function world(on: On, features: object[]) {
  const it = { features, pr: '[]', ran: [] as string[], state: 'idle' as 'busy' | 'idle', clock: mock.clock(on) }
  on('command.register', () => ({ value: { command: 'factory-status' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.panes', () => ({ value: [{ id: 'factory', title: 'Factory', isShown: true, isFocused: false, isPlaced: true }] }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.info', () => ({ value: { state: { status: it.state } } }) as never)
  on('session.state', (_, e) => ({ status: e.status }))
  on('turn.start', (_, e) => {
    it.state = 'busy'

    return { turnId: e.turnId }
  })
  on('turn.complete', () => ({ text: '' }))
  on('process.run', (_, e) => ({
    value: {
      exitCode: 0,
      stdout: e.argv[0] === 'gh' ? it.pr : JSON.stringify({ features: it.features }),
      stderr: '',
      isStdoutTruncated: false,
      isStderrTruncated: false,
    },
  }))
  on('command.run', (_, e) => {
    it.ran.push(`${e.command} ${e.args}`.trim())

    return {}
  })

  return it
}

// The session says so itself, after the turn's end and once no agent is left running.
async function idle($: Parameters<Parameters<typeof test>[1]>[0], it: { state: string }) {
  it.state = 'idle'
  await $.session.state({ status: 'idle' })
}

const START = { cwd: '/', surface: 'terminal', isInteractive: true } as const

test('the pane shows the feature, Epic, cards and problems', async ($, on) => {
  const it = world(on, [feature('login', { problems: ['openspec/changes/login/tasks.md: NZRO-2 has no `Depends:` line'] })])
  it.pr = '[{"headRefName":"NZRO-2-setup","state":"OPEN"}]'
  await $.session.start(START)
  const ui = await $.ui.mount(PANE)

  expect(await ui.find({ type: 'Text', text: /NZRO-1/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /✓ cards/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /▶ build \(0\/1 merged\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /NZRO-2 1\/2 open/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /no `Depends:`/ })).toBeDefined()

  await ui.press({ key: 'login:factory:sync' })
  expect(it.ran).toEqual(['factory:sync'])
})

test('starting a feature grays the button until its proposal is written, and the pane follows along', async ($, on) => {
  const it = world(on, [feature('login')])
  await $.session.start(START)
  const ui = await $.ui.mount(PANE)
  const newFeature = () => ui.find({ type: 'Button', key: 'feature' })
  expect(await newFeature()).toBeDefined()

  await ui.press({ key: 'feature' })
  expect(it.ran).toEqual(['factory:feature'])
  expect(await newFeature()).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /\[ New feature \]/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Starting a new feature/ })).toBeDefined()

  // The worktree appears mid-turn: only the timer can notice it.
  await $.turn.start({ text: '', turnId: 't1' })
  it.features = [feature('login'), feature('calc', { stage: 'propose', written: ['proposal'], cards: [] })]
  await it.clock.advance(3000)
  expect(await ui.find({ type: 'Text', text: /▶ propose \(written: proposal\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Starting a new feature/ })).toBeUndefined()
  expect(await ui.find({ type: 'Button', key: 'login:factory:build' })).toBeUndefined()

  it.features = [feature('login'), feature('calc', { stage: 'cards', cards: [] })]
  await it.clock.advance(3000)
  expect(await newFeature()).toBeUndefined()
  await $.turn.complete({ text: '', turnId: 't1', reason: 'answer', durationMs: 1 } as never)
  expect(await newFeature()).toBeUndefined()
  await idle($, it)
  expect(await newFeature()).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'calc:factory:next' })).toBeDefined()
})

test('a typed /factory:feature is noticed, and interrupting or dropping it gives the button back', async ($, on) => {
  const it = world(on, [feature('login')])
  await $.session.start(START)
  const ui = await $.ui.mount(PANE)

  await $.command.run({ command: 'factory:feature', args: 'a calculator' } as never)
  await $.turn.start({ text: '', turnId: 't1' })
  expect(await ui.find({ type: 'Text', text: /Starting a new feature/ })).toBeDefined()
  await $.turn.complete({ text: '', turnId: 't1', reason: 'aborted', durationMs: 1 } as never)
  await idle($, it)
  expect(await ui.find({ type: 'Button', key: 'feature' })).toBeDefined()

  await $.command.run({ command: 'factory:feature', args: 'a calculator' } as never)
  it.features = [feature('login'), feature('calc', { stage: 'propose', written: [], cards: [] })]
  await it.clock.advance(3000)
  expect(await ui.find({ type: 'Button', key: 'feature' })).toBeUndefined()
  it.features = [feature('login')]
  await it.clock.advance(3000)
  expect(await ui.find({ type: 'Button', key: 'feature' })).toBeDefined()
})

test('the build buttons stay gray while a reviewer or the checks run after the turn has ended', async ($, on) => {
  const it = world(on, [feature('login')])
  on('classic.Stop', () => ({}))
  await $.session.start(START)
  const ui = await $.ui.mount(PANE)
  const build = () => ui.find({ type: 'Button', key: 'login:factory:build' })
  const end = { text: '', turnId: 't1', reason: 'answer', durationMs: 1 } as never
  expect(await build()).toBeDefined()

  await $.turn.start({ text: '', turnId: 't1' })
  await $.turn.complete(end) // the reviewer is still at work
  expect(await build()).toBeUndefined()
  await it.clock.advance(3000)
  expect(await build()).toBeUndefined()
  await $.session.start(START) // the plugin reloads
  expect(await build()).toBeUndefined()

  await idle($, it)
  expect(await build()).toBeDefined()

  const stop = (command: string) =>
    $.classic.Stop({ background_tasks: [{ id: 'b1', type: 'shell', status: 'running', description: '', command }] } as never)
  await $.turn.start({ text: '', turnId: 't2' })
  await stop('python3 -I "/p/hooks/factory.py" verify')
  await $.turn.complete(end)
  await idle($, it)
  expect(await build()).toBeUndefined()
  await $.turn.start({ text: '', turnId: 't3' })
  await stop('npm run dev')
  await $.turn.complete(end)
  await idle($, it)
  expect(await build()).toBeDefined()
})
