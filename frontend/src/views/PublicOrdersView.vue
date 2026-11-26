<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { publicApi } from '@/api'
import { errorKey } from '@/api/http'
import { useUiStore } from '@/stores/ui'
import { money, dateTime } from '@/utils/format'
import { readOrderIds } from '@/utils/publicOrders'
import AppIcon from '@/components/AppIcon.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import PublicHeader from '@/components/PublicHeader.vue'
import AtmosphereBg from '@/components/AtmosphereBg.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)
const orders = ref([])
const loading = ref(true)
const error = ref('')
const currency = ref('UZS')
const cancelOpen = ref(false)
const cancelTarget = ref(null)
const cancelReason = ref('')
const cancelling = ref(false)
let timer = null

const activeOrders = computed(() => orders.value.some((order) => !['completed', 'cancelled'].includes(order.status)))

async function load() {
  const ids = readOrderIds()
  if (!ids.length) {
    orders.value = []
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    const { data } = await publicApi.orders(ids.join(','))
    orders.value = data.results || []
  } catch (err) {
    error.value = t(errorKey(err))
  } finally {
    loading.value = false
  }
}

async function refresh() {
  await load()
  startPolling()
}

function startPolling() {
  stopPolling()
  timer = setInterval(async () => {
    if (!activeOrders.value) return stopPolling()
    await load()
  }, 15000)
}

function stopPolling() {
  if (timer) clearInterval(timer)
  timer = null
}

function orderTypeLabel(type) {
  return t(`orderType.${type}`)
}

function canCancel(order) {
  return !['completed', 'cancelled'].includes(order.status) && order.payment_status !== 'paid'
}

function openCancel(order) {
  cancelTarget.value = order
  cancelReason.value = ''
  cancelOpen.value = true
}

async function confirmCancel() {
  if (!cancelTarget.value || cancelReason.value.trim().length < 3 || cancelling.value) return
  cancelling.value = true
  try {
    await publicApi.cancel(cancelTarget.value.client_uuid, cancelReason.value.trim())
    ui.toast(t('public.cancelSuccess'), 'success')
    cancelOpen.value = false
    await load()
  } catch (err) {
    ui.toast(t(errorKey(err)), 'error')
  } finally {
    cancelling.value = false
  }
}

onMounted(async () => {
  await load()
  if (activeOrders.value) startPolling()
})
onUnmounted(stopPolling)
</script>

<template>
  <div class="menu-page">
    <AtmosphereBg />
    <PublicHeader :title="$t('public.myOrders')" :subtitle="$t('public.myOrdersSubtitle')" />

    <main class="public-page">
      <div class="public-page-head">
        <p class="muted small">{{ $t('public.myOrdersHint') }}</p>
        <button class="btn btn-secondary btn-sm" type="button" :disabled="loading" @click="refresh">
          <AppIcon name="refresh" :size="14" /> {{ $t('public.refresh') }}
        </button>
      </div>

      <div v-if="loading" class="menu-empty">{{ $t('common.loading') }}</div>
      <div v-else-if="error" class="menu-empty">{{ error }}</div>
      <div v-else-if="!orders.length" class="public-empty">
        <span class="public-empty-icon">🧾</span>
        <h2>{{ $t('public.noOrders') }}</h2>
        <p>{{ $t('public.noOrdersHint') }}</p>
        <RouterLink class="btn btn-primary" to="/menu">{{ $t('public.viewMenu') }}</RouterLink>
      </div>

      <div v-else class="public-orders">
        <article v-for="order in orders" :key="order.client_uuid" class="public-order-card">
          <div class="public-order-top">
            <div>
              <div class="public-order-number">#{{ order.number }}</div>
              <div class="muted small">{{ dateTime(order.created_at, ui.lang) }}</div>
            </div>
            <StatusBadge :status="order.status" />
          </div>
          <div class="public-order-meta">
            <span>{{ orderTypeLabel(order.type) }}</span>
            <span v-if="order.table">{{ $t('public.table') }} №{{ order.table }}</span>
            <strong>{{ money(order.total, currency, ui.lang) }}</strong>
          </div>
          <div v-if="order.address" class="muted small">{{ order.address }}</div>
          <ul class="public-order-items">
            <li v-for="(item, index) in order.items" :key="index">
              <span>{{ item.name }} × {{ item.quantity }}</span>
              <span>{{ money(Number(item.price) * item.quantity, currency, ui.lang) }}</span>
            </li>
          </ul>
          <div v-if="order.cancel_reason" class="public-order-cancel">{{ order.cancel_reason }}</div>
          <div v-if="canCancel(order)" class="public-order-actions">
            <button class="btn btn-danger btn-sm" type="button" @click="openCancel(order)">
              {{ $t('public.cancelOrder') }}
            </button>
          </div>
        </article>
      </div>
    </main>

    <footer class="menu-foot">{{ $t('public.poweredBy') }}</footer>

    <ModalDialog v-if="cancelOpen" :title="$t('public.cancelOrder')" @close="cancelOpen = false">
      <p class="muted small">{{ $t('public.cancelHint') }}</p>
      <label class="field">
        <span class="label">{{ $t('public.cancelReason') }}</span>
        <textarea v-model="cancelReason" class="textarea" rows="3" :placeholder="$t('public.cancelPlaceholder')" />
      </label>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="cancelOpen = false">{{ $t('common.back') }}</button>
        <button
          class="btn btn-danger"
          type="button"
          :disabled="cancelling || cancelReason.trim().length < 3"
          @click="confirmCancel"
        >
          {{ $t('public.cancelConfirm') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>
