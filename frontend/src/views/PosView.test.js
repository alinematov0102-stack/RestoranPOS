// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

import i18n from '@/i18n'
import { menuApi, orderApi, tableApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import PosView from '@/views/PosView.vue'

vi.mock('@/api', () => ({
  menuApi: { compactProducts: vi.fn(), categories: vi.fn() },
  orderApi: { create: vi.fn(), pay: vi.fn(), receiptBlob: vi.fn() },
  tableApi: { list: vi.fn() },
}))
vi.mock('@/utils/print', () => ({ printBlob: vi.fn() }))
vi.mock('@/api/http', () => ({
  errorKey: (error) => error?.code || 'common.error',
  tokens: { access: null, refresh: null, set: () => {}, clear: () => {} },
}))

const PRODUCTS = [
  { id: 1, name: 'Osh', names: { uz: 'Osh', ru: 'Плов' }, price: 45000, category: 1, is_available: true },
  { id: 2, name: 'Choy', names: { uz: 'Choy', ru: 'Чай' }, price: 5000, category: 2, is_available: true },
]
const TABLES = [{ id: 7, number: '7', status: 'free' }]

function mountPos() {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.user = { id: 1, username: 'admin', role: 'admin' }
  auth.modules = ['pos']
  auth.settings = { currency: 'UZS', service_fee_percent: 0 }
  return mount(PosView, {
    global: {
      plugins: [i18n],
      stubs: { PageHeader: true, ModalDialog: true, AppIcon: true, StatusBadge: true },
    },
  })
}

describe('PosView', () => {
  beforeEach(() => {
    localStorage.clear()
    menuApi.compactProducts.mockResolvedValue({ data: PRODUCTS })
    menuApi.categories.mockResolvedValue({ data: [{ id: 1, name: 'Taomlar' }] })
    tableApi.list.mockResolvedValue({ data: TABLES })
    orderApi.create.mockReset()
    orderApi.create.mockResolvedValue({ data: { id: 9, number: '0009', total: 45000, payment_status: 'unpaid' } })
  })

  it('loads the menu and tables', async () => {
    const wrapper = mountPos()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    expect(state.products).toHaveLength(2)
    expect(state.tables).toHaveLength(1)
    expect(wrapper.text()).toContain('Osh')
    expect(wrapper.text()).toContain('Choy')
  })

  it('filters products by the search box', async () => {
    const wrapper = mountPos()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.search = 'osh'
    expect(state.filteredProducts).toHaveLength(1)
    expect(state.filteredProducts[0].id).toBe(1)
  })

  it('adds products to the cart and submits an order to the kitchen', async () => {
    const wrapper = mountPos()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.addToCart(state.products[0])
    state.addToCart(state.products[0])
    state.addToCart(state.products[1])
    expect(state.cartCount).toBe(3)
    expect(state.total).toBe(95000)

    state.tableId = 7
    await state.submitOrder()
    await flushPromises()

    expect(orderApi.create).toHaveBeenCalledTimes(1)
    const payload = orderApi.create.mock.calls[0][0]
    expect(payload.table).toBe(7)
    expect(payload.type).toBe('dine_in')
    expect(payload.items).toEqual([
      { product: 1, quantity: 2, note: '' },
      { product: 2, quantity: 1, note: '' },
    ])
    // A submitted cart must be empty so the next order starts clean.
    expect(state.cart).toHaveLength(0)
  })

  it('refuses to submit without a table for a dine-in order', async () => {
    const wrapper = mountPos()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.addToCart(state.products[0])
    await state.submitOrder()

    expect(orderApi.create).not.toHaveBeenCalled()
  })
})
