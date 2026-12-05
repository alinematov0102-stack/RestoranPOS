// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

import i18n from '@/i18n'
import { kitchenApi, orderApi } from '@/api'
import KitchenView from '@/views/KitchenView.vue'

vi.mock('@/api', () => ({
  kitchenApi: { queue: vi.fn() },
  orderApi: { setStatus: vi.fn(), ticketBlob: vi.fn() },
}))
vi.mock('@/utils/print', () => ({ autoPrint: vi.fn(), markPrinted: vi.fn() }))
vi.mock('@/api/http', () => ({
  errorKey: (error) => error?.code || 'common.error',
  tokens: { access: null, refresh: null, set: () => {}, clear: () => {} },
}))

const QUEUE = [
  { id: 11, number: '261205-0011', status: 'new', waiting_minutes: 3, items: [], table_number: '2' },
  { id: 12, number: '261205-0012', status: 'preparing', waiting_minutes: 12, items: [], table_number: '4' },
]

function mountKitchen() {
  setActivePinia(createPinia())
  return mount(KitchenView, {
    global: {
      plugins: [i18n],
      stubs: { PageHeader: true, AppIcon: true, StatusBadge: true },
    },
  })
}

describe('KitchenView', () => {
  beforeEach(() => {
    kitchenApi.queue.mockReset()
    kitchenApi.queue.mockResolvedValue({ data: { results: QUEUE } })
    orderApi.setStatus.mockReset()
    orderApi.setStatus.mockResolvedValue({ data: {} })
  })

  it('shows the kitchen queue and counts new orders', async () => {
    const wrapper = mountKitchen()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    expect(state.orders).toHaveLength(2)
    expect(state.newCount).toBe(1)
    expect(wrapper.text()).toContain('261205-0011')
    expect(wrapper.text()).toContain('261205-0012')
  })

  it('accepts a new order and refreshes the queue', async () => {
    const wrapper = mountKitchen()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    await state.setStatus(state.orders[0], 'accepted')
    await flushPromises()

    expect(orderApi.setStatus).toHaveBeenCalledWith(11, 'accepted')
    expect(kitchenApi.queue).toHaveBeenCalledTimes(2)
  })

  it('marks late orders so the kitchen sees them first', async () => {
    const wrapper = mountKitchen()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    expect(state.waitingClass({ status: 'preparing', waiting_minutes: 30 })).toBe('is-late')
    expect(state.waitingClass({ status: 'ready', waiting_minutes: 30 })).toBe('is-ready')
  })
})
