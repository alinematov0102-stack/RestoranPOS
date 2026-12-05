// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import i18n from '@/i18n'
import { useUiStore } from '@/stores/ui'

function freshStore() {
  localStorage.clear()
  setActivePinia(createPinia())
  return useUiStore()
}

describe('ui store', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('starts in dark mode with Uzbek', () => {
    const ui = freshStore()
    expect(ui.theme).toBe('dark')
    expect(ui.lang).toBe('uz')
  })

  it('toggles between dark and light and persists the choice', () => {
    const ui = freshStore()

    ui.toggleTheme()
    expect(ui.theme).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('r3d.theme')).toBe('light')

    ui.toggleTheme()
    expect(ui.theme).toBe('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('r3d.theme')).toBe('dark')
  })

  it('switches the language and updates i18n', () => {
    const ui = freshStore()

    ui.setLang('ru')
    expect(ui.lang).toBe('ru')
    expect(i18n.global.locale.value).toBe('ru')
    expect(document.documentElement.lang).toBe('ru')
    expect(localStorage.getItem('r3d.lang')).toBe('ru')

    ui.setLang('en')
    expect(ui.lang).toBe('en')
    expect(i18n.global.locale.value).toBe('en')
  })

  it('ignores unsupported languages', () => {
    const ui = freshStore()
    ui.setLang('uz')
    ui.setLang('de')
    expect(ui.lang).toBe('uz')
  })
})
