<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { useRealtimeStore } from '@/stores/realtime'
import { tableApi } from '@/api'
import { errorKey } from '@/api/http'
import { money } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const realtime = useRealtimeStore()
const t = (key) => i18n.global.t(key)

const tables = ref([])
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const editing = ref(null)
const canWrite = computed(() => ['admin', 'manager'].includes(auth.role))
const currency = computed(() => auth.settings.currency || 'UZS')

async function load() {
  try {
    const { data } = await tableApi.list()
    tables.value = data.results || data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = { number: String(tables.value.length + 1), seats: 4, zone: '', status: 'free' }
  modalOpen.value = true
}

function openEdit(table) {
  editing.value = { ...table }
  modalOpen.value = true
}

async function save() {
  if (!editing.value?.number || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    const payload = {
      number: String(editing.value.number).trim(),
      seats: editing.value.seats,
      zone: editing.value.zone,
    }
    if (editing.value.id) await tableApi.update(editing.value.id, payload)
    else await tableApi.create(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function setStatus(table, status) {
  try {
    await tableApi.setStatus(table.id, status)
    table.status = status
    ui.toast(t('common.saved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function remove(table) {
  if (!window.confirm(t('tables.deleteConfirm'))) return
  try {
    await tableApi.remove(table.id)
    ui.toast(t('common.deleted'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

function qrLink(table) {
  return `${window.location.origin}/menu/${table.qr_token}`
}

async function copyQr(table) {
  try {
    await navigator.clipboard.writeText(qrLink(table))
    ui.toast(t('settings.copied'), 'success')
  } catch (error) {
    ui.toast(t('errors.generic'), 'error')
  }
}

watch(
  () => realtime.ordersRevision,
  () => load(),
)

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('tables.title')" :subtitle="$t('tables.subtitle')">
      <template #actions>
        <button v-if="canWrite" class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('tables.add') }}
        </button>
      </template>
    </PageHeader>

    <div v-if="loading" class="empty-state card">{{ $t('common.loading') }}</div>
    <div v-else-if="!tables.length" class="empty-state card">{{ $t('tables.empty') }}</div>
    <div v-else class="table-cards">
      <article v-for="table in tables" :key="table.id" class="table-card" :class="`is-${table.status}`">
        <div class="between">
          <span class="table-number">№{{ table.number }}</span>
          <StatusBadge :status="table.status" group="tableStatus" />
        </div>
        <div class="table-meta">{{ table.seats }} · {{ table.zone || '—' }}</div>
        <div v-if="table.active_order" class="cell-sub">
          <strong>#{{ table.active_order.number }}</strong> · {{ money(table.active_order.total, currency, ui.lang) }}
        </div>
        <div v-else class="table-meta">{{ $t('tables.noActiveOrder') }}</div>
        <div class="table-actions-row">
          <button v-if="table.status === 'occupied' && canWrite" class="btn btn-secondary btn-sm" type="button" @click="setStatus(table, 'free')">
            {{ $t('tables.setFree') }}
          </button>
          <button v-if="table.status === 'free' && canWrite" class="btn btn-secondary btn-sm" type="button" @click="setStatus(table, 'reserved')">
            {{ $t('tables.setReserved') }}
          </button>
          <a class="btn btn-ghost btn-sm" :href="qrLink(table)" target="_blank" rel="noopener">
            <AppIcon name="tables" :size="14" /> QR
          </a>
          <button class="btn btn-ghost btn-sm" type="button" @click="copyQr(table)">
            {{ $t('settings.copyLink') }}
          </button>
          <button v-if="canWrite" class="btn btn-secondary btn-sm" type="button" @click="openEdit(table)">
            <AppIcon name="edit" :size="14" />
          </button>
          <button v-if="auth.role === 'admin'" class="btn btn-danger btn-sm" type="button" @click="remove(table)">
            <AppIcon name="trash" :size="14" />
          </button>
        </div>
      </article>
    </div>
    <p class="hint mt-sm">{{ $t('tables.qrHint') }}</p>

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('tables.edit') : $t('tables.add')" size="sm" @close="modalOpen = false">
      <div v-if="editing" class="grid" style="gap: 12px">
        <div class="field">
          <label class="label">{{ $t('tables.number') }}</label>
          <input v-model="editing.number" class="input" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('tables.seats') }}</label>
          <input v-model.number="editing.seats" type="number" min="1" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tables.zone') }}</label>
          <input v-model="editing.zone" class="input" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
