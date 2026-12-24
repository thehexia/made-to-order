import { expect, test } from 'claude-code/testing'

const FILES: Record<string, string> = {
  '.factory.json': '{}',
  '.specify/feature.json': '{"feature_directory":"specs/001-login"}',
  'specs/001-login/spec.md': '# Login\nEpic: NZRO-1\n',
  'specs/001-login/plan.md': 'plan',
  'specs/001-login/tasks.md': '## Phase 1: Setup\nJira: NZRO-2\n- [X] T001 a\n- [ ] T002 b\n',
}

test('the pane shows the feature, Epic and cards from the repo', async ($, on) => {
  on('command.register', () => ({ value: { command: 'factory-status' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('fs.read', (_, e) => {
    const hit = Object.keys(FILES).find(path => e.path === path || e.path.endsWith(`/${path}`))
    if (!hit) throw new Error('missing')

    return { value: FILES[hit]! }
  })
  on('process.run', () => ({
    value: {
      exitCode: 0,
      stdout: '[{"headRefName":"NZRO-2-setup","state":"OPEN"}]',
      stderr: '',
      isStdoutTruncated: false,
      isStderrTruncated: false,
    },
  }))

  on('fs.list', (_, e) => {
    if (!e.path?.endsWith('specs')) throw new Error('missing')

    return { value: [] }
  })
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

  await ui.press({ key: '001-login:factory:sync' })
  await ui.press({ key: 'feature' })
  expect(ran).toEqual(['factory:sync', 'factory:feature'])
})
