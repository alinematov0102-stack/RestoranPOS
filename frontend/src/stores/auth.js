import { defineStore } from 'pinia'
import { authApi } from '@/api'
import { tokens } from '@/api/http'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    modules: [],
    settings: {},
    home: 'pos',
    loading: false,
    ready: false,
  }),
  getters: {
    isAuthenticated: () => Boolean(tokens.access),
    isAdmin: (state) => state.user?.role === 'admin',
    role: (state) => state.user?.role || '',
    displayName: (state) => state.user?.display_name || state.user?.username || '',
  },
  actions: {
    hasModule(module) {
      return this.modules.includes(module)
    },
    async login(username, password) {
      this.loading = true
      try {
        const { data } = await authApi.login({ username, password })
        tokens.set(data.tokens)
        this.user = data.user
        this.modules = data.user.modules || []
        this.home = data.home || 'pos'
        await this.loadMe()
        return data
      } finally {
        this.loading = false
      }
    },
    async loadMe() {
      const { data } = await authApi.me()
      this.user = data.user
      this.modules = data.modules || []
      this.settings = data.settings || {}
      this.home = data.home || this.home
      this.ready = true
      return data
    },
    async ensureLoaded() {
      if (this.ready) return true
      if (!tokens.access) return false
      try {
        await this.loadMe()
        return true
      } catch (error) {
        this.reset()
        return false
      }
    },
    async logout() {
      try {
        if (tokens.access) await authApi.logout(tokens.refresh)
      } catch (error) {
        /* offline logout still clears local state */
      }
      this.reset()
    },
    reset() {
      tokens.clear()
      this.user = null
      this.modules = []
      this.settings = {}
      this.ready = false
      this.home = 'pos'
    },
  },
})
