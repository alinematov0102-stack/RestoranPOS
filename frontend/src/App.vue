<script setup>
import { onMounted, onUnmounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import ToastHost from '@/components/ToastHost.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const auth = useAuthStore()
const realtime = useRealtimeStore()
const router = useRouter()

const showReconnect = computed(() => !ui.online || (realtime.status === 'closed' && Boolean(auth.user)))

function onSessionExpired() {
  auth.reset()
  realtime.disconnect()
  ui.toast(i18n.global.t('errors.unauthorized'), 'error')
  router.push({ name: 'login' })
}

function onReconnected() {
  ui.toast(i18n.global.t('common.reconnected'), 'success', 2500)
  realtime.loadNotifications()
}

onMounted(() => {
  ui.init()
  window.addEventListener('r3d:session-expired', onSessionExpired)
  window.addEventListener('r3d:reconnected', onReconnected)
})

onUnmounted(() => {
  window.removeEventListener('r3d:session-expired', onSessionExpired)
  window.removeEventListener('r3d:reconnected', onReconnected)
})
</script>

<template>
  <div v-if="showReconnect" class="connection-banner" role="status">
    <span class="realtime-dot is-off" />
    {{ ui.online ? $t('common.connectionLost') : $t('common.offline') }}
  </div>
  <RouterView />
  <ToastHost />
</template>
