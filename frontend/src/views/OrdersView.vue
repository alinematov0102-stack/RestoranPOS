<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { useRealtimeStore } from '@/stores/realtime'
import { orderApi } from '@/api'
import { errorKey } from '@/api/http'
import { autoPrint, markPrinted } from '@/utils/print'
import { money, dateTime, todayISO, debounce } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const realtime = useRealtimeStore()
const t = (key) => i18n.global.t(key)

const orders = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 25
const status = ref('')
const orderType = ref('')
const search = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const loading = ref(true)
const selected = ref(null)
const detailOpen = ref(false)
const detailLoading = ref(false)
const actionBusy = ref(false)
const payOpen = ref(false)
const payMethod = ref('cash')
const received = ref(0)
const completeOrder = ref(true)
const cancelOpen = ref(false)
const cancelReason = ref('')
const refundOpen = ref(false)
const refundReason = ref('')

const currency = computed(() => auth.settings.currency || 'UZS')
const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))
const canPay = computed(() => auth.hasModule('finance'))
const canManage = computed(() => ['admin', 'manager'].includes(auth.role))
const statuses = ['new', 'accepted', 'preparing', 'ready', 'delivering', 'completed', 'cancelled']
const change = computed(() => Math.max(0, Number(received.value || 0) - Number(selected.value?.total || 0)))
// Customer orders (QR menu, website, mobile app) print a receipt automatically;
// staff-created POS orders print only when the cashier asks for it.
const CUSTOMER_SOURCES = ['qr', 'web', 'mobile']
let receiptsPrimed = false

async function printCustomerReceipts() {
  const fresh = orders.value.filter((order) => CUSTOMER_SOURCES.includes(order.source))
  if (!receiptsPrimed) {
    fresh.forEach((order) => markPrinted('receipt', order.id))
    receiptsPrimed = true
    return
  }
  for (const order of fresh) {
    await autoPrint('receipt', order.id, () => orderApi.receiptBlob(order.id, ui.lang))
  }
}

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (status.value) params.status = status.value
    if (orderType.value) params.type = orderType.value
    if (search.value.trim()) params.search = search.value.trim()
    if (dateFrom.value) params.date_from = dateFrom.value
    if (dateTo.value) params.date_to = dateTo.value
    const { data } = await orderApi.list(params)
    orders.value = data.results || []
    count.value = data.count ?? orders.value.length
    await printCustomerReceipts()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

const loadDebounced = debounce(() => {
  page.value = 1
  load()
}, 350)

watch([status, orderType, dateFrom, dateTo], () => {
  page.value = 1
  load()
})
watch(search, loadDebounced)
watch(page, load)

async function openDetail(order) {
  detailOpen.value = true
  detailLoading.value = true
  selected.value = order
  try {
    const { data } = await orderApi.get(order.id)
    selected.value = data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    detailLoading.value = false
  }
}

