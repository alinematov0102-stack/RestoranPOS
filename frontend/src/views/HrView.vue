<script setup>
import { computed, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { hrApi, staffApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const today = new Date().toISOString().slice(0, 10)
const monthStart = new Date(new Date().getFullYear(), new Date().getMonth(), 1).toISOString().slice(0, 10)
const day = ref(today)
const staff = ref([])
const rows = ref([])
const loading = ref(true)
const saving = ref(false)
const shifts = ref([])
const shiftOpen = ref(false)
const shiftForm = ref(null)
const payroll = ref(null)
const payrollLoading = ref(false)
const statuses = ['present', 'late', 'absent', 'leave']

function fmt(value) {
  return new Intl.NumberFormat('uz-UZ', { maximumFractionDigits: 0 }).format(Number(value || 0))
}

function hhmm(value) {
  return value ? String(value).slice(0, 5) : ''
}

async function loadDay() {
  loading.value = true
  try {
    const [staffRes, attRes] = await Promise.all([
      staffApi.list({ is_active: 1 }),
      hrApi.attendance({ date_from: day.value, date_to: day.value }),
    ])
    staff.value = (staffRes.data.results || staffRes.data).filter((user) => user.is_active)
    const existing = new Map()
    for (const item of attRes.data.results || attRes.data) existing.set(item.user, item)
    rows.value = staff.value.map((user) => {
      const record = existing.get(user.id) || {}
      return {
        user: user.id,
        name: user.display_name || user.username,
        status: record.status || 'present',
        check_in: hhmm(record.check_in),
        check_out: hhmm(record.check_out),
        note: record.note || '',
      }
    })
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

async function saveAttendance() {
  if (saving.value) return
  saving.value = true
  try {
    await hrApi.saveAttendance({
      date: day.value,
      rows: rows.value.map((row) => ({
        user: row.user,
        status: row.status,
        check_in: row.check_in || null,
        check_out: row.check_out || null,
        note: row.note,
      })),
    })
    ui.toast(t('hr.saved'), 'success')
    loadPayroll()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function loadShifts() {
  try {
    const { data } = await hrApi.shifts({ date_from: today })
    shifts.value = data.results || data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

function openShift() {
  shiftForm.value = {
    user: staff.value[0]?.id || '',
    date: today,
    start_time: '09:00',
    end_time: '18:00',
    role_note: '',
  }
  shiftOpen.value = true
}

async function saveShift() {
  if (!shiftForm.value?.user) return ui.toast(t('errors.validation'), 'error')
  try {
    await hrApi.createShift({ ...shiftForm.value, is_published: true })
    ui.toast(t('hr.shiftSaved'), 'success')
    shiftOpen.value = false
    loadShifts()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function removeShift(item) {
  try {
    await hrApi.removeShift(item.id)
    loadShifts()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function loadPayroll() {
  payrollLoading.value = true
  try {
    const { data } = await hrApi.payroll({ date_from: monthStart, date_to: today })
    payroll.value = data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    payrollLoading.value = false
  }
}

const totals = computed(() => payroll.value?.totals || { expected: '0', paid: '0', balance: '0' })

onMounted(() => {
  loadDay()
  loadShifts()
  loadPayroll()
})
</script>

<template>
  <div>
    <PageHeader :title="$t('hr.title')" :subtitle="$t('hr.subtitle')">
      <template #actions>
        <button class="btn btn-secondary" type="button" @click="openShift">
          <AppIcon name="plus" :size="16" /> {{ $t('hr.addShift') }}
        </button>
      </template>
    </PageHeader>

    <section class="card" style="margin-bottom: 18px">
      <div class="card-head">
        <h2 class="card-title">{{ $t('hr.staff') }}</h2>
        <div class="row">
          <input v-model="day" type="date" class="input" style="max-width: 170px" @change="loadDay" />
          <button class="btn btn-primary" type="button" :disabled="saving || loading" @click="saveAttendance">
            {{ saving ? $t('common.loading') : $t('hr.saveDay') }}
          </button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('hr.staff') }}</th>
              <th>{{ $t('hr.status') }}</th>
              <th>{{ $t('hr.checkIn') }}</th>
              <th>{{ $t('hr.checkOut') }}</th>
              <th>{{ $t('hr.note') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="5" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!rows.length"><td colspan="5" class="empty-state">{{ $t('hr.empty') }}</td></tr>
            <tr v-for="row in rows" v-else :key="row.user">
              <td class="cell-main">{{ row.name }}</td>
              <td>
                <select v-model="row.status" class="select" style="max-width: 150px">
                  <option v-for="status in statuses" :key="status" :value="status">{{ $t(`hr.${status}`) }}</option>
                </select>
              </td>
              <td><input v-model="row.check_in" type="time" class="input" style="max-width: 130px" /></td>
              <td><input v-model="row.check_out" type="time" class="input" style="max-width: 130px" /></td>
              <td><input v-model="row.note" class="input" maxlength="255" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="grid grid-2">
      <section class="card">
        <div class="card-head"><h2 class="card-title">{{ $t('hr.shifts') }}</h2></div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('hr.staff') }}</th>
                <th>{{ $t('hr.date') }}</th>
                <th>{{ $t('hr.startTime') }} — {{ $t('hr.endTime') }}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              <tr v-if="!shifts.length"><td colspan="4" class="empty-state">{{ $t('hr.empty') }}</td></tr>
              <tr v-for="item in shifts" v-else :key="item.id">
                <td class="cell-main">{{ item.user_name }}</td>
                <td>{{ item.date }}</td>
                <td>{{ hhmm(item.start_time) }} — {{ hhmm(item.end_time) }}</td>
                <td>
                  <button class="btn btn-secondary btn-sm" type="button" @click="removeShift(item)">
                    <AppIcon name="trash" :size="14" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="card-head">
          <h2 class="card-title">{{ $t('hr.payroll') }}</h2>
          <span class="badge">{{ payroll?.date_from }} — {{ payroll?.date_to }}</span>
        </div>
        <div class="table-wrap">
          <table class="data">
            <thead>
              <tr>
                <th>{{ $t('hr.staff') }}</th>
                <th>{{ $t('hr.presentDays') }}</th>
                <th>{{ $t('hr.expected') }}</th>
                <th>{{ $t('hr.paid') }}</th>
                <th>{{ $t('hr.balance') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="payrollLoading"><td colspan="5" class="empty-state">{{ $t('common.loading') }}</td></tr>
              <tr v-else-if="!payroll?.rows?.length"><td colspan="5" class="empty-state">{{ $t('hr.empty') }}</td></tr>
              <tr v-for="item in payroll?.rows || []" v-else :key="item.id">
                <td>
                  <div class="cell-main">{{ item.name }}</div>
                  <div class="cell-sub">{{ $t(`roles.${item.role}`) }}</div>
                </td>
                <td>{{ item.present_days }}</td>
                <td>{{ fmt(item.expected) }}</td>
                <td>{{ fmt(item.paid) }}</td>
                <td><strong>{{ fmt(item.balance) }}</strong></td>
              </tr>
            </tbody>
            <tfoot v-if="payroll?.rows?.length">
              <tr>
                <th colspan="2">{{ $t('common.total') }}</th>
                <th>{{ fmt(totals.expected) }}</th>
                <th>{{ fmt(totals.paid) }}</th>
                <th>{{ fmt(totals.balance) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>
    </div>
    <p class="hint mt-sm">{{ $t('hr.attendanceHint') }}</p>

    <ModalDialog v-if="shiftOpen" :title="$t('hr.addShift')" size="sm" @close="shiftOpen = false">
      <div v-if="shiftForm" class="form-grid">
        <div class="field span-2">
          <label class="label">{{ $t('hr.staff') }}</label>
          <select v-model="shiftForm.user" class="select">
            <option v-for="user in staff" :key="user.id" :value="user.id">{{ user.display_name }}</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('hr.date') }}</label>
          <input v-model="shiftForm.date" type="date" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('hr.startTime') }}</label>
          <input v-model="shiftForm.start_time" type="time" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('hr.endTime') }}</label>
          <input v-model="shiftForm.end_time" type="time" class="input" />
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('hr.note') }}</label>
          <input v-model="shiftForm.role_note" class="input" maxlength="255" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="shiftOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" @click="saveShift">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
