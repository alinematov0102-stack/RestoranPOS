import { http } from './http'

export const authApi = {
  login: (payload) => http.post('/auth/login/', payload),
  me: () => http.get('/auth/me/'),
  updateProfile: (payload) => http.patch('/auth/me/', payload),
  changePassword: (payload) => http.post('/auth/password/', payload),
  logout: (refresh) => http.post('/auth/logout/', { refresh }),
  wsTicket: () => http.post('/auth/ws-ticket/'),
}

export const menuApi = {
  categories: (params) => http.get('/categories/', { params }),
  createCategory: (payload) => http.post('/categories/', payload),
  updateCategory: (id, payload) => http.patch(`/categories/${id}/`, payload),
  deleteCategory: (id) => http.delete(`/categories/${id}/`),
  translateCategory: (id) => http.post(`/categories/${id}/translate/`),
  products: (params) => http.get('/products/', { params }),
  compactProducts: () => http.get('/products/', { params: { compact: 1, available: 1 } }),
  product: (id) => http.get(`/products/${id}/`),
  createProduct: (payload) => http.post('/products/', payload),
  updateProduct: (id, payload) => http.patch(`/products/${id}/`, payload),
  deleteProduct: (id) => http.delete(`/products/${id}/`),
  toggleProduct: (id) => http.post(`/products/${id}/toggle-availability/`),
  translateProduct: (id) => http.post(`/products/${id}/translate/`),
}

export const tableApi = {
  list: () => http.get('/tables/'),
  create: (payload) => http.post('/tables/', payload),
  update: (id, payload) => http.patch(`/tables/${id}/`, payload),
  remove: (id) => http.delete(`/tables/${id}/`),
  setStatus: (id, status) => http.post(`/tables/${id}/status/`, { status }),
}

export const orderApi = {
  list: (params) => http.get('/orders/', { params }),
  get: (id) => http.get(`/orders/${id}/`),
  create: (payload) => http.post('/orders/', payload),
  setStatus: (id, status, reason = '') => http.post(`/orders/${id}/status/`, { status, reason }),
  cancel: (id, reason) => http.post(`/orders/${id}/cancel/`, { reason }),
  pay: (id, payload) => http.post(`/orders/${id}/pay/`, payload),
  refund: (id, reason) => http.post(`/orders/${id}/refund/`, { reason }),
  receiptBlob: (id, lang) => http.get(`/orders/${id}/receipt/`, { params: { lang }, responseType: 'blob' }),
  ticketBlob: (id, lang) => http.get(`/orders/${id}/ticket/`, { params: { lang }, responseType: 'blob' }),
}

export const kitchenApi = {
  queue: () => http.get('/kitchen/queue/'),
}

export const staffApi = {
  list: (params) => http.get('/staff/', { params }),
  create: (payload) => http.post('/staff/', payload),
  update: (id, payload) => http.patch(`/staff/${id}/`, payload),
  remove: (id) => http.delete(`/staff/${id}/`),
  toggle: (id) => http.post(`/staff/${id}/toggle-active/`),
  resetPassword: (id, password) => http.post(`/staff/${id}/reset-password/`, { password }),
}

export const customerApi = {
  list: (params) => http.get('/customers/', { params }),
  create: (payload) => http.post('/customers/', payload),
  update: (id, payload) => http.patch(`/customers/${id}/`, payload),
  remove: (id) => http.delete(`/customers/${id}/`),
}

export const reservationApi = {
  list: (params) => http.get('/reservations/', { params }),
  create: (payload) => http.post('/reservations/', payload),
  update: (id, payload) => http.patch(`/reservations/${id}/`, payload),
  remove: (id) => http.delete(`/reservations/${id}/`),
}

