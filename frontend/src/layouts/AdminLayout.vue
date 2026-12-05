<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { useRealtimeStore } from '@/stores/realtime'
import { useThemeStore } from '@/stores/theme'
import AppIcon from '@/components/AppIcon.vue'
import { dateTime } from '@/utils/format'
import i18n from '@/i18n'
import { systemApi } from '@/api'

const auth = useAuthStore()
const ui = useUiStore()
const realtime = useRealtimeStore()
const theme = useThemeStore()
const route = useRoute()
const router = useRouter()
const notificationsOpen = ref(false)
const notifWrap = ref(null)
const restaurantName = ref('')
const restaurantLogo = ref('')

const navItems = [
  { name: 'dashboard', module: 'dashboard', icon: 'dashboard' },
  { name: 'pos', module: 'pos', icon: 'pos' },
  { name: 'orders', module: 'orders', icon: 'orders' },
  { name: 'kitchen', module: 'kitchen', icon: 'kitchen' },
  { name: 'products', module: 'products', icon: 'products' },
  { name: 'categories', module: 'categories', icon: 'categories' },
  { name: 'tables', module: 'tables', icon: 'tables' },
  { name: 'customers', module: 'customers', icon: 'customers' },
  { name: 'reservations', module: 'reservations', icon: 'reservations' },
  { name: 'inventory', module: 'inventory', icon: 'inventory' },
  { name: 'finance', module: 'finance', icon: 'finance' },
  { name: 'reports', module: 'reports', icon: 'reports' },
  { name: 'staff', module: 'staff', icon: 'staff' },
  { name: 'hr', module: 'hr', icon: 'staff' },
  { name: 'tenants', module: 'tenants', icon: 'dashboard', platformOnly: true },
  { name: 'audit', module: 'audit', icon: 'audit' },
  { name: 'backup', module: 'backup', icon: 'backup', platformOnly: true },
  { name: 'settings', module: 'settings', icon: 'settings' },
  { name: 'help', module: 'help', icon: 'help' },
]

const visibleNav = computed(() =>
  navItems.filter((item) => auth.hasModule(item.module) && (!item.platformOnly || auth.user?.is_superuser)),
)
const pageLabel = computed(() => (route.meta.nav ? i18n.global.t(`nav.${route.meta.nav}`) : ''))
const roleLabel = computed(() => (auth.user ? i18n.global.t(`roles.${auth.user.role}`) : ''))
const connectionState = computed(() => realtime.status)

watch(
  () => route.fullPath,
  () => {
    ui.sidebarOpen = false
    notificationsOpen.value = false
  },
)

function setLang(lang) {
  ui.setLang(lang)
  document.title = route.meta.nav ? `${i18n.global.t(`nav.${route.meta.nav}`)} · ${i18n.global.t('appName')}` : i18n.global.t('appName')
}

async function logout() {
  realtime.disconnect()
  await auth.logout()
  router.push({ name: 'login' })
}

function onKey(event) {
  if (event.key === 'Escape') {
    ui.sidebarOpen = false
    notificationsOpen.value = false
  }
}

function onDocumentClick(event) {
  if (!notificationsOpen.value) return
  if (notifWrap.value && !notifWrap.value.contains(event.target)) {
    notificationsOpen.value = false
  }
}

watch(
  () => ui.theme,
  () => theme.applyActive(),
)

onMounted(() => {
  theme.load()
  systemApi.settings().then(({ data }) => { restaurantName.value = data.name || ''; restaurantLogo.value = data.logo || '' }).catch(() => {})
  realtime.connect()
  realtime.loadNotifications()
  document.addEventListener('keydown', onKey)
  document.addEventListener('click', onDocumentClick)
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKey)
  document.removeEventListener('click', onDocumentClick)
})
</script>

