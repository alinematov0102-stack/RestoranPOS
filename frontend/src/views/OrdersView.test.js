// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

import i18n from '@/i18n'
import { orderApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import OrdersView from '@/views/OrdersView.vue'

vi.mock('@/api', () => ({
  orderApi: {
    list: vi.fn(),
    get: vi.fn(),
    setStatus: vi.fn(),
    pay: vi.fn(),
    cancel: vi.fn(),
    refund: vi.fn(),
    receiptBlob: vi.fn(),
    ticketBlob: vi.fn(),
  },
}))
vi.mock('@/utils/print', () => ({ autoPrint: vi.fn(), markPrinted: vi.fn() }))
vi.mock('@/api/http', () => ({
  errorKey: (error) => error?.code || 'common.error',
  tokens: { access: null, refresh: null, set: () => {}, clear: () => {} },
}))

const ORDER = {
  id: 5,
  number: '261205-0005',
  status: 'new',
  type: 'dine_in',
  source: 'pos',
  total: 95000,
  payment_status: 'unpaid',
  created_at: '2026-12-05T12:00:00Z',
  table_number: '7',
  items: [],
}

function mountOrders() {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.user = { id: 1, username: 'admin', role: 'admin' }
  auth.modules = ['orders', 'finance']
  auth.settings = { currency: 'UZS' }
  return mount(OrdersView, {
    global: {
      plugins: [i18n],
      stubs: { PageHeader: true, ModalDialog: true, AppIcon: true, StatusBadge: true },
    },
  })
}

describe('OrdersView', () => {
  beforeEach(() => {
    orderApi.list.mockReset()
    orderApi.list.mockResolvedValue({ data: { results: [ORDER], count: 1 } })
    orderApi.setStatus.mockReset()
    orderApi.setStatus.mockResolvedValue({ data: { ...ORDER, status: 'accepted' } })
    orderApi.get.mockReset()
    orderApi.get.mockResolvedValue({ data: { ...ORDER, status: 'accepted' } })
  })

  it('loads the order list with its pagination count', async () => {
    const wrapper = mountOrders()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    expect(orderApi.list).toHaveBeenCalled()
    expect(state.orders).toHaveLength(1)
    expect(state.count).toBe(1)
    expect(wrapper.text()).toContain('261205-0005')
  })

  it('moves an order to the next status', async () => {
    const wrapper = mountOrders()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.selected = state.orders[0]
    await state.changeStatus('accepted')

    expect(orderApi.setStatus).toHaveBeenCalledWith(5, 'accepted')
    // The open order is re-fetched so the dialog cannot drift from the server.
    expect(orderApi.get).toHaveBeenCalledWith(5)
    expect(state.selected.status).toBe('accepted')
  })

  it('filters by status through the API', async () => {
    const wrapper = mountOrders()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.status = 'new'
    await state.load()

    const params = orderApi.list.mock.calls.at(-1)[0]
    expect(params.status).toBe('new')
  })
})
