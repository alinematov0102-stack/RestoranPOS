<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { financeApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, dateTime, todayISO, monthStartISO } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import MiniBars from '@/components/MiniBars.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const summary = ref(null)
const transactions = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 25
const dateFrom = ref(monthStartISO())
const dateTo = ref(todayISO())
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const closing = ref(false)
const form = ref({ type: 'expense', amount: 0, category: '', description: '', occurred_on: todayISO() })

const currency = computed(() => auth.settings.currency || 'UZS')
const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))
const canDelete = computed(() => ['admin', 'manager'].includes(auth.role))
const canClose = computed(() => ['admin', 'manager'].includes(auth.role))
const chartData = computed(() =>
  (summary.value?.daily || []).map((row) => ({ label: String(row.occurred_on).slice(5), value: Number(row.income) })),
)

async function load() {
  loading.value = true
  try {
    const [summaryResponse, listResponse] = await Promise.all([
      financeApi.summary({ date_from: dateFrom.value, date_to: dateTo.value }),
      financeApi.transactions({ page: page.value, page_size: pageSize, date_from: dateFrom.value, date_to: dateTo.value }),
    ])
    summary.value = summaryResponse.data
    transactions.value = listResponse.data.results || []
    count.value = listResponse.data.count ?? transactions.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

watch([dateFrom, dateTo], () => {
  page.value = 1
  load()
})
watch(page, load)

function openCreate() {
  form.value = { type: 'expense', amount: 0, category: '', description: '', occurred_on: todayISO() }
  modalOpen.value = true
}

async function save() {
  if (!form.value.amount || Number(form.value.amount) <= 0 || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    await financeApi.createTransaction({
      type: form.value.type,
      amount: form.value.amount,
      category: form.value.category,
      description: form.value.description,
      occurred_on: form.value.occurred_on,
    })
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function remove(item) {
  if (!window.confirm(t('finance.deleteConfirm'))) return
  try {
    await financeApi.removeTransaction(item.id)
    ui.toast(t('common.deleted'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function closeDay() {
  if (closing.value || !window.confirm(t('finance.closeDayConfirm'))) return
  closing.value = true
  try {
    const { data } = await financeApi.dailyClose()
    ui.toast(
      data.count ? t('finance.closedDays').replace('{count}', data.count) : t('finance.nothingToClose'),
      data.count ? 'success' : 'info',
    )
    if (data.count) load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    closing.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('finance.title')" :subtitle="$t('finance.subtitle')">
      <template #actions>
        <button v-if="canClose" class="btn btn-secondary" type="button" :disabled="closing" @click="closeDay">
          <AppIcon name="check" :size="16" /> {{ $t('finance.closeDay') }}
        </button>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('finance.addTransaction') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <input v-model="dateFrom" type="date" class="input" style="width: auto" :aria-label="$t('reports.dateFrom')" />
      <input v-model="dateTo" type="date" class="input" style="width: auto" :aria-label="$t('reports.dateTo')" />
      <button class="btn btn-ghost btn-sm" type="button" @click="dateFrom = monthStartISO(); dateTo = todayISO()">{{ $t('finance.month') }}</button>
      <button class="btn btn-ghost btn-sm" type="button" @click="dateFrom = todayISO(); dateTo = todayISO()">{{ $t('finance.today') }}</button>
    </div>

    <div v-if="summary" class="grid grid-4">
      <StatCard :label="$t('finance.income')" :value="money(summary.income, currency, ui.lang)" icon="finance" />
      <StatCard :label="$t('finance.expense')" :value="money(summary.expense, currency, ui.lang)" icon="finance" tone="danger" />
      <StatCard :label="$t('finance.net')" :value="money(summary.net, currency, ui.lang)" icon="reports" tone="info" />
      <StatCard :label="$t('finance.ordersPaid')" :value="number(summary.orders_paid, ui.lang)" icon="orders" />
    </div>

    <div class="grid grid-2 mt">
      <section class="card">
        <div class="card-head"><h2 class="card-title">{{ $t('finance.daily') }}</h2></div>
        <div class="card-body">
          <MiniBars :data="chartData" :format="(value) => number(value, ui.lang)" />
        </div>
      </section>
      <section class="card">
        <div class="card-head"><h2 class="card-title">{{ $t('finance.byCategory') }}</h2></div>
        <div class="card-body">
          <div v-if="!summary?.by_category?.length" class="empty-state">{{ $t('common.noData') }}</div>
          <div v-for="row in summary?.by_category" :key="`${row.type}-${row.category}`" class="list-row">
            <span>{{ row.category || $t('finance.other') }}</span>
            <span class="row">
              <span class="badge" :class="row.type === 'income' ? 'is-completed' : 'is-preparing'">{{ $t(`txType.${row.type}`) }}</span>
              <strong>{{ money(row.total, currency, ui.lang) }}</strong>
            </span>
          </div>
        </div>
      </section>
    </div>

    <section class="card mt">
      <div class="card-head"><h2 class="card-title">{{ $t('finance.title') }}</h2></div>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('common.date') }}</th>
              <th>{{ $t('finance.type') }}</th>
              <th>{{ $t('finance.category') }}</th>
              <th>{{ $t('finance.description') }}</th>
              <th class="numeric">{{ $t('finance.amount') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="6" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!transactions.length"><td colspan="6" class="empty-state">{{ $t('finance.empty') }}</td></tr>
            <tr v-for="item in transactions" v-else :key="item.id">
              <td class="muted small">{{ dateTime(item.created_at, ui.lang) }}</td>
              <td>
                <span class="badge" :class="item.type === 'income' ? 'is-completed' : 'is-preparing'">{{ $t(`txType.${item.type}`) }}</span>
              </td>
              <td>{{ item.category || '—' }}</td>
              <td>{{ item.description || '—' }}<div v-if="item.order_number" class="cell-sub">#{{ item.order_number }}</div></td>
              <td class="numeric" :class="item.type === 'income' ? 'success-text' : 'danger-text'">
                {{ item.type === 'income' ? '+' : '−' }}{{ money(item.amount, currency, ui.lang) }}
              </td>
              <td>
                <div class="table-actions">
                  <button v-if="canDelete" class="btn btn-danger btn-sm" type="button" @click="remove(item)">
                    <AppIcon name="trash" :size="14" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pagination">
        <span>{{ $t('common.page') }} {{ page }} {{ $t('common.of') }} {{ pages }}</span>
        <div class="pagination-actions">
          <button class="btn btn-secondary btn-sm" type="button" :disabled="page <= 1" @click="page -= 1">{{ $t('common.back') }}</button>
          <button class="btn btn-secondary btn-sm" type="button" :disabled="page >= pages" @click="page += 1">{{ $t('common.next') }}</button>
        </div>
      </div>
    </section>

    <ModalDialog v-if="modalOpen" :title="$t('finance.addTransaction')" @close="modalOpen = false">
      <div class="form-grid">
        <div class="field">
          <label class="label">{{ $t('finance.type') }}</label>
          <select v-model="form.type" class="select">
            <option value="income">{{ $t('txType.income') }}</option>
            <option value="expense">{{ $t('txType.expense') }}</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('finance.amount') }}</label>
          <input v-model.number="form.amount" type="number" min="0" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('finance.category') }}</label>
          <input v-model="form.category" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('finance.date') }}</label>
          <input v-model="form.occurred_on" type="date" class="input" />
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('finance.description') }}</label>
          <input v-model="form.description" class="input" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
