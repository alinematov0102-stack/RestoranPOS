import { defineStore } from 'pinia'
import { tokens } from '@/api/http'
import { authApi, systemApi } from '@/api'
import i18n from '@/i18n'

let socket = null
let reconnectTimer = null
let attempts = 0
let manualClose = false

// WebSocket host: explicit VITE_WS_URL, else derived from an absolute VITE_API_URL
// (frontend and backend on different domains, e.g. Vercel + Render), else same host (Nginx / dev proxy).
function wsBase() {
  const explicit = import.meta.env.VITE_WS_URL
  if (explicit) return explicit.replace(/\/+$/, '')
  const api = import.meta.env.VITE_API_URL
  if (api && /^https?:\/\//i.test(api)) {
    return new URL(api).origin.replace(/^http/i, 'ws')
  }
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${window.location.host}`
}

export const useRealtimeStore = defineStore('realtime', {
  state: () => ({
    status: 'closed',
    ordersRevision: 0,
    kitchenRevision: 0,
    notifications: [],
    unread: 0,
    lastEvent: null,
  }),
  actions: {
    async connect() {
      if (!tokens.access) return
      if (socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(socket.readyState)) return
      manualClose = false
      this.status = 'connecting'
      // A one-time ticket keeps the JWT out of the WebSocket URL (and its logs).
      let url
      try {
        const { data } = await authApi.wsTicket()
        url = `${wsBase()}/ws/orders/?ticket=${encodeURIComponent(data.ticket)}`
      } catch (error) {
        this.status = 'closed'
        return
      }
      if (manualClose || !tokens.access) return
      socket = new WebSocket(url)

      socket.onopen = () => {
        attempts = 0
        const wasClosed = this.status === 'closed'
        this.status = 'open'
        if (wasClosed) window.dispatchEvent(new CustomEvent('r3d:reconnected'))
      }
      socket.onmessage = (message) => {
        let data
        try {
          data = JSON.parse(message.data)
        } catch (error) {
          return
        }
        if (data.type === 'connected') {
          this.status = 'open'
          return
        }
        if (data.type === 'order') {
          this.lastEvent = data
          this.ordersRevision += 1
          if (['order.created', 'order.updated', 'order.paid'].includes(data.event)) {
            this.kitchenRevision += 1
          }
          if (data.event === 'order.created') {
            const label = data.payload?.table
              ? `${i18n.global.t('notifications.newOrder')} · ${i18n.global.t('common.table') || '#'}${data.payload.table}`
              : i18n.global.t('notifications.newOrder')
            this.pushLocal({ kind: 'order', title: label, body: data.payload?.number || '', at: Date.now() })
          }
          if (data.event === 'order.ready') {
            this.pushLocal({
              kind: 'ready',
              title: i18n.global.t('notifications.orderReady'),
              body: data.payload?.number || '',
              at: Date.now(),
            })
          }
          return
        }
        if (data.type === 'notification') {
          this.pushLocal(data.payload)
        }
      }
      socket.onclose = () => {
        socket = null
        this.status = 'closed'
        if (manualClose || !tokens.access) return
        attempts += 1
        const delay = Math.min(30000, 1000 * 2 ** Math.min(attempts, 5))
        clearTimeout(reconnectTimer)
        reconnectTimer = setTimeout(() => this.connect(), delay)
      }
      socket.onerror = () => {
        if (socket) socket.close()
      }
    },
    disconnect() {
      manualClose = true
      clearTimeout(reconnectTimer)
      attempts = 0
      if (socket) {
        socket.onclose = null
        socket.close()
        socket = null
      }
      this.status = 'closed'
    },
    pushLocal(notification) {
      this.notifications = [
        { id: `local-${Date.now()}-${Math.random()}`, is_read: false, ...notification },
        ...this.notifications,
      ].slice(0, 30)
      this.unread += 1
    },
    async loadNotifications() {
      try {
        const { data } = await systemApi.notifications()
        this.notifications = data.results || data
        this.unread = this.notifications.filter((item) => !item.is_read).length
      } catch (error) {
        /* notifications are non-critical */
      }
    },
    async markAllRead() {
      try {
        await systemApi.readAll()
      } catch (error) {
        /* ignore */
      }
      this.notifications = this.notifications.map((item) => ({ ...item, is_read: true }))
      this.unread = 0
    },
  },
})
