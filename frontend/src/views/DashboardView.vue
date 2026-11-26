<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { useRealtimeStore } from '@/stores/realtime'
import { reportApi, inventoryApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, dateTime, timeOnly } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import MiniBars from '@/components/MiniBars.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const realtime = useRealtimeStore()

const data = ref(null)
const lowStock = ref([])
const loading = ref(true)
const refreshing = ref(false)

const currency = computed(() => auth.settings.currency || 'UZS')
const chartData = computed(() =>
  (data.value?.sales_chart || []).map((row) => ({
    label: row.date.slice(5),
    value: Number(row.revenue),
  })),
)
const statusRows = computed(() => {
  const counts = data.value?.status_counts || {}
  return ['new', 'accepted', 'preparing', 'ready', 'delivering', 'completed'].map((status) => ({
    status,
    count: counts[status] || 0,
  }))
})
const tableRows = computed(() => {
  const counts = data.value?.table_counts || {}
  return [
    { status: 'free', count: counts.free || 0 },
    { status: 'occupied', count: counts.occupied || 0 },
    { status: 'reserved', count: counts.reserved || 0 },
  ]
})
const maxProduct = computed(() => Math.max(...(data.value?.top_products || []).map((p) => Number(p.revenue)), 1))

async function load(showSpinner = true) {
  if (showSpinner) loading.value = true
  try {
    const { data: dashboard } = await reportApi.dashboard()
    data.value = dashboard
    if (dashboard.low_stock_count > 0) {
      const response = await inventoryApi.lowStock()
      lowStock.value = response.data.results || []
    } else {
      lowStock.value = []
    }
  } catch (error) {
    ui.toast(i18n.global.t(errorKey(error)), 'error')
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

async function refresh() {
  refreshing.value = true
  await new Promise((resolve) => setTimeout(resolve, 350))
  await load(false)
}

let timer = null
watch(
  () => realtime.ordersRevision,
  () => {
    clearTimeout(timer)
    timer = setTimeout(() => load(false), 1200)
  },
)

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('dashboard.title')" :subtitle="$t('dashboard.subtitle')">
      <template #actions>
        <button class="btn btn-secondary" type="button" :disabled="refreshing" @click="refresh">
          <AppIcon name="refresh" :size="16" />
          {{ $t('common.refresh') }}
        </button>
        <RouterLink v-if="auth.hasModule('pos')" :to="{ name: 'pos' }" class="btn btn-primary">
          <AppIcon name="pos" :size="16" />
          {{ $t('dashboard.openPos') }}
        </RouterLink>
      </template>
    </PageHeader>

    <div v-if="loading" class="grid grid-4">
      <div v-for="n in 4" :key="n" class="stat-card"><div class="stat-icon" /><div style="flex: 1"><div class="skeleton" style="width: 70%; height: 12px; background: var(--surface-3); border-radius: 4px" /><div class="skeleton" style="width: 45%; height: 20px; margin-top: 8px; background: var(--surface-3); border-radius: 4px" /></div></div>
    </div>

    <template v-else-if="data">
      <div class="grid grid-4">
        <StatCard :label="$t('dashboard.revenueToday')" :value="money(data.today.revenue, currency, ui.lang)" icon="finance" />
        <StatCard :label="$t('dashboard.ordersToday')" :value="number(data.today.orders, ui.lang)" icon="orders" tone="info" />
        <StatCard :label="$t('dashboard.avgCheck')" :value="money(data.today.avg_check, currency, ui.lang)" icon="reports" />
        <StatCard :label="$t('dashboard.activeOrders')" :value="number(data.today.active_orders, ui.lang)" icon="kitchen" tone="warn" />
      </div>

      <div class="grid grid-2 mt">
        <section class="card">
          <div class="card-head">
            <h2 class="card-title">{{ $t('dashboard.sales7d') }}</h2>
            <span class="muted small">{{ $t('dashboard.revenue') }}</span>
          </div>
          <div class="card-body">
            <MiniBars :data="chartData" :format="(value) => number(value, ui.lang)" />
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <h2 class="card-title">{{ $t('dashboard.topProducts') }}</h2>
            <span class="muted small">{{ $t('reports.quantity') }}</span>
          </div>
          <div class="card-body">
            <div v-if="!data.top_products.length" class="empty-state">{{ $t('dashboard.noSales') }}</div>
            <div v-for="product in data.top_products" :key="product.name" class="list-row">
              <div style="min-width: 0">
                <div class="cell-main">{{ product.name }}</div>
                <div class="cell-sub">{{ money(product.revenue, currency, ui.lang) }}</div>
              </div>
              <div class="row">
                <div class="progress"><span :style="{ width: `${(Number(product.revenue) / maxProduct) * 100}%` }" /></div>
                <strong>{{ product.quantity }}</strong>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="grid grid-3 mt">
        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('dashboard.tables') }}</h2></div>
          <div class="card-body grid" style="gap: 8px">
            <div v-for="row in tableRows" :key="row.status" class="between">
              <span class="row"><StatusBadge :status="row.status" group="tableStatus" /></span>
              <strong>{{ row.count }}</strong>
            </div>
          </div>
        </section>
        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('dashboard.statusBreakdown') }}</h2></div>
          <div class="card-body grid" style="gap: 8px">
            <div v-for="row in statusRows" :key="row.status" class="between">
              <StatusBadge :status="row.status" />
              <strong>{{ row.count }}</strong>
            </div>
          </div>
        </section>
        <section class="card">
          <div class="card-head">
            <h2 class="card-title">{{ $t('dashboard.lowStock') }}</h2>
            <span class="badge is-preparing">{{ data.low_stock_count }}</span>
          </div>
          <div class="card-body">
            <div v-if="!lowStock.length" class="empty-state">{{ $t('inventory.allGood') }}</div>
            <div v-for="item in lowStock.slice(0, 6)" :key="item.id" class="list-row">
              <span>{{ item.name }}</span>
              <span class="danger-text strong">{{ number(item.stock, ui.lang) }} {{ item.unit }}</span>
            </div>
            <RouterLink v-if="auth.hasModule('inventory')" :to="{ name: 'inventory' }" class="link-btn" style="display: inline-block; margin-top: 8px">
              {{ $t('dashboard.viewAll') }}
            </RouterLink>
          </div>
        </section>
      </div>

      <section class="card mt">
        <div class="card-head">
          <h2 class="card-title">{{ $t('dashboard.recentOrders') }}</h2>
          <RouterLink v-if="auth.hasModule('orders')" :to="{ name: 'orders' }" class="link-btn">{{ $t('dashboard.viewAll') }}</RouterLink>
        </div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('orders.order') }}</th>
                <th>{{ $t('orders.table') }}</th>
                <th>{{ $t('orders.total') }}</th>
                <th>{{ $t('common.status') }}</th>
                <th>{{ $t('orders.payment') }}</th>
                <th>{{ $t('orders.created') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in data.recent_orders" :key="order.id">
                <td><span class="cell-main">#{{ order.number }}</span></td>
                <td>{{ order.table__number || $t(`orderType.${order.type}`) }}</td>
                <td class="numeric">{{ money(order.total, currency, ui.lang) }}</td>
                <td><StatusBadge :status="order.status" /></td>
                <td><StatusBadge :status="order.payment_status" group="paymentStatus" /></td>
                <td class="muted">{{ timeOnly(order.created_at, ui.lang) }}</td>
              </tr>
              <tr v-if="!data.recent_orders.length">
                <td colspan="6" class="empty-state">{{ $t('common.noData') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>
