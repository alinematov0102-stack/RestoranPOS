<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { customerApi, orderApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, dateTime, debounce } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const customers = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 25
const search = ref('')
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const editing = ref(null)
const historyOpen = ref(false)
const history = ref([])
const historyCustomer = ref(null)
const historyLoading = ref(false)

const currency = computed(() => auth.settings.currency || 'UZS')
const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))
const canDelete = computed(() => ['admin', 'manager'].includes(auth.role))

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (search.value.trim()) params.search = search.value.trim()
    const { data } = await customerApi.list(params)
    customers.value = data.results || []
    count.value = data.count ?? customers.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

const searchDebounced = debounce(() => {
  page.value = 1
  load()
}, 350)
watch(search, searchDebounced)
watch(page, load)

function openCreate() {
  editing.value = { name: '', phone: '', email: '', notes: '' }
  modalOpen.value = true
}

function openEdit(customer) {
  editing.value = { ...customer }
  modalOpen.value = true
}

async function save() {
  if (!editing.value?.name.trim() || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    const payload = {
      name: editing.value.name.trim(),
      phone: editing.value.phone || '',
      email: editing.value.email || '',
      notes: editing.value.notes || '',
    }
    if (editing.value.id) await customerApi.update(editing.value.id, payload)
    else await customerApi.create(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function remove(customer) {
  if (!window.confirm(t('customers.deleteConfirm'))) return
  try {
    await customerApi.remove(customer.id)
    ui.toast(t('common.deleted'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function openHistory(customer) {
  historyCustomer.value = customer
  historyOpen.value = true
  historyLoading.value = true
  try {
    const { data } = await orderApi.list({ customer: customer.id, page_size: 50 })
    history.value = data.results || []
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    historyLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('customers.title')" :subtitle="$t('customers.subtitle')">
      <template #actions>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('customers.add') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="16" />
        <input v-model="search" class="input" :placeholder="$t('customers.searchPlaceholder')" />
      </div>
      <span class="spacer" />
      <span class="muted small">{{ count }}</span>
    </div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('customers.name') }}</th>
              <th>{{ $t('customers.phone') }}</th>
              <th>{{ $t('customers.ordersCount') }}</th>
              <th class="numeric">{{ $t('customers.spent') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="5" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!customers.length"><td colspan="5" class="empty-state">{{ $t('customers.empty') }}</td></tr>
            <tr v-for="customer in customers" v-else :key="customer.id">
              <td>
                <div class="cell-main">{{ customer.name }}</div>
                <div v-if="customer.email" class="cell-sub">{{ customer.email }}</div>
              </td>
              <td>{{ customer.phone || '—' }}</td>
              <td>{{ customer.orders_count || customer.visits }}</td>
              <td class="numeric">{{ money(customer.total_spent, currency, ui.lang) }}</td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="openHistory(customer)">
                    {{ $t('customers.history') }}
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button" @click="openEdit(customer)">
                    <AppIcon name="edit" :size="14" />
                  </button>
                  <button v-if="canDelete" class="btn btn-danger btn-sm" type="button" @click="remove(customer)">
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

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('customers.edit') : $t('customers.add')" @close="modalOpen = false">
      <div v-if="editing" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('customers.name') }}</label>
          <input v-model="editing.name" class="input" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('customers.phone') }}</label>
          <input v-model="editing.phone" class="input" inputmode="tel" />
        </div>
        <div class="field">
          <label class="label">{{ $t('customers.email') }}</label>
          <input v-model="editing.email" type="email" class="input" />
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('customers.notes') }}</label>
          <textarea v-model="editing.notes" class="textarea" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="historyOpen" :title="$t('customers.history')" size="lg" @close="historyOpen = false">
      <div class="muted small" style="margin-bottom: 10px">{{ historyCustomer?.name }} · {{ historyCustomer?.phone }}</div>
      <div v-if="historyLoading" class="empty-state">{{ $t('common.loading') }}</div>
      <div v-else-if="!history.length" class="empty-state">{{ $t('customers.noOrders') }}</div>
      <div v-else class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('orders.order') }}</th>
              <th>{{ $t('common.date') }}</th>
              <th>{{ $t('common.status') }}</th>
              <th class="numeric">{{ $t('orders.total') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="order in history" :key="order.id">
              <td>#{{ order.number }}</td>
              <td class="muted small">{{ dateTime(order.created_at, ui.lang) }}</td>
              <td><StatusBadge :status="order.status" /></td>
              <td class="numeric">{{ money(order.total, currency, ui.lang) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </ModalDialog>
  </div>
</template>
