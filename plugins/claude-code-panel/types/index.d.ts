export type Mode = 'off' | 'lite' | 'full'
export type ModeSource = 'project' | 'all projects' | 'PYCRAFT_MODE' | 'default'
export type ModeInfo = { mode: Mode; source: ModeSource }
export type LastCheck = {
  hook: string
  kind: string
  summary: string
  at: number
  total: number
}

declare module 'claude-code' {
  interface PluginState {
    'python-craft-panel': {
      mode: ModeInfo
      skill: string | null
      lastCheck: LastCheck | null
    }
  }
}