export const inventoryApi = {
  ingredients: (params) => http.get('/ingredients/', { params }),
  createIngredient: (payload) => http.post('/ingredients/', payload),
  updateIngredient: (id, payload) => http.patch(`/ingredients/${id}/`, payload),
  lowStock: () => http.get('/ingredients/low-stock/'),
  movements: (params) => http.get('/stock-movements/', { params }),
  movement: (payload) => http.post('/stock-movements/', payload),
}

export const financeApi = {
  transactions: (params) => http.get('/transactions/', { params }),
  createTransaction: (payload) => http.post('/transactions/', payload),
  removeTransaction: (id) => http.delete(`/transactions/${id}/`),
  summary: (params) => http.get('/finance/summary/', { params }),
  dailyClose: (payload = {}) => http.post('/finance/daily-close/', payload),
}

export const reportApi = {
  dashboard: () => http.get('/reports/dashboard/'),
  summary: (params) => http.get('/reports/summary/', { params }),
  exportUrl: (params) => http.get('/reports/export/', { params, responseType: 'blob' }),
  exportPdf: (params) =>
    http.get('/reports/export/', { params: { ...params, filetype: 'pdf' }, responseType: 'blob' }),
  salaries: (params) => http.get('/reports/salaries/', { params }),
  paySalary: (payload) => http.post('/reports/salaries/', payload),
  removeSalary: (id) => http.delete(`/reports/salaries/${id}/`),
}

export const systemApi = {
  settings: () => http.get('/system/settings/'),
  updateSettings: (payload) => http.patch('/system/settings/', payload),
  theme: () => http.get('/system/theme/'),
  updateTheme: (payload) => http.patch('/system/theme/', payload),
  uploadLogo: (file) => { const data = new FormData(); data.append('logo', file); return http.post('/system/settings/logo/', data) },
  notifications: (params) => http.get('/notifications/', { params }),
  readAll: () => http.post('/notifications/read-all/'),
  backups: () => http.get('/system/backups/'),
  createBackup: () => http.post('/system/backups/'),
  backupUrl: (name) => `/system/backups/${name}/`,
  audit: (params) => http.get('/audit-logs/', { params }),
}

export const hrApi = {
  attendance: (params) => http.get('/attendance/', { params }),
  saveAttendance: (payload) => http.post('/attendance/bulk/', payload),
  shifts: (params) => http.get('/shifts/', { params }),
  createShift: (payload) => http.post('/shifts/', payload),
  removeShift: (id) => http.delete(`/shifts/${id}/`),
  payroll: (params) => http.get('/hr/payroll/', { params }),
}

export const tenantApi = {
  list: () => http.get('/tenants/'),
  create: (payload) => http.post('/tenants/', payload),
  update: (id, payload) => http.patch(`/tenants/${id}/`, payload),
  toggle: (id) => http.post(`/tenants/${id}/toggle-active/`),
  renew: (id, payload) => http.post(`/tenants/${id}/renew/`, payload),
  deleteSubscription: (id) => http.delete(`/tenants/${id}/subscription/`),
  rotateLicense: (id) => http.post(`/tenants/${id}/license/`),
  plans: () => http.get('/plans/'),
  updatePlan: (id, payload) => http.patch(`/plans/${id}/`, payload),
}

export const subscriptionApi = {
  get: () => http.get('/subscription/'),
  renew: (payload) => http.post('/subscription/', payload),
  activateLicense: (licenseKey) => http.post('/subscription/license/', { license_key: licenseKey }),
  help: () => http.get('/help/'),
}

export const publicApi = {
  menu: (params) => http.get('/public/menu/', { params }),
  tables: (params) => http.get('/public/tables/', { params }),
  table: (token) => http.get(`/public/tables/${token}/`),
  order: (payload) => http.post('/public/orders/', payload),
  status: (uuid) => http.get(`/public/orders/${uuid}/`),
  cancel: (uuid, reason) => http.post(`/public/orders/${uuid}/cancel/`, { reason }),
  orders: (uuids) => http.get('/public/orders/', { params: { uuids } }),
  reserve: (payload) => http.post('/public/reservations/', payload),
}
