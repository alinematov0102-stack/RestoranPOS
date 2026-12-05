// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

import i18n from '@/i18n'
import { authApi } from '@/api'
import { useUiStore } from '@/stores/ui'
import LoginView from '@/views/LoginView.vue'

const { replaceMock } = vi.hoisted(() => ({ replaceMock: vi.fn() }))

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: replaceMock }),
}))

vi.mock('@/api', () => ({
  authApi: {
    login: vi.fn(),
    me: vi.fn(),
    logout: vi.fn(),
  },
  publicApi: { menu: vi.fn() },
}))

function mountLogin() {
  setActivePinia(createPinia())
  return mount(LoginView, {
    global: { plugins: [i18n], stubs: { AppIcon: true } },
  })
}

const LOGIN_OK = {
  data: {
    tokens: { access: 'access-token', refresh: 'refresh-token' },
    user: { id: 1, username: 'admin', role: 'admin', modules: ['pos'] },
    home: 'pos',
  },
}
const ME_OK = {
  data: {
    user: { id: 1, username: 'admin', role: 'admin', modules: ['pos'] },
    modules: ['pos'],
    settings: {},
    home: 'pos',
  },
}

describe('LoginView', () => {
  beforeEach(() => {
    replaceMock.mockReset()
    localStorage.clear()
    authApi.login.mockReset()
    authApi.me.mockReset()
  })

  it('renders the credentials form', async () => {
    const { publicApi } = await import('@/api')
    publicApi.menu.mockResolvedValue({ data: {} })
    const wrapper = mountLogin()
    await flushPromises()

    expect(wrapper.find('#login-username').exists()).toBe(true)
    expect(wrapper.find('#login-password').exists()).toBe(true)
    expect(wrapper.find('button[type="submit"]').exists()).toBe(true)
  })

  it('logs in and redirects to the module home', async () => {
    const { publicApi } = await import('@/api')
    publicApi.menu.mockResolvedValue({ data: {} })
    authApi.login.mockResolvedValue(LOGIN_OK)
    authApi.me.mockResolvedValue(ME_OK)

    const wrapper = mountLogin()
    await flushPromises()
    await wrapper.find('#login-username').setValue('admin')
    await wrapper.find('#login-password').setValue('Admin12345!')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(authApi.login).toHaveBeenCalledWith({ username: 'admin', password: 'Admin12345!' })
    expect(replaceMock).toHaveBeenCalledWith({ name: 'pos' })
  })

  it('shows an error and clears the password on 401', async () => {
    const { publicApi } = await import('@/api')
    publicApi.menu.mockResolvedValue({ data: {} })
    authApi.login.mockRejectedValue({ response: { status: 401 } })

    const wrapper = mountLogin()
    await flushPromises()
    await wrapper.find('#login-username').setValue('admin')
    await wrapper.find('#login-password').setValue('wrong')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(replaceMock).not.toHaveBeenCalled()
    const alert = wrapper.find('[role="alert"]')
    expect(alert.exists()).toBe(true)
    expect(alert.text()).toBe(i18n.global.t('login.error'))
    expect(wrapper.find('#login-password').element.value).toBe('')
  })

  it('switches the interface language from the login screen', async () => {
    const { publicApi } = await import('@/api')
    publicApi.menu.mockResolvedValue({ data: {} })
    const wrapper = mountLogin()
    await flushPromises()
    const ui = useUiStore()

    const ru = wrapper.findAll('button').find((button) => button.text() === 'RU')
    await ru.trigger('click')

    expect(ui.lang).toBe('ru')
    expect(i18n.global.locale.value).toBe('ru')
  })
})
