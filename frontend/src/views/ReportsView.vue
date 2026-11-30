<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { reportApi, staffApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, todayISO, monthStartISO } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import MiniBars from '@/components/MiniBars.vue'
import ModalDialog from '@/components/ModalDialog.vue'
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
const salaries = ref(null)
const salaryModal = ref(false)
const savingSalary = ref(false)
const salaryForm = ref({ employee: null, salary_kind: 'monthly', amount: 0, occurred_on: todayISO(), description: '' })

const canPaySalary = computed(() => ['admin', 'manager'].includes(auth.role))
const canEditRate = computed(() => auth.role === 'admin')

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
    const params = { date_from: dateFrom.value, date_to: dateTo.value }
    const [summaryResponse, salaryResponse] = await Promise.all([
      reportApi.summary(params),
      reportApi.salaries(params),
    ])
    summary.value = summaryResponse.data
    salaries.value = salaryResponse.data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function openSalary(staffMember = null) {
  const first = staffMember || salaries.value?.staff?.[0] || null
  salaryForm.value = {
    employee: first?.id || null,
    salary_kind: first?.salary_type || 'monthly',
    amount: Number(first?.salary_amount || 0),
    occurred_on: todayISO(),
    description: '',
  }
  salaryModal.value = true
}

function onSalaryEmployee() {
  const picked = salaries.value?.staff?.find((row) => row.id === salaryForm.value.employee)
  if (picked) {
    salaryForm.value.salary_kind = picked.salary_type
    salaryForm.value.amount = Number(picked.salary_amount || 0)
  }
}

async function saveSalary() {
  if (!salaryForm.value.employee || Number(salaryForm.value.amount) <= 0 || savingSalary.value) {
    return ui.toast(t('errors.validation'), 'error')
  }
  savingSalary.value = true
  try {
    await reportApi.paySalary({
      employee: salaryForm.value.employee,
      salary_kind: salaryForm.value.salary_kind,
      amount: salaryForm.value.amount,
      occurred_on: salaryForm.value.occurred_on,
      description: salaryForm.value.description,
    })
    ui.toast(t('reports.salarySaved'), 'success')
    salaryModal.value = false
    await load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    savingSalary.value = false
  }
}