<template>
  <div class="app-shell">
    <div v-if="ui.sidebarOpen" class="sidebar-scrim" @click="ui.sidebarOpen = false" />
    <aside class="sidebar" :class="{ 'is-open': ui.sidebarOpen }">
      <div class="brand">
        <img class="brand-logo-img" :src="restaurantLogo || '/restoran3d-logo.png'" :alt="restaurantName || 'Restaurant logo'" />
        <div class="brand-text">
          <strong>{{ restaurantName || $t('appName') }}</strong>
          <small>{{ $t('appTagline') }}</small>
        </div>
        <button class="icon-btn sidebar-close" type="button" @click="ui.sidebarOpen = false" :aria-label="$t('common.close')">
          <AppIcon name="close" :size="18" />
        </button>
      </div>

      <nav class="nav">
        <RouterLink
          v-for="item in visibleNav"
          :key="item.name"
          :to="{ name: item.name }"
          class="nav-link"
          active-class="is-active"
        >
          <AppIcon :name="item.icon" :size="18" />
          <span>{{ $t(`nav.${item.name}`) }}</span>
          <span v-if="item.name === 'kitchen' && realtime.kitchenRevision" class="nav-live-dot" />
        </RouterLink>
      </nav>

      <div class="sidebar-foot">
        <div class="user-chip">
          <span class="avatar">{{ auth.user?.initials || 'R3' }}</span>
          <div class="user-chip-text">
            <strong>{{ auth.displayName }}</strong>
            <small>{{ roleLabel }}</small>
          </div>
        </div>
        <button class="btn btn-ghost btn-block" type="button" @click="logout">
          <AppIcon name="logout" :size="17" />
          <span>{{ $t('common.logout') }}</span>
        </button>
      </div>
    </aside>

    <div class="app-main">
      <header class="topbar">
        <button class="icon-btn nav-burger" type="button" @click="ui.sidebarOpen = true" :aria-label="$t('common.menu')">
          <AppIcon name="menu" :size="20" />
        </button>
        <div class="topbar-title">
          <span class="topbar-page">{{ pageLabel }}</span>
          <small class="topbar-role">{{ roleLabel }}</small>
        </div>

        <div class="topbar-actions">
          <span class="live-pill" :class="`is-${connectionState}`">
            <span class="realtime-dot" :class="{ 'is-off': connectionState !== 'open' }" />
            {{ connectionState === 'open' ? $t('notifications.live') : $t('notifications.offline') }}
          </span>

          <div class="segmented lang-switch" role="group" :aria-label="$t('common.language')">
            <button type="button" :class="{ 'is-active': ui.lang === 'uz' }" @click="setLang('uz')">UZ</button>
            <button type="button" :class="{ 'is-active': ui.lang === 'ru' }" @click="setLang('ru')">RU</button>
            <button type="button" :class="{ 'is-active': ui.lang === 'en' }" @click="setLang('en')">EN</button>
          </div>

          <button class="icon-btn" type="button" @click="ui.toggleTheme()" :aria-label="$t('common.theme')" :title="$t('common.theme')">
            <AppIcon :name="ui.theme === 'dark' ? 'sun' : 'moon'" :size="19" />
          </button>

          <div ref="notifWrap" class="notif-wrap">
            <button class="icon-btn" type="button" @click="notificationsOpen = !notificationsOpen" :aria-label="$t('notifications.title')">
              <AppIcon name="bell" :size="19" />
              <span v-if="realtime.unread" class="notif-badge">{{ realtime.unread > 9 ? '9+' : realtime.unread }}</span>
            </button>
            <div v-if="notificationsOpen" class="notif-panel">
              <div class="notif-head">
                <strong>{{ $t('notifications.title') }}</strong>
                <button class="link-btn" type="button" @click="realtime.markAllRead()">{{ $t('notifications.markAll') }}</button>
              </div>
              <div class="notif-list">
                <div v-if="!realtime.notifications.length" class="notif-empty">{{ $t('notifications.empty') }}</div>
                <div v-for="item in realtime.notifications" :key="item.id" class="notif-item" :class="{ 'is-unread': !item.is_read }">
                  <span class="notif-kind" />
                  <div>
                    <strong>{{ item.title }}</strong>
                    <p v-if="item.body">{{ item.body }}</p>
                    <small>{{ item.created_at ? dateTime(item.created_at, ui.lang) : '' }}</small>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>
