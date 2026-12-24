import { expect, test } from 'claude-code/testing'

const BAND = {
  plugin: 'python-craft-panel',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 80,
    scroll: { offset: 0, bodyRows: 10 },
    view: {},
  },
} as const

const HOME = '/home/dev'
const ROOT = '/work/shop'

test('shows the mode and switches it with a button, on every surface', async ($, on) => {
  const files = new Map<string, string>([
    [`${HOME}/.claude/python-craft.json`, '{"mode": "lite"}'],
    [
      `${HOME}/.claude/python-craft/sessions/s1.json`,
      JSON.stringify({
        counts: { security_gate: 2, skill_gate: 1 },
        last: { hook: 'security_gate', kind: 'findings', summary: 'PCS101', at: 0 },
      }),
    ],
  ])
  on('env.get', (_, e) => ({ value: e.name === 'HOME' ? HOME : undefined }))
  on('session.root', () => ({ value: ROOT }))
  on('session.id', () => ({ value: 's1' }))
  on('clock.now', () => ({ value: 30_000 }))
  on('fs.read', (_, e) => {
    const text = files.get(e.path)
    if (text === undefined) throw new Error('ENOENT')
    return { value: text }
  })
  on('fs.write', (_, e) => {
    files.set(e.path, e.text)
    return { value: undefined }
  })
  on('ui.toast', () => ({ value: undefined }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('tool.call', () => ({ result: {} }))

  await $.session.start({ cwd: ROOT, surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /Lite · all projects/ }))?.text).toBeDefined()
    expect((await ui.find({ type: 'Text', text: /security_gate found issues/ }))?.text).toContain(
      '3 this session',
    )
    await ui.unmount()
  }

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  await ui.press({ key: 'mode-full' })
  expect(JSON.parse(files.get(`${ROOT}/.claude/python-craft.json`) ?? '{}')).toEqual({ mode: 'full' })
  expect(await ui.find({ type: 'Text', text: /Full · project/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /no skill yet/ })).toBeDefined()

  await $.tool.call({ tool: 'Skill', skill: 'python-craft:python-rest-api' })
  expect(await ui.find({ type: 'Text', text: /skill: python-rest-api/ })).toBeDefined()
  await ui.unmount()
})