async function removeSalary(payment) {
  if (!window.confirm(t('reports.salaryDeleteConfirm'))) return
  try {
    await reportApi.removeSalary(payment.id)
    ui.toast(t('common.deleted'), 'success')
    await load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function saveSalaryRate(row) {
  try {
    await staffApi.update(row.id, { salary_type: row.salary_type, salary_amount: row.salary_amount || 0 })
    ui.toast(t('common.saved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
    await load()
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

      <section class="card mt salary-card">
        <div class="card-head">
          <div>
            <h2 class="card-title">{{ $t('reports.salaryTitle') }}</h2>
            <p class="hint" style="margin: 2px 0 0">{{ $t('reports.salaryHint') }}</p>
          </div>
          <button
            v-if="canPaySalary && salaries?.staff?.length"
            class="btn btn-primary btn-sm"
            type="button"
            @click="openSalary()"
          >
            <AppIcon name="plus" :size="14" /> {{ $t('reports.salaryPay') }}
          </button>
        </div>
        <div v-if="salaries" class="card-body">
          <div class="grid grid-4">
            <div class="report-metric"><span>{{ $t('reports.salaryPaidTotal') }}</span><strong>{{ money(salaries.totals.paid, currency, ui.lang) }}</strong></div>
            <div class="report-metric"><span>{{ $t('salaryType.daily') }}</span><strong>{{ money(salaries.totals.by_kind.daily, currency, ui.lang) }}</strong></div>
            <div class="report-metric"><span>{{ $t('salaryType.weekly') }}</span><strong>{{ money(salaries.totals.by_kind.weekly, currency, ui.lang) }}</strong></div>
            <div class="report-metric"><span>{{ $t('salaryType.monthly') }}</span><strong>{{ money(salaries.totals.by_kind.monthly, currency, ui.lang) }}</strong></div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('staff.fullName') }}</th>
                <th>{{ $t('staff.role') }}</th>
                <th>{{ $t('reports.salaryType') }}</th>
                <th class="numeric">{{ $t('reports.salaryAmount') }}</th>
                <th class="numeric">{{ $t('reports.salaryPaid') }}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              <tr v-if="!salaries?.staff?.length"><td colspan="6" class="empty-state">{{ $t('reports.noData') }}</td></tr>
              <tr v-for="row in salaries?.staff || []" v-else :key="row.id">
                <td>
                  <div class="cell-main">{{ row.name }}</div>
                  <div class="cell-sub">{{ row.username }}</div>
                </td>
                <td><span class="badge is-new">{{ $t(`roles.${row.role}`) }}</span></td>
                <td>
                  <select v-model="row.salary_type" class="select" style="width: auto" :disabled="!canEditRate" @change="saveSalaryRate(row)">
                    <option value="daily">{{ $t('salaryType.daily') }}</option>
                    <option value="weekly">{{ $t('salaryType.weekly') }}</option>
                    <option value="monthly">{{ $t('salaryType.monthly') }}</option>
                  </select>
                </td>
                <td class="numeric">
                  <input
                    v-model.number="row.salary_amount"
                    type="number"
                    min="0"
                    step="1000"
                    class="input salary-input"
                    :disabled="!canEditRate"
                    @change="saveSalaryRate(row)"
                  />
                </td>
                <td class="numeric"><strong>{{ money(row.paid, currency, ui.lang) }}</strong></td>
                <td>
                  <div class="table-actions">
                    <button v-if="canPaySalary" class="btn btn-secondary btn-sm" type="button" @click="openSalary(row)">
                      {{ $t('reports.salaryPay') }}
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="salaries?.payments?.length" class="card mt">
        <div class="card-head"><h2 class="card-title">{{ $t('reports.salaryPayments') }}</h2></div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('common.date') }}</th>
                <th>{{ $t('staff.fullName') }}</th>
                <th>{{ $t('reports.salaryType') }}</th>
                <th>{{ $t('finance.description') }}</th>
                <th class="numeric">{{ $t('finance.amount') }}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              <tr v-for="payment in salaries.payments" :key="payment.id">
                <td class="muted small">{{ payment.occurred_on }}</td>
                <td>{{ payment.employee_name }}</td>
                <td>{{ payment.salary_kind ? $t(`salaryType.${payment.salary_kind}`) : '—' }}</td>
                <td>{{ payment.description || '—' }}</td>
                <td class="numeric danger-text">−{{ money(payment.amount, currency, ui.lang) }}</td>
                <td>
                  <div class="table-actions">
                    <button v-if="canPaySalary" class="btn btn-danger btn-sm" type="button" @click="removeSalary(payment)">
                      <AppIcon name="trash" :size="14" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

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

    <ModalDialog v-if="salaryModal" :title="$t('reports.salaryPayTitle')" @close="salaryModal = false">
      <div class="form-grid">
        <div class="field span-2">
          <label class="label">{{ $t('staff.fullName') }}</label>
          <select v-model.number="salaryForm.employee" class="select" @change="onSalaryEmployee">
            <option v-for="row in salaries?.staff || []" :key="row.id" :value="row.id">
              {{ row.name }} · {{ $t(`roles.${row.role}`) }}
            </option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('reports.salaryType') }}</label>
          <select v-model="salaryForm.salary_kind" class="select">
            <option value="daily">{{ $t('salaryType.daily') }}</option>
            <option value="weekly">{{ $t('salaryType.weekly') }}</option>
            <option value="monthly">{{ $t('salaryType.monthly') }}</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('finance.amount') }}</label>
          <input v-model.number="salaryForm.amount" type="number" min="0" step="1000" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('finance.date') }}</label>
          <input v-model="salaryForm.occurred_on" type="date" class="input" />
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('finance.description') }}</label>
          <input v-model="salaryForm.description" class="input" :placeholder="$t('reports.salaryNotePlaceholder')" />
        </div>
        <p class="hint span-2">{{ $t('reports.salaryExpenseHint') }}</p>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="salaryModal = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="savingSalary" @click="saveSalary">
          {{ savingSalary ? $t('common.loading') : $t('common.save') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>
