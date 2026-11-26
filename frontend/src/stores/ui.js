import { defineStore } from 'pinia'
import i18n from '@/i18n'

const THEME_KEY = 'r3d.theme'
const LANG_KEY = 'r3d.lang'

function preferredTheme() {
  const saved = localStorage.getItem(THEME_KEY)
  if (saved === 'light' || saved === 'dark') return saved
  return 'dark'  // first visit: dark "restaurant at night" look; the toggle still works
}

export const useUiStore = defineStore('ui', {
  state: () => ({
    theme: preferredTheme(),
    lang: localStorage.getItem(LANG_KEY) || 'uz',
    sidebarOpen: false,
    toasts: [],
    online: navigator.onLine,
  }),
  actions: {
    init() {
      this.applyTheme()
      this.applyLang()
      window.addEventListener('online', () => {
        this.online = true
      })
      window.addEventListener('offline', () => {
        this.online = false
      })
    },
    applyTheme() {
      document.documentElement.dataset.theme = this.theme
      document.documentElement.style.colorScheme = this.theme
      localStorage.setItem(THEME_KEY, this.theme)
    },
    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark'
      this.applyTheme()
    },
    applyLang() {
      i18n.global.locale.value = this.lang
      document.documentElement.lang = this.lang
      localStorage.setItem(LANG_KEY, this.lang)
    },
    setLang(lang) {
      if (!['uz', 'ru', 'en'].includes(lang)) return
      this.lang = lang
      this.applyLang()
    },
    toast(message, kind = 'success', timeout = 3800) {
      const id = Date.now() + Math.random()
      this.toasts.push({ id, message, kind })
      setTimeout(() => this.dismiss(id), timeout)
    },
    dismiss(id) {
      this.toasts = this.toasts.filter((toast) => toast.id !== id)
    },
  },
})
