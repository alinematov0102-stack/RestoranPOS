import axios from 'axios'

const baseURL = import.meta.env.VITE_API_URL || '/api'
const ACCESS_KEY = 'r3d.access'
const REFRESH_KEY = 'r3d.refresh'

export const tokens = {
  get access() {
    return localStorage.getItem(ACCESS_KEY)
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY)
  },
  set(data) {
    if (!data) return
    if (data.access) localStorage.setItem(ACCESS_KEY, data.access)
    if (data.refresh) localStorage.setItem(REFRESH_KEY, data.refresh)
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

export const http = axios.create({ baseURL, timeout: 20000 })

http.interceptors.request.use((config) => {
  const token = tokens.access
  if (token) config.headers.Authorization = `Bearer ${token}`
  config.headers['Accept-Language'] = localStorage.getItem('r3d.lang') || 'uz'
  return config
})

let refreshing = null

async function refreshAccess() {
  const refresh = tokens.refresh
  if (!refresh) throw new Error('no refresh token')
  const { data } = await axios.post(`${baseURL}/auth/refresh/`, { refresh }, { timeout: 15000 })
  tokens.set({ access: data.access, refresh: data.refresh })
  return data.access
}

http.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    if (status === 401 && original && !original._retried && tokens.refresh) {
      original._retried = true
      try {
        refreshing = refreshing || refreshAccess()
        const access = await refreshing
        refreshing = null
        original.headers.Authorization = `Bearer ${access}`
        return http(original)
      } catch (refreshError) {
        refreshing = null
        tokens.clear()
        window.dispatchEvent(new CustomEvent('r3d:session-expired'))
      }
    }
    return Promise.reject(error)
  },
)

export function errorKey(error) {
  const status = error?.response?.status
  if (!error?.response) return 'errors.network'
  if (status === 401) return 'errors.unauthorized'
  if (status === 403) return 'errors.forbidden'
  if (status === 404) return 'errors.notFound'
  if (status === 429) return 'errors.tooMany'
  if (status >= 500) return 'errors.server'
  if (status === 400) return 'errors.validation'
  return 'errors.generic'
}

export async function downloadWithAuth(url, filename) {
  const response = await http.get(url, { responseType: 'blob' })
  const blobUrl = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(blobUrl), 4000)
}
