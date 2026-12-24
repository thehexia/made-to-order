import { expect, test } from 'claude-code/testing'

const STAGE = JSON.stringify({
  features: [
    {
      feature: '001-login',
      worktree: '',
      epic: 'NZRO-1',
      stage: 'build',
      status: 'Approved',
      cards: [{ key: 'NZRO-2', phase: 'Phase 1: Setup', depends: null, done: 1, total: 2 }],
      problems: ['specs/001-login/tasks.md: NZRO-2 has no `Depends:` line'],
    },
  ],
})

test('the pane shows the feature, Epic, cards and problems', async ($, on) => {
  on('command.register', () => ({ value: { command: 'factory-status' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('process.run', (_, e) => ({
    value: {
      exitCode: 0,
      stdout: e.argv[0] === 'gh' ? '[{"headRefName":"NZRO-2-setup","state":"OPEN"}]' : STAGE,
      stderr: '',
      isStdoutTruncated: false,
      isStderrTruncated: false,
    },
  }))

  const ran: string[] = []
  on('command.run', (_, e) => {
    ran.push(`${e.command} ${e.args}`.trim())

    return {}
  })

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({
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
  })

  expect(await ui.find({ type: 'Text', text: /NZRO-1/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /✓ analyze/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /▶ build \(0\/1 merged\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /NZRO-2 1\/2 open/ })).toBeDefined()

  expect(await ui.find({ type: 'Text', text: /no `Depends:`/ })).toBeDefined()

  await ui.press({ key: '001-login:factory:sync' })
  await ui.press({ key: 'feature' })
  expect(ran).toEqual(['factory:sync', 'factory:feature'])
})
