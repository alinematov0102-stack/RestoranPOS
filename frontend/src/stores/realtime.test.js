import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { authApi } from '@/api'
import { useRealtimeStore } from '@/stores/realtime'

vi.mock('@/api', () => ({
  authApi: { wsTicket: vi.fn() },
  systemApi: { notifications: vi.fn(), readAll: vi.fn() },
}))
vi.mock('@/api/http', () => ({ tokens: { access: 'jwt-access' } }))
vi.mock('@/i18n', () => ({ default: { global: { t: (key) => key } } }))

class FakeSocket {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 3
  static instances = []

  constructor(url) {
    this.url = url
    this.readyState = FakeSocket.CONNECTING
    FakeSocket.instances.push(this)
  }

  open() {
    this.readyState = FakeSocket.OPEN
    this.onopen?.()
  }

  receive(payload) {
    this.onmessage?.({ data: JSON.stringify(payload) })
  }

  serverClose() {
    this.readyState = FakeSocket.CLOSED
    this.onclose?.()
  }

  close() {
    this.readyState = FakeSocket.CLOSED
    this.onclose?.()
  }
}

globalThis.WebSocket = FakeSocket
globalThis.CustomEvent = class CustomEvent {
  constructor(type, options = {}) {
    this.type = type
    this.detail = options.detail
  }
}
globalThis.window = {
  location: { protocol: 'http:', host: 'localhost' },
  dispatchEvent: vi.fn(),
}

function store() {
  setActivePinia(createPinia())
  return useRealtimeStore()
}

describe('realtime store', () => {
  beforeEach(() => {
    FakeSocket.instances = []
    authApi.wsTicket.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('exchanges the JWT for a ticket and keeps it out of the URL', async () => {
    authApi.wsTicket.mockResolvedValue({ data: { ticket: 'a b/c' } })
    const realtime = store()

    await realtime.connect()

    expect(authApi.wsTicket).toHaveBeenCalledTimes(1)
    expect(FakeSocket.instances).toHaveLength(1)
    expect(FakeSocket.instances[0].url).toBe('ws://localhost/ws/orders/?ticket=a%20b%2Fc')
    // The access token itself must never appear in the WebSocket URL.
    expect(FakeSocket.instances[0].url).not.toContain('jwt-access')

    realtime.disconnect()
  })

  it('requests a fresh ticket on every reconnect', async () => {
    vi.useFakeTimers()
    authApi.wsTicket
      .mockResolvedValueOnce({ data: { ticket: 'first-ticket' } })
      .mockResolvedValueOnce({ data: { ticket: 'second-ticket' } })
    const realtime = store()

    await realtime.connect()
    FakeSocket.instances[0].open()
    expect(realtime.status).toBe('open')

    // The server drops the connection: the store must reconnect with a new ticket.
    FakeSocket.instances[0].serverClose()
    await vi.advanceTimersByTimeAsync(2000)

    expect(authApi.wsTicket).toHaveBeenCalledTimes(2)
    expect(FakeSocket.instances).toHaveLength(2)
    expect(FakeSocket.instances[1].url).toContain('ticket=second-ticket')

    realtime.disconnect()
  })

  it('stays closed when no ticket can be issued', async () => {
    authApi.wsTicket.mockRejectedValue(new Error('401'))
    const realtime = store()

    await realtime.connect()

    expect(FakeSocket.instances).toHaveLength(0)
    expect(realtime.status).toBe('closed')
  })

  it('applies order events to the revision counters', async () => {
    authApi.wsTicket.mockResolvedValue({ data: { ticket: 'ticket' } })
    const realtime = store()

    await realtime.connect()
    FakeSocket.instances[0].open()
    FakeSocket.instances[0].receive({
      type: 'order',
      event: 'order.created',
      payload: { number: '0001', table: 5 },
    })

    expect(realtime.ordersRevision).toBe(1)
    expect(realtime.kitchenRevision).toBe(1)
    expect(realtime.notifications).toHaveLength(1)

    realtime.disconnect()
  })
})
