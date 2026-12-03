import { defineStore } from 'pinia'
import { systemApi } from '@/api'
import { useUiStore } from '@/stores/ui'

export const COLOR_KEYS = [
  'primary',
  'secondary',
  'accent',
  'sidebar_bg',
  'header_bg',
  'main_bg',
  'card_bg',
  'button_bg',
  'button_text',
  'text',
  'muted_text',
  'border',
  'success',
  'warning',
  'danger',
]

// Which existing stylesheet variable each brand colour drives.
const CSS_MAP = {
  primary: ['--primary'],
  secondary: ['--accent'],
  accent: ['--accent-bright'],
  sidebar_bg: ['--sidebar-bg'],
  header_bg: ['--surface-2'],
  main_bg: ['--bg'],
  card_bg: ['--surface'],
  button_bg: ['--primary'],
  button_text: ['--on-primary'],
  text: ['--text'],
  muted_text: ['--muted'],
  border: ['--border'],
  success: ['--success'],
  warning: ['--warning'],
  danger: ['--danger'],
}

const HEX_RE = /^#[0-9a-fA-F]{6}$/

function hexToRgb(hex) {
  if (!HEX_RE.test(hex || '')) return null
  const int = parseInt(hex.slice(1), 16)
  return `${(int >> 16) & 255}, ${(int >> 8) & 255}, ${int & 255}`
}

function applyPalette(palette) {
  if (!palette) return
  const root = document.documentElement
  for (const key of COLOR_KEYS) {
    const value = palette[key]
    if (!HEX_RE.test(value || '')) continue
    for (const cssVar of CSS_MAP[key] || []) root.style.setProperty(cssVar, value)
    const rgb = hexToRgb(value)
    if (key === 'primary') root.style.setProperty('--primary-rgb', rgb)
    if (key === 'secondary') root.style.setProperty('--accent-rgb', rgb)
  }
}

export const useThemeStore = defineStore('theme', {
  state: () => ({
    mode: 'system',
    template: 'classic-green',
    light: {},
    dark: {},
    templates: [],
    loaded: false,
    saving: false,
  }),
  getters: {
    activeMode() {
      return useUiStore().theme === 'dark' ? 'dark' : 'light'
    },
  },
  actions: {
    async load(force = false) {
      if (this.loaded && !force) {
        this.applyActive()
        return
      }
      try {
        const { data } = await systemApi.theme()
        this.$patch({
          mode: data.mode || 'system',
          template: data.template || 'classic-green',
          light: data.light || {},
          dark: data.dark || {},
          templates: data.templates || [],
          loaded: true,
        })
        this.applyActive()
        // "system" keeps the reader's own light/dark preference.
        if (data.mode === 'light' || data.mode === 'dark') {
          const ui = useUiStore()
          ui.theme = data.mode
          ui.applyTheme()
        }
      } catch (error) {
        /* A theme failure must never break the app; the default CSS stays. */
      }
    },
    applyActive() {
      applyPalette(this.activeMode === 'dark' ? this.dark : this.light)
    },
    preview(mode, key, value) {
      this[mode] = { ...(this[mode] || {}), [key]: value }
      this.template = 'custom'
      this.applyActive()
    },
    chooseTemplate(code) {
      this.template = code
      const template = this.templates.find((item) => item.code === code)
      if (template && code !== 'custom') {
        this.light = { ...template.light }
        this.dark = { ...template.dark }
      }
      this.applyActive()
    },
    async save() {
      this.saving = true
      try {
        const { data } = await systemApi.updateTheme({
          mode: this.mode,
          template: this.template,
          light: this.light,
          dark: this.dark,
        })
        this.$patch({
          mode: data.mode,
          template: data.template,
          light: data.light,
          dark: data.dark,
        })
        this.applyActive()
        return data
      } finally {
        this.saving = false
      }
    },
  },
})
