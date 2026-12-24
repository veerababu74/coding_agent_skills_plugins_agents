import { atom, read, update } from 'claude-code'
import type { CoreEngineInterface, Register } from 'claude-code'

import type { LastCheck, Mode, ModeInfo } from '../types'

const MODES: readonly Mode[] = ['off', 'lite', 'full']
const MODE_FILE = '.claude/python-craft.json'
const STATUS_DIR = '.claude/python-craft/sessions'
const CRAFT_SKILL = /^(?:python-craft:)?python-[a-z-]+$/
const LABEL: Record<Mode, string> = { off: 'Off', lite: 'Lite', full: 'Full' }
const KIND: Record<string, string> = {
  blocked: 'blocked',
  findings: 'found issues',
  'keep-working': 'sent back to fix',
}

const modeAtom = atom({ plugin: 'python-craft-panel', key: 'mode' } as const, {
  mode: 'full',
  source: 'default',
} as ModeInfo)
const skillAtom = atom({ plugin: 'python-craft-panel', key: 'skill' } as const, null as string | null)
const lastAtom = atom({ plugin: 'python-craft-panel', key: 'lastCheck' } as const, null as LastCheck | null)

const isMode = (value: unknown): value is Mode => MODES.includes(value as Mode)

type Engine = CoreEngineInterface

async function readJson($: Engine, path: string): Promise<Record<string, unknown> | null> {
  try {
    const parsed: unknown = JSON.parse(await $.fs.read(path))
    return parsed !== null && typeof parsed === 'object' && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : null
  } catch {
    return null
  }
}

function ago(at: number, now: number): string {
  const seconds = Math.max(0, Math.round(now / 1000 - at))
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`
  return `${Math.round(seconds / 3600)}h ago`
}

// The same order the python-craft hooks use: env var, project file, user file.
async function loadMode($: Engine) {
  const env = (await $.env.get('PYCRAFT_MODE'))?.trim().toLowerCase()
  const home = await $.env.get('HOME')
  const root = await $.session.root()
  let info: ModeInfo = { mode: 'full', source: 'default' }
  const user = home ? (await readJson($, `${home}/${MODE_FILE}`))?.mode : undefined
  const project = (await readJson($, `${root}/${MODE_FILE}`))?.mode
  if (isMode(user)) info = { mode: user, source: 'all projects' }
  if (isMode(project)) info = { mode: project, source: 'project' }
  if (isMode(env)) info = { mode: env, source: 'PYCRAFT_MODE' }
  await update($, modeAtom, () => info)
}

async function loadLastCheck($: Engine) {
  const home = await $.env.get('HOME')
  if (!home) return
  const status = await readJson($, `${home}/${STATUS_DIR}/${await $.session.id()}.json`)
  const last = status?.last as Partial<LastCheck> | undefined
  if (!last || typeof last.hook !== 'string') return
  const counts = (status?.counts ?? {}) as Record<string, number>
  const total = Object.values(counts).reduce((sum, n) => sum + (Number(n) || 0), 0)
  const check: LastCheck = {
    hook: last.hook,
    kind: String(last.kind ?? ''),
    summary: String(last.summary ?? ''),
    at: Number(last.at ?? 0),
    total,
  }
  await update($, lastAtom, () => check)
}

async function setMode($: Engine, mode: Mode) {
  const path = `${await $.session.root()}/${MODE_FILE}`
  const current = (await readJson($, path)) ?? {}
  await $.fs.write(path, `${JSON.stringify({ ...current, mode }, null, 2)}\n`)
  await loadMode($)
  const { source } = await read($, modeAtom)
  $.ui.toast(
    source === 'PYCRAFT_MODE'
      ? `Saved ${mode}, but PYCRAFT_MODE overrides it in this session`
      : `python-craft: ${LABEL[mode]} for this project`,
  )
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await loadMode($)
    await loadLastCheck($)
    return next(e)
  })

  on('tool.call', { tool: 'Skill' }, async ($, e, next) => {
    const result = await next(e)
    if (result.deny === undefined && CRAFT_SKILL.test(e.skill)) {
      const name = e.skill.replace(/^python-craft:/, '')
      await update($, skillAtom, () => name)
    }
    return result
  })

  // Hook answers land in the status file; re-read it after edits and turns.
  on('tool.call', async ($, e, next) => {
    const result = await next(e)
    await loadLastCheck($)
    return result
  })

  on('turn.complete', async ($, e, next) => {
    await loadMode($)
    await loadLastCheck($)
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)

    const { Box, Button, Text } = $.ui.resolve(e)
    const { mode, source } = await read($, modeAtom)
    const skill = await read($, skillAtom)
    const last = await read($, lastAtom)
    const now = await $.clock.now()

    const skillText =
      mode !== 'full'
        ? null
        : skill
          ? `skill: ${skill}`
          : 'no skill yet (first .py edit will ask for one)'
    const lastText = last
      ? `last: ${last.hook} ${KIND[last.kind] ?? last.kind} ${ago(last.at, now)} · ${last.total} this session`
      : mode === 'off'
        ? 'checks off; safety guards still on'
        : 'no findings yet'

    return (
      <Box gap="sm" alignItems="center">
        <Box flexDirection="column" flexGrow={1}>
          <Text>
            <Text bold>python-craft</Text>
            <Text dimColor>
              {' '}
              {LABEL[mode]} · {source}
            </Text>
          </Text>
          <Text dimColor>{[skillText, lastText].filter(Boolean).join(' · ')}</Text>
        </Box>
        {MODES.map(option => (
          <Button
            key={`mode-${option}`}
            label={LABEL[option]}
            variant={option === mode ? 'primary' : 'secondary'}
            onPress={() => (option === mode ? undefined : setMode($, option))}
          />
        ))}
      </Box>
    )
  })
}
