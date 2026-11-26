<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { reportApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, todayISO, monthStartISO } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import MiniBars from '@/components/MiniBars.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const summary = ref(null)
const dateFrom = ref(monthStartISO())
const dateTo = ref(todayISO())
const loading = ref(true)
const exporting = ref(false)
const exportingPdf = ref(false)

const currency = computed(() => auth.settings.currency || 'UZS')
const chartData = computed(() =>
  (summary.value?.by_day || []).map((row) => ({ label: String(row.date).slice(5), value: Number(row.revenue) })),
)
const paymentTotal = computed(() =>
  (summary.value?.by_payment || []).reduce((sum, row) => sum + Number(row.revenue), 0) || 1,
)

async function load() {
  loading.value = true
  try {
    const { data } = await reportApi.summary({ date_from: dateFrom.value, date_to: dateTo.value })
    summary.value = data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function quickRange(days) {
  const end = new Date()
  const start = new Date()
  start.setDate(end.getDate() - days + 1)
  dateTo.value = end.toISOString().slice(0, 10)
  dateFrom.value = start.toISOString().slice(0, 10)
  load()
}

async function exportXlsx() {
  if (exporting.value) return
  exporting.value = true
  try {
    const response = await reportApi.exportUrl({ date_from: dateFrom.value, date_to: dateTo.value })
    const url = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = url
    link.download = `report-${dateFrom.value}-${dateTo.value}.xlsx`
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 5000)
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    exporting.value = false
  }
}

async function exportPdf() {
  if (exportingPdf.value) return
  exportingPdf.value = true
  try {
    const response = await reportApi.exportPdf({
      date_from: dateFrom.value,
      date_to: dateTo.value,
      lang: ui.lang,
    })
    const url = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = url
    link.download = `report-${dateFrom.value}-${dateTo.value}.pdf`
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 5000)
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    exportingPdf.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('reports.title')" :subtitle="$t('reports.subtitle')">
      <template #actions>
        <button class="btn btn-secondary" type="button" :disabled="exportingPdf" @click="exportPdf">
          <AppIcon name="download" :size="16" /> {{ exportingPdf ? $t('common.loading') : $t('reports.exportPdf') }}
        </button>
        <button class="btn btn-secondary" type="button" :disabled="exporting" @click="exportXlsx">
          <AppIcon name="download" :size="16" /> {{ exporting ? $t('common.loading') : $t('reports.exportXlsx') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <label class="label">{{ $t('reports.dateFrom') }}</label>
      <input v-model="dateFrom" type="date" class="input" style="width: auto" />
      <label class="label">{{ $t('reports.dateTo') }}</label>
      <input v-model="dateTo" type="date" class="input" style="width: auto" />
      <button class="btn btn-primary btn-sm" type="button" @click="load">{{ $t('common.apply') }}</button>
      <button class="btn btn-ghost btn-sm" type="button" @click="quickRange(7)">7</button>
      <button class="btn btn-ghost btn-sm" type="button" @click="quickRange(30)">30</button>
      <button class="btn btn-ghost btn-sm" type="button" @click="quickRange(90)">90</button>
    </div>

    <div v-if="loading" class="card empty-state">{{ $t('common.loading') }}</div>
    <template v-else-if="summary">
      <div class="grid grid-4">
        <StatCard :label="$t('reports.revenue')" :value="money(summary.totals.revenue, currency, ui.lang)" icon="finance" />
        <StatCard :label="$t('reports.orders')" :value="number(summary.totals.orders, ui.lang)" icon="orders" tone="info" />
        <StatCard :label="$t('reports.expenses')" :value="money(summary.totals.expenses, currency, ui.lang)" icon="finance" tone="danger" />
        <StatCard :label="$t('reports.profit')" :value="money(summary.totals.profit, currency, ui.lang)" icon="reports" tone="warn" />
      </div>

      <div class="grid grid-3 mt">
        <div class="report-metric"><span>{{ $t('reports.discount') }}</span><strong>{{ money(summary.totals.discount, currency, ui.lang) }}</strong></div>
        <div class="report-metric"><span>{{ $t('reports.service') }}</span><strong>{{ money(summary.totals.service, currency, ui.lang) }}</strong></div>
        <div class="report-metric"><span>{{ $t('orders.paid') }}</span><strong>{{ money(summary.totals.paid, currency, ui.lang) }}</strong></div>
      </div>

      <section class="card mt">
        <div class="card-head"><h2 class="card-title">{{ $t('reports.revenueChart') }}</h2></div>
        <div class="card-body">
          <MiniBars :data="chartData" :format="(value) => number(value, ui.lang)" />
        </div>
      </section>

      <div class="grid grid-3 mt">
        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('reports.byPayment') }}</h2></div>
          <div class="card-body">
            <div v-if="!summary.by_payment.length" class="empty-state">{{ $t('reports.noData') }}</div>
            <div v-for="row in summary.by_payment" :key="row.method" class="list-row">
              <div>
                <div class="cell-main">{{ $t(`paymentMethod.${row.method}`) }}</div>
                <div class="cell-sub">{{ row.count }}</div>
              </div>
              <div class="row">
                <div class="progress"><span :style="{ width: `${(Number(row.revenue) / paymentTotal) * 100}%` }" /></div>
                <strong>{{ money(row.revenue, currency, ui.lang) }}</strong>
              </div>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('reports.byType') }}</h2></div>
          <div class="card-body">
            <div v-if="!summary.by_type.length" class="empty-state">{{ $t('reports.noData') }}</div>
            <div v-for="row in summary.by_type" :key="row.type" class="list-row">
              <span>{{ $t(`orderType.${row.type}`) }}</span>
              <span class="row"><span class="muted small">{{ row.orders }}</span><strong>{{ money(row.revenue, currency, ui.lang) }}</strong></span>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('reports.byWaiter') }}</h2></div>
          <div class="card-body">
            <div v-if="!summary.by_waiter.length" class="empty-state">{{ $t('reports.noData') }}</div>
            <div v-for="row in summary.by_waiter" :key="row.name" class="list-row">
              <span>{{ row.name }}</span>
              <span class="row"><span class="muted small">{{ row.orders }}</span><strong>{{ money(row.revenue, currency, ui.lang) }}</strong></span>
            </div>
          </div>
        </section>
      </div>

      <section class="card mt">
        <div class="card-head"><h2 class="card-title">{{ $t('reports.topProducts') }}</h2></div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('common.name') }}</th>
                <th class="numeric">{{ $t('reports.quantity') }}</th>
                <th class="numeric">{{ $t('reports.revenue') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in summary.top_products" :key="row.name">
                <td>{{ row.name }}</td>
                <td class="numeric">{{ row.quantity }}</td>
                <td class="numeric">{{ money(row.revenue, currency, ui.lang) }}</td>
              </tr>
              <tr v-if="!summary.top_products.length"><td colspan="3" class="empty-state">{{ $t('reports.noData') }}</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>
