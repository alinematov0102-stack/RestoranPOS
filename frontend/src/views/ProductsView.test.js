// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

import i18n from '@/i18n'
import { menuApi, inventoryApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import ProductsView from '@/views/ProductsView.vue'

vi.mock('@/api', () => ({
  menuApi: {
    products: vi.fn(),
    categories: vi.fn(),
    toggleProduct: vi.fn(),
    createProduct: vi.fn(),
    updateProduct: vi.fn(),
    deleteProduct: vi.fn(),
    translateProduct: vi.fn(),
  },
  inventoryApi: { ingredients: vi.fn() },
}))
vi.mock('@/api/http', () => ({
  errorKey: (error) => error?.code || 'common.error',
  tokens: { access: null, refresh: null, set: () => {}, clear: () => {} },
}))

const PRODUCT = {
  id: 3,
  name: 'Lagmon',
  names: { uz: 'Lagmon', ru: 'Лагман', en: 'Lagman' },
  price: 38000,
  cost_price: 15000,
  category: 1,
  is_available: true,
  prep_minutes: 12,
}

function mountProducts() {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.user = { id: 1, username: 'admin', role: 'admin' }
  auth.modules = ['products']
  auth.settings = { currency: 'UZS' }
  return mount(ProductsView, {
    global: {
      plugins: [i18n],
      stubs: { PageHeader: true, ModalDialog: true, AppIcon: true },
    },
  })
}

describe('ProductsView', () => {
  beforeEach(() => {
    menuApi.products.mockReset()
    menuApi.products.mockResolvedValue({ data: { results: [PRODUCT], count: 1 } })
    menuApi.categories.mockReset()
    menuApi.categories.mockResolvedValue({ data: [{ id: 1, name: 'Taomlar' }] })
    menuApi.toggleProduct.mockReset()
    menuApi.toggleProduct.mockResolvedValue({ data: { ...PRODUCT, is_available: false } })
    inventoryApi.ingredients.mockResolvedValue({ data: [] })
  })

  it('loads products and categories', async () => {
    const wrapper = mountProducts()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    expect(menuApi.products).toHaveBeenCalled()
    expect(state.products).toHaveLength(1)
    expect(state.categories).toHaveLength(1)
    expect(wrapper.text()).toContain('Lagmon')
  })

  it('sends the search term to the API', async () => {
    const wrapper = mountProducts()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    state.search = 'lag'
    await state.load()

    expect(menuApi.products.mock.calls.at(-1)[0].q).toBe('lag')
  })

  it('toggles availability and reloads the list', async () => {
    const wrapper = mountProducts()
    await flushPromises()
    const state = wrapper.vm.$.setupState

    await state.toggle(state.products[0])

    expect(menuApi.toggleProduct).toHaveBeenCalledWith(3)
    // The row is updated in place from the server response, no full reload.
    expect(state.products[0].is_available).toBe(false)
    expect(menuApi.products).toHaveBeenCalledTimes(1)
  })
})