async function refreshSelected() {
  if (!selected.value) return
  try {
    const { data } = await orderApi.get(selected.value.id)
    selected.value = data
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function changeStatus(nextStatus) {
  if (!selected.value || actionBusy.value) return
  actionBusy.value = true
  try {
    await orderApi.setStatus(selected.value.id, nextStatus)
    ui.toast(t('common.saved'), 'success')
    await refreshSelected()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    actionBusy.value = false
  }
}

function openPay() {
  if (!selected.value) return
  payMethod.value = 'cash'
  received.value = Number(selected.value.total)
  completeOrder.value = true
  payOpen.value = true
}

async function submitPay() {
  if (!selected.value || actionBusy.value) return
  actionBusy.value = true
  try {
    const { data } = await orderApi.pay(selected.value.id, {
      method: payMethod.value,
      received: payMethod.value === 'cash' ? Number(received.value || 0) : Number(selected.value.total),
      complete: completeOrder.value,
    })
    selected.value = data
    payOpen.value = false
    ui.toast(t('pos.paymentDone'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    actionBusy.value = false
  }
}

function openCancel() {
  cancelReason.value = ''
  cancelOpen.value = true
}

async function submitCancel() {
  if (!selected.value || !cancelReason.value.trim() || actionBusy.value) return
  actionBusy.value = true
  try {
    await orderApi.cancel(selected.value.id, cancelReason.value.trim())
    cancelOpen.value = false
    ui.toast(t('common.saved'), 'success')
    await refreshSelected()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    actionBusy.value = false
  }
}

function openRefund() {
  refundReason.value = ''
  refundOpen.value = true
}

async function submitRefund() {
  if (!selected.value || actionBusy.value) return
  actionBusy.value = true
  try {
    await orderApi.refund(selected.value.id, refundReason.value.trim() || t('orders.refund'))
    refundOpen.value = false
    ui.toast(t('common.saved'), 'success')
    await refreshSelected()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    actionBusy.value = false
  }
}

async function printReceipt() {
  if (!selected.value) return
  const win = window.open('', '_blank')
  try {
    const { data } = await orderApi.receiptBlob(selected.value.id, ui.lang)
    const url = URL.createObjectURL(data)
    if (win) win.location.href = url
    else window.location.href = url
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (error) {
    if (win) win.close()
    ui.toast(t(errorKey(error)), 'error')
  }
}

const timeline = computed(() => {
  if (!selected.value) return []
  const entries = [{ label: t('status.new'), at: selected.value.created_at }]
  if (selected.value.accepted_at) entries.push({ label: t('status.accepted'), at: selected.value.accepted_at })
  if (selected.value.ready_at) entries.push({ label: t('status.ready'), at: selected.value.ready_at })
  if (selected.value.completed_at) entries.push({ label: t('status.completed'), at: selected.value.completed_at })
  if (selected.value.status === 'cancelled') entries.push({ label: t('status.cancelled'), at: selected.value.updated_at })
  return entries
})

let timer = null
watch(
  () => realtime.ordersRevision,
  () => {
    clearTimeout(timer)
    timer = setTimeout(() => {
      load()
      if (detailOpen.value && selected.value) orderApi.get(selected.value.id).then(({ data }) => (selected.value = data)).catch(() => {})
    }, 600)
  },
)

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('orders.title')" :subtitle="$t('orders.subtitle')">
      <template #actions>
        <button class="btn btn-secondary" type="button" @click="load">
          <AppIcon name="refresh" :size="16" /> {{ $t('common.refresh') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="16" />
        <input v-model="search" class="input" :placeholder="$t('orders.searchPlaceholder')" />
      </div>
      <select v-model="orderType" class="select" style="width: auto">
        <option value="">{{ $t('orders.filterType') }}: {{ $t('common.all') }}</option>
        <option value="dine_in">{{ $t('orderType.dine_in') }}</option>
        <option value="takeaway">{{ $t('orderType.takeaway') }}</option>
        <option value="delivery">{{ $t('orderType.delivery') }}</option>
      </select>
      <input v-model="dateFrom" type="date" class="input" style="width: auto" :aria-label="$t('reports.dateFrom')" />
      <input v-model="dateTo" type="date" class="input" style="width: auto" :aria-label="$t('reports.dateTo')" />
      <button class="btn btn-ghost btn-sm" type="button" @click="dateFrom = todayISO(); dateTo = todayISO()">
        {{ $t('common.today') }}
      </button>
      <span class="spacer" />
      <span class="muted small">{{ count }} {{ $t('orders.order') }}</span>
    </div>

    <div class="chips" style="margin-bottom: 12px">
      <button type="button" class="chip" :class="{ 'is-active': status === '' }" @click="status = ''">{{ $t('common.all') }}</button>
      <button
        v-for="item in statuses"
        :key="item"
        type="button"
        class="chip"
        :class="{ 'is-active': status === item }"
        @click="status = item"
      >
        {{ $t(`status.${item}`) }}
      </button>
    </div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('orders.order') }}</th>
              <th>{{ $t('orders.table') }}</th>
              <th>{{ $t('orders.customer') }}</th>
              <th>{{ $t('orders.items') }}</th>
              <th class="numeric">{{ $t('orders.total') }}</th>
              <th>{{ $t('common.status') }}</th>
              <th>{{ $t('orders.payment') }}</th>
              <th>{{ $t('orders.created') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="9" class="empty-state">{{ $t('common.loading') }}</td>
            </tr>
            <tr v-else-if="!orders.length">
              <td colspan="9" class="empty-state">{{ $t('orders.empty') }}</td>
            </tr>
            <tr v-for="order in orders" v-else :key="order.id">
              <td><span class="cell-main">#{{ order.number }}</span><div class="cell-sub">{{ $t(`orderType.${order.type}`) }}</div></td>
              <td>{{ order.table_number || '—' }}</td>
              <td>{{ order.customer_label || '—' }}</td>
              <td>{{ order.items_count }}</td>
              <td class="numeric">{{ money(order.total, currency, ui.lang) }}</td>
              <td><StatusBadge :status="order.status" /></td>
              <td><StatusBadge :status="order.payment_status" group="paymentStatus" /></td>
              <td class="muted small">{{ dateTime(order.created_at, ui.lang) }}</td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="openDetail(order)">
                    {{ $t('common.details') }}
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

    <ModalDialog v-if="detailOpen" size="lg" @close="detailOpen = false">
      <template #header>
        <div>
          <h2 class="modal-title">#{{ selected?.number }}</h2>
          <div class="muted small">{{ selected ? dateTime(selected.created_at, ui.lang) : '' }}</div>
        </div>
      </template>
      <div v-if="detailLoading" class="empty-state">{{ $t('common.loading') }}</div>
      <div v-else-if="selected" class="grid grid-2">
        <div>
          <div class="card">
            <div class="card-head"><h3 class="card-title">{{ $t('orders.items') }}</h3></div>
            <div class="table-wrap">
              <table class="data">
                <thead><tr><th>{{ $t('common.name') }}</th><th>#</th><th class="numeric">{{ $t('common.total') }}</th></tr></thead>
                <tbody>
                  <tr v-for="item in selected.items" :key="item.id">
                    <td>{{ item.name }}<div v-if="item.note" class="cell-sub">{{ item.note }}</div></td>
                    <td>{{ item.quantity }}</td>
                    <td class="numeric">{{ money(item.line_total, currency, ui.lang) }}</td>
                  </tr>
                  <tr v-if="!selected.items.length"><td colspan="3" class="empty-state">{{ $t('orders.emptyItems') }}</td></tr>
                </tbody>
              </table>
            </div>
            <div class="card-body">
              <div class="detail-list">
                <div class="detail-row"><span>{{ $t('common.subtotal') }}</span><span>{{ money(selected.subtotal, currency, ui.lang) }}</span></div>
                <div v-if="Number(selected.discount_amount)" class="detail-row"><span>{{ $t('pos.discount') }}</span><span>-{{ money(selected.discount_amount, currency, ui.lang) }}</span></div>
                <div v-if="Number(selected.service_fee)" class="detail-row"><span>{{ $t('pos.serviceFee') }}</span><span>{{ money(selected.service_fee, currency, ui.lang) }}</span></div>
                <div v-if="Number(selected.delivery_fee)" class="detail-row"><span>{{ $t('pos.deliveryFee') }}</span><span>{{ money(selected.delivery_fee, currency, ui.lang) }}</span></div>
                <div class="detail-row"><span class="strong">{{ $t('common.total') }}</span><strong>{{ money(selected.total, currency, ui.lang) }}</strong></div>
                <div class="detail-row"><span>{{ $t('orders.paid') }}</span><span>{{ money(selected.paid_amount, currency, ui.lang) }}</span></div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><h3 class="card-title">{{ $t('orders.payments') }}</h3></div>
            <div class="card-body">
              <div v-if="!selected.payments.length" class="muted small">{{ $t('orders.noPayments') }}</div>
              <div v-for="payment in selected.payments" :key="payment.id" class="list-row">
                <div>
                  <div class="cell-main">{{ $t(`paymentMethod.${payment.method}`) }}</div>
                  <div class="cell-sub">{{ dateTime(payment.created_at, ui.lang) }} · {{ payment.created_by_name }}</div>
                </div>
                <span class="strong">{{ money(payment.amount, currency, ui.lang) }}</span>
              </div>
            </div>
          </div>
        </div>

        <div>
          <div class="card">
            <div class="card-head"><h3 class="card-title">{{ $t('orders.detailsTitle') }}</h3></div>
            <div class="card-body">
              <div class="detail-list">
                <div class="detail-row"><span>{{ $t('common.status') }}</span><StatusBadge :status="selected.status" /></div>
                <div class="detail-row"><span>{{ $t('orders.payment') }}</span><StatusBadge :status="selected.payment_status" group="paymentStatus" /></div>
                <div class="detail-row"><span>{{ $t('orders.filterType') }}</span><span>{{ $t(`orderType.${selected.type}`) }}</span></div>
                <div class="detail-row"><span>{{ $t('orders.table') }}</span><span>{{ selected.table_number || '—' }}</span></div>
                <div class="detail-row"><span>{{ $t('orders.customer') }}</span><span>{{ selected.customer_label || '—' }}</span></div>
                <div class="detail-row"><span>{{ $t('common.phone') }}</span><span>{{ selected.phone || '—' }}</span></div>
                <div v-if="selected.address" class="detail-row"><span>{{ $t('common.address') }}</span><span>{{ selected.address }}</span></div>
                <div class="detail-row"><span>{{ $t('orders.waiter') }}</span><span>{{ selected.waiter_name || '—' }}</span></div>
                <div class="detail-row"><span>{{ $t('orders.cashier') }}</span><span>{{ selected.cashier_name || '—' }}</span></div>
                <div v-if="selected.note" class="detail-row"><span>{{ $t('common.notes') }}</span><span>{{ selected.note }}</span></div>
                <div v-if="selected.cancel_reason" class="detail-row"><span>{{ $t('orders.cancelReason') }}</span><span class="danger-text">{{ selected.cancel_reason }}</span></div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><h3 class="card-title">{{ $t('orders.timeline') }}</h3></div>
            <div class="card-body">
              <div class="timeline">
                <div v-for="(entry, index) in timeline" :key="index" class="timeline-item">
                  <span class="timeline-dot" />
                  <div class="timeline-body">
                    <strong>{{ entry.label }}</strong>
                    <small>{{ dateTime(entry.at, ui.lang) }}</small>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="row wrap" style="width: 100%; justify-content: flex-end">
          <button class="btn btn-ghost" type="button" @click="printReceipt">
            <AppIcon name="print" :size="16" /> {{ $t('orders.receipt') }}
          </button>
          <button
            v-if="selected?.status === 'new'"
            class="btn btn-secondary"
            type="button"
            :disabled="actionBusy"
            @click="changeStatus('accepted')"
          >
            {{ $t('orders.accept') }}
          </button>
          <button
            v-if="['accepted', 'new'].includes(selected?.status) && ['admin', 'manager', 'kitchen'].includes(auth.role)"
            class="btn btn-secondary"
            type="button"
            :disabled="actionBusy"
            @click="changeStatus('preparing')"
          >
            {{ $t('orders.startPreparing') }}
          </button>
          <button
            v-if="['accepted', 'preparing'].includes(selected?.status) && ['admin', 'manager', 'kitchen'].includes(auth.role)"
            class="btn btn-secondary"
            type="button"
            :disabled="actionBusy"
            @click="changeStatus('ready')"
          >
            {{ $t('orders.markReady') }}
          </button>
          <button
            v-if="selected?.status === 'ready' && selected?.type === 'delivery'"
            class="btn btn-secondary"
            type="button"
            :disabled="actionBusy"
            @click="changeStatus('delivering')"
          >
            {{ $t('orders.deliver') }}
          </button>
          <button
            v-if="['ready', 'delivering'].includes(selected?.status)"
            class="btn btn-secondary"
            type="button"
            :disabled="actionBusy"
            @click="changeStatus('completed')"
          >
            {{ $t('orders.complete') }}
          </button>
          <button
            v-if="canPay && selected?.payment_status === 'unpaid' && selected?.status !== 'cancelled'"
            class="btn btn-primary"
            type="button"
            @click="openPay"
          >
            {{ $t('orders.payNow') }}
          </button>
          <button v-if="canManage && selected?.payment_status === 'paid'" class="btn btn-secondary" type="button" @click="openRefund">
            {{ $t('orders.refund') }}
          </button>
          <button
            v-if="['new', 'accepted'].includes(selected?.status) && selected?.payment_status !== 'paid'"
            class="btn btn-danger"
            type="button"
            @click="openCancel"
          >
            {{ $t('orders.cancelOrder') }}
          </button>
        </div>
      </template>
    </ModalDialog>

    <ModalDialog v-if="payOpen" :title="$t('pos.payTitle')" size="sm" @close="payOpen = false">
      <div class="pay-summary">
        <div class="detail-row"><span>{{ $t('orders.order') }}</span><span>#{{ selected?.number }}</span></div>
        <div class="detail-row"><span>{{ $t('common.total') }}</span><span>{{ money(selected?.total || 0, currency, ui.lang) }}</span></div>
      </div>
      <div class="pay-methods">
        <button type="button" class="pay-method" :class="{ 'is-active': payMethod === 'cash' }" @click="payMethod = 'cash'">{{ $t('paymentMethod.cash') }}</button>
        <button type="button" class="pay-method" :class="{ 'is-active': payMethod === 'card' }" @click="payMethod = 'card'">{{ $t('paymentMethod.card') }}</button>
      </div>
      <div v-if="payMethod === 'cash'" class="field mt">
        <label class="label">{{ $t('pos.received') }}</label>
        <input v-model.number="received" type="number" min="0" class="input" />
        <div class="change-line"><span>{{ $t('pos.change') }}</span><strong>{{ money(change, currency, ui.lang) }}</strong></div>
      </div>
      <label class="switch mt"><input v-model="completeOrder" type="checkbox" /> {{ $t('pos.completeOrder') }}</label>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="payOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="actionBusy" @click="submitPay">{{ $t('pos.pay') }}</button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="cancelOpen" :title="$t('orders.cancelOrder')" size="sm" @close="cancelOpen = false">
      <div class="field">
        <label class="label">{{ $t('orders.cancelReason') }}</label>
        <textarea v-model="cancelReason" class="textarea" required />
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="cancelOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-danger" type="button" :disabled="actionBusy || !cancelReason.trim()" @click="submitCancel">
          {{ $t('common.confirm') }}
        </button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="refundOpen" :title="$t('orders.refund')" size="sm" @close="refundOpen = false">
      <div class="field">
        <label class="label">{{ $t('orders.refundReason') }}</label>
        <textarea v-model="refundReason" class="textarea" />
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="refundOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-danger" type="button" :disabled="actionBusy" @click="submitRefund">{{ $t('common.confirm') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
