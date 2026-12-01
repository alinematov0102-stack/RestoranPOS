import { createRouter, createWebHistory } from 'vue-router'
import { tokens } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import i18n from '@/i18n'

const AdminLayout = () => import('@/layouts/AdminLayout.vue')

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  {
    path: '/menu/:token?',
    name: 'public-menu',
    component: () => import('@/views/PublicMenuView.vue'),
    meta: { public: true },
  },
  {
    path: '/my-orders',
    name: 'public-orders',
    component: () => import('@/views/PublicOrdersView.vue'),
    meta: { public: true },
  },
  {
    path: '/reserve',
    name: 'public-reserve',
    component: () => import('@/views/ReserveView.vue'),
    meta: { public: true },
  },
  {
    path: '/',
    component: AdminLayout,
    children: [
      { path: '', name: 'home', component: { render: () => null } },
      { path: 'dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { module: 'dashboard', nav: 'dashboard' } },
      { path: 'pos', name: 'pos', component: () => import('@/views/PosView.vue'), meta: { module: 'pos', nav: 'pos' } },
      { path: 'orders', name: 'orders', component: () => import('@/views/OrdersView.vue'), meta: { module: 'orders', nav: 'orders' } },
      { path: 'kitchen', name: 'kitchen', component: () => import('@/views/KitchenView.vue'), meta: { module: 'kitchen', nav: 'kitchen' } },
      { path: 'products', name: 'products', component: () => import('@/views/ProductsView.vue'), meta: { module: 'products', nav: 'products' } },
      { path: 'categories', name: 'categories', component: () => import('@/views/CategoriesView.vue'), meta: { module: 'categories', nav: 'categories' } },
      { path: 'tables', name: 'tables', component: () => import('@/views/TablesView.vue'), meta: { module: 'tables', nav: 'tables' } },
      { path: 'customers', name: 'customers', component: () => import('@/views/CustomersView.vue'), meta: { module: 'customers', nav: 'customers' } },
      { path: 'reservations', name: 'reservations', component: () => import('@/views/ReservationsView.vue'), meta: { module: 'reservations', nav: 'reservations' } },
      { path: 'inventory', name: 'inventory', component: () => import('@/views/InventoryView.vue'), meta: { module: 'inventory', nav: 'inventory' } },
      { path: 'finance', name: 'finance', component: () => import('@/views/FinanceView.vue'), meta: { module: 'finance', nav: 'finance' } },
      { path: 'reports', name: 'reports', component: () => import('@/views/ReportsView.vue'), meta: { module: 'reports', nav: 'reports' } },
      { path: 'staff', name: 'staff', component: () => import('@/views/StaffView.vue'), meta: { module: 'staff', nav: 'staff' } },
      { path: 'hr', name: 'hr', component: () => import('@/views/HrView.vue'), meta: { module: 'hr', nav: 'hr' } },
      { path: 'tenants', name: 'tenants', component: () => import('@/views/TenantsView.vue'), meta: { module: 'tenants', nav: 'tenants' } },
      { path: 'help', name: 'help', component: () => import('@/views/HelpView.vue'), meta: { nav: 'help' } },
      { path: 'audit', name: 'audit', component: () => import('@/views/AuditView.vue'), meta: { module: 'audit', nav: 'audit' } },
      { path: 'backup', name: 'backup', component: () => import('@/views/BackupView.vue'), meta: { module: 'backup', nav: 'backup' } },
      { path: 'settings', name: 'settings', component: () => import('@/views/SettingsView.vue'), meta: { module: 'settings', nav: 'settings' } },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/login' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  if (to.meta.public) return true
  if (to.name === 'login' && tokens.access) {
    const auth = useAuthStore()
    if (await auth.ensureLoaded()) return { name: auth.home }
  }
  if (!tokens.access) return { name: 'login', query: { redirect: to.fullPath } }
  const auth = useAuthStore()
  const ui = useUiStore()
  const loaded = await auth.ensureLoaded()
  if (!loaded) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'home') {
    const home = auth.hasModule('dashboard') ? 'dashboard' : auth.hasModule('kitchen') ? 'kitchen' : 'pos'
    return { name: home }
  }
  if (to.meta.module && !auth.hasModule(to.meta.module)) {
    ui.toast(i18n.global.t('errors.forbidden'), 'error')
    const fallback = auth.hasModule('dashboard') ? 'dashboard' : auth.hasModule('kitchen') ? 'kitchen' : 'pos'
    return { name: fallback }
  }
  return true
})

router.afterEach((to) => {
  const base = i18n.global.t('appName')
  document.title = to.meta.nav ? `${i18n.global.t(`nav.${to.meta.nav}`)} · ${base}` : base
})

export default router
