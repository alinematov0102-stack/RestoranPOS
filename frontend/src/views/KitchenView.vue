<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useRealtimeStore } from '@/stores/realtime'
import { kitchenApi, orderApi } from '@/api'
import { errorKey } from '@/api/http'
import { autoPrint, markPrinted } from '@/utils/print'
import PageHeader from '@/components/PageHeader.vue'
import AppIcon from '@/components/AppIcon.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const realtime = useRealtimeStore()
const orders = ref([])
const loading = ref(true)
const busyId = ref(null)
const t = (key) => i18n.global.t(key)

const newCount = computed(() => orders.value.filter((order) => order.status === 'new').length)

// Every new order gets a kitchen ticket sent to the printer. Orders that were
// already on screen when the page opened are only marked, never reprinted.
let ticketsPrimed = false

async function printNewTickets() {
  const fresh = orders.value.filter((order) => order.status === 'new')
  if (!ticketsPrimed) {
    fresh.forEach((order) => markPrinted('kitchen', order.id))
    ticketsPrimed = true
    return
  }
  for (const order of fresh) {
    await autoPrint('kitchen', order.id, () => orderApi.ticketBlob(order.id, ui.lang))
  }
}

async function load() {
  try {
    const { data } = await kitchenApi.queue()
    orders.value = data.results || data
    await printNewTickets()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

async function setStatus(order, status) {
  if (busyId.value) return
  busyId.value = order.id
  try {
    await orderApi.setStatus(order.id, status)
    ui.toast(t('kitchen.readyDone'), 'success', 2000)
    await load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    busyId.value = null
  }
}

function waitingClass(order) {
  if (order.waiting_minutes >= 25 && order.status !== 'ready') return 'is-late'
  if (order.status === 'preparing') return 'is-preparing'
  if (order.status === 'ready') return 'is-ready'
  return ''
}

function nextAction(order) {
  if (order.status === 'new') return { status: 'accepted', label: t('kitchen.accept') }
  if (order.status === 'accepted') return { status: 'preparing', label: t('kitchen.start') }
  if (order.status === 'preparing') return { status: 'ready', label: t('kitchen.ready') }
  return null
}

let timer = null
watch(
  () => realtime.kitchenRevision,
  () => {
    clearTimeout(timer)
    timer = setTimeout(load, 500)
  },
)

onMounted(() => {
  realtime.connect()
  load()
})
</script>

<template>
  <div>
    <PageHeader :title="$t('kitchen.title')" :subtitle="$t('kitchen.subtitle')">
      <template #actions>
        <span class="live-pill">
          <span class="realtime-dot" :class="{ 'is-off': realtime.status !== 'open' }" />
          {{ $t('kitchen.live') }}
        </span>
        <span class="badge is-new">{{ newCount }}</span>
        <button class="btn btn-secondary" type="button" @click="load">
          <AppIcon name="refresh" :size="16" /> {{ $t('common.refresh') }}
        </button>
      </template>
    </PageHeader>

    <div v-if="loading" class="kitchen-grid">
      <div v-for="n in 6" :key="n" class="kitchen-card" style="height: 220px; opacity: 0.5" />
    </div>
    <div v-else-if="!orders.length" class="card empty-state">
      <div class="empty-icon"><AppIcon name="kitchen" :size="20" /></div>
      <strong>{{ $t('kitchen.empty') }}</strong>
      <span>{{ $t('kitchen.emptyHint') }}</span>
    </div>
    <div v-else class="kitchen-grid">
      <article v-for="order in orders" :key="order.id" class="kitchen-card" :class="waitingClass(order)">
        <div class="kitchen-head">
          <div>
            <div class="kitchen-title">#{{ order.number }}</div>
            <div class="muted small">
              {{ order.table ? `${$t('kitchen.table')} ${order.table}` : $t(`orderType.${order.type}`) }}
            </div>
          </div>
          <div style="text-align: right">
            <StatusBadge :status="order.status" />
            <div class="kitchen-wait" :class="{ 'is-late': order.waiting_minutes >= 25 }">
              {{ order.waiting_minutes }} {{ $t('kitchen.minutes') }}
            </div>
          </div>
        </div>
        <div class="kitchen-items">
          <div v-for="item in order.items" :key="item.id" class="kitchen-item">
            <span class="kitchen-qty">{{ item.quantity }}×</span>
            <div>
              <div class="cell-main">{{ item.name }}</div>
              <div v-if="item.note" class="cell-sub">{{ item.note }}</div>
            </div>
          </div>
          <div v-if="order.note" class="kitchen-note">{{ order.note }}</div>
        </div>
        <div class="kitchen-foot">
          <button
            v-if="nextAction(order)"
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="busyId === order.id"
            @click="setStatus(order, nextAction(order).status)"
          >
            <AppIcon name="check" :size="14" />
            {{ nextAction(order).label }}
          </button>
          <span v-else class="badge is-ready">{{ $t('status.ready') }}</span>
        </div>
      </article>
    </div>
  </div>
</template>
