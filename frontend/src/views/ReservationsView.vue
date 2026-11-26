<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { reservationApi, tableApi } from '@/api'
import { errorKey } from '@/api/http'
import { dateOnly, debounce, todayISO } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const reservations = ref([])
const tables = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 25
const search = ref('')
const statusFilter = ref('active')
const dateFilter = ref('')
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const editing = ref(null)

const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))
const statusOptions = ['pending', 'confirmed', 'seated', 'completed', 'cancelled']

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (search.value.trim()) params.search = search.value.trim()
    if (dateFilter.value) params.date = dateFilter.value
    if (statusFilter.value === 'active') params.status = 'pending,confirmed,seated'
    else if (statusFilter.value) params.status = statusFilter.value
    const { data } = await reservationApi.list(params)
    reservations.value = data.results || data
    count.value = data.count ?? reservations.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

async function loadTables() {
  try {
    const { data } = await tableApi.list()
    tables.value = data.results || data
  } catch (error) {
    /* table assignment stays optional */
  }
}

const searchDebounced = debounce(() => {
  page.value = 1
  load()
}, 350)
watch(search, searchDebounced)
watch([statusFilter, dateFilter], () => {
  page.value = 1
  load()
})
watch(page, load)

function formatDate(value) {
  return value ? dateOnly(`${value}T00:00:00`, ui.lang) : '—'
}

function formatTime(value) {
  return value ? String(value).slice(0, 5) : '—'
}

function openCreate() {
  editing.value = {
    name: '',
    phone: '',
    email: '',
    date: todayISO(),
    time: '18:00',
    guests: 2,
    table: null,
    status: 'pending',
    note: '',
  }
  modalOpen.value = true
}

function openEdit(reservation) {
  editing.value = { ...reservation, time: String(reservation.time || '').slice(0, 5) }
  modalOpen.value = true
}

async function save() {
  if (!editing.value?.name.trim() || editing.value.phone.replace(/\D/g, '').length < 7) {
    return ui.toast(t('errors.validation'), 'error')
  }
  if (saving.value) return
  saving.value = true
  try {
    const payload = {
      name: editing.value.name.trim(),
      phone: editing.value.phone.trim(),
      email: editing.value.email || '',
      date: editing.value.date,
      time: editing.value.time,
      guests: Number(editing.value.guests),
      table: editing.value.table || null,
      status: editing.value.status,
      note: editing.value.note || '',
    }
    if (editing.value.id) await reservationApi.update(editing.value.id, payload)
    else await reservationApi.create(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function setStatus(reservation, status) {
  try {
    await reservationApi.update(reservation.id, { status })
    ui.toast(t('reservations.saved'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

onMounted(() => {
  load()
  loadTables()
})
</script>

<template>
  <div>
    <PageHeader :title="$t('reservations.title')" :subtitle="$t('reservations.subtitle')">
      <template #actions>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('reservations.add') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="16" />
        <input v-model="search" class="input" :placeholder="$t('reservations.searchPlaceholder')" />
      </div>
      <select v-model="statusFilter" class="select" style="width: auto">
        <option value="active">{{ $t('reservations.active') }}</option>
        <option value="">{{ $t('reservations.allStatuses') }}</option>
        <option v-for="status in statusOptions" :key="status" :value="status">{{ $t(`reservationStatus.${status}`) }}</option>
      </select>
      <input v-model="dateFilter" class="input" type="date" style="width: auto" />
      <span class="spacer" />
      <span class="muted small">{{ count }}</span>
    </div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('reservations.date') }}</th>
              <th>{{ $t('reservations.guest') }}</th>
              <th>{{ $t('reservations.guests') }}</th>
              <th>{{ $t('reservations.table') }}</th>
              <th>{{ $t('common.status') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="6" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!reservations.length"><td colspan="6" class="empty-state">{{ $t('reservations.empty') }}</td></tr>
            <tr v-for="reservation in reservations" v-else :key="reservation.id">
              <td>
                <div class="cell-main">{{ formatDate(reservation.date) }}</div>
                <div class="cell-sub">{{ formatTime(reservation.time) }}</div>
              </td>
              <td>
                <div class="cell-main">{{ reservation.name }}</div>
                <div class="cell-sub">{{ reservation.phone }}</div>
              </td>
              <td>{{ reservation.guests }}</td>
              <td>{{ reservation.table_number ? `№${reservation.table_number}` : '—' }}</td>
              <td><StatusBadge :status="reservation.status" group="reservationStatus" /></td>
              <td>
                <div class="table-actions">
                  <button
                    v-if="reservation.status === 'pending'"
                    class="btn btn-secondary btn-sm"
                    type="button"
                    @click="setStatus(reservation, 'confirmed')"
                  >
                    {{ $t('reservations.confirm') }}
                  </button>
                  <button
                    v-if="reservation.status === 'confirmed'"
                    class="btn btn-secondary btn-sm"
                    type="button"
                    @click="setStatus(reservation, 'seated')"
                  >
                    {{ $t('reservations.seat') }}
                  </button>
                  <button
                    v-if="reservation.status === 'seated'"
                    class="btn btn-secondary btn-sm"
                    type="button"
                    @click="setStatus(reservation, 'completed')"
                  >
                    {{ $t('reservations.complete') }}
                  </button>
                  <button
                    v-if="['pending', 'confirmed'].includes(reservation.status)"
                    class="btn btn-danger btn-sm"
                    type="button"
                    @click="setStatus(reservation, 'cancelled')"
                  >
                    {{ $t('common.cancel') }}
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button" @click="openEdit(reservation)">
                    <AppIcon name="edit" :size="14" />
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

    <ModalDialog
      v-if="modalOpen"
      :title="editing?.id ? $t('reservations.editTitle') : $t('reservations.newTitle')"
      @close="modalOpen = false"
    >
      <div v-if="editing" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('reservations.name') }}</label>
          <input v-model="editing.name" class="input" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.phone') }}</label>
          <input v-model="editing.phone" class="input" inputmode="tel" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.email') }}</label>
          <input v-model="editing.email" class="input" type="email" />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.guests') }}</label>
          <input v-model.number="editing.guests" class="input" type="number" min="1" max="30" />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.date') }}</label>
          <input v-model="editing.date" class="input" type="date" />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.time') }}</label>
          <input v-model="editing.time" class="input" type="time" />
        </div>
        <div class="field">
          <label class="label">{{ $t('reservations.table') }}</label>
          <select v-model="editing.table" class="select">
            <option :value="null">{{ $t('reservations.noTable') }}</option>
            <option v-for="table in tables" :key="table.id" :value="table.id">
              №{{ table.number }} · {{ table.seats }} {{ $t('reservations.seats') }}
            </option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('common.status') }}</label>
          <select v-model="editing.status" class="select">
            <option v-for="status in statusOptions" :key="status" :value="status">{{ $t(`reservationStatus.${status}`) }}</option>
          </select>
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('reservations.note') }}</label>
          <textarea v-model="editing.note" class="textarea" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
