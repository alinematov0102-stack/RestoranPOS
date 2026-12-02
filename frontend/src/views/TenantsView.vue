<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { tenantApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import PasswordField from '@/components/PasswordField.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const restaurants = ref([])
const plans = ref([])
const planDrafts = ref([])
const planSaving = ref(null)
const loading = ref(true)
const isPlatform = computed(() => Boolean(auth.user?.is_superuser))
const formOpen = ref(false)
const editingId = ref(null)
const renewOpen = ref(false)
const form = ref(null)
const renew = ref(null)
const saving = ref(false)
const formErrors = ref({})

function fieldMessages(error) {
  const fields = error?.response?.data?.fields
  if (!fields || typeof fields !== 'object') return {}
  return Object.fromEntries(
    Object.entries(fields).map(([key, value]) => [key, Array.isArray(value) ? String(value[0]) : String(value)]),
  )
}

async function load() {
  loading.value = true
  try {
    const [listRes, planRes] = await Promise.all([tenantApi.list(), tenantApi.plans()])
    restaurants.value = listRes.data.results || listRes.data
    plans.value = planRes.data.results || planRes.data
    planDrafts.value = plans.value.map((plan) => ({
      id: plan.id,
      name: plan.name,
      price_monthly: Number(plan.price_monthly),
      trial_days: plan.trial_days ?? 14,
    }))
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function blankForm() {
  return {
    name: '',
    slug: '',
    owner_name: '',
    phone: '',
    email: '',
    address: '',
    admin_username: '',
    admin_password: '',
  }
}

function openCreate() {
  formErrors.value = {}
  editingId.value = null
  form.value = blankForm()
  formOpen.value = true
}

function openEdit(restaurant) {
  formErrors.value = {}
  editingId.value = restaurant.id
  form.value = {
    ...blankForm(),
    name: restaurant.name || '',
    slug: restaurant.slug || '',
    owner_name: restaurant.owner_name || '',
    phone: restaurant.phone || '',
    email: restaurant.email || '',
    address: restaurant.address || '',
  }
  formOpen.value = true
}

function normalizeSlug(value) {
  return (value || '')
    .trim()
    .toLowerCase()
    .replace(/[\s_]+/g, '-')
    .replace(/[^a-z0-9-]/g, '')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
}

async function submitForm() {
  if (saving.value) return
  formErrors.value = {}
  const name = (form.value?.name || '').trim()
  if (!name) {
    formErrors.value = { name: t('errors.validation') }
    return ui.toast(t('errors.validation'), 'error')
  }
  const payload = {
    name,
    slug: normalizeSlug(form.value.slug),
    owner_name: (form.value.owner_name || '').trim(),
    phone: (form.value.phone || '').trim(),
    email: (form.value.email || '').trim(),
    address: (form.value.address || '').trim(),
  }
  if (!editingId.value) {
    const adminUsername = (form.value.admin_username || '').trim()
    const adminPassword = form.value.admin_password || ''
    if (Boolean(adminUsername) !== Boolean(adminPassword)) {
      formErrors.value = { [adminUsername ? 'admin_password' : 'admin_username']: t('tenants.adminPair') }
      return ui.toast(t('tenants.adminPair'), 'error')
    }
    payload.admin_username = adminUsername
    payload.admin_password = adminPassword
  }
  saving.value = true
  try {
    if (editingId.value) {
      await tenantApi.update(editingId.value, payload)
      ui.toast(t('tenants.updated'), 'success')
    } else {
      await tenantApi.create(payload)
      ui.toast(t('tenants.created'), 'success')
    }
    formOpen.value = false
    load()
  } catch (error) {
    formErrors.value = fieldMessages(error)
    const message = Object.values(formErrors.value).find(Boolean)
    ui.toast(message || t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

function openRenew(restaurant) {
  renew.value = {
    id: restaurant.id,
    plan: restaurant.subscription?.plan?.id || plans.value[0]?.id || '',
    months: 1,
    mode: 'extend',
    hasSubscription: Boolean(restaurant.subscription),
  }
  renewOpen.value = true
}

async function saveRenew() {
  if (!renew.value?.plan) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    await tenantApi.renew(renew.value.id, {
      plan: renew.value.plan,
      months: renew.value.months,
      mode: renew.value.mode,
    })
    ui.toast(t(renew.value.mode === 'set' ? 'tenants.durationUpdated' : 'common.saved'), 'success')
    renewOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function removeSubscription() {
  if (!window.confirm(t('tenants.deleteSubscriptionConfirm'))) return
  saving.value = true
  try {
    await tenantApi.deleteSubscription(renew.value.id)
    ui.toast(t('tenants.subscriptionDeleted'), 'success')
    renewOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function savePlan(plan) {
  planSaving.value = plan.id
  try {
    await tenantApi.updatePlan(plan.id, {
      price_monthly: plan.price_monthly,
      trial_days: plan.trial_days,
    })
    ui.toast(t('plans.saved'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    planSaving.value = null
  }
}

async function toggle(restaurant) {
  try {
    await tenantApi.toggle(restaurant.id)
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function rotateLicense(restaurant) {
  try {
    const { data } = await tenantApi.rotateLicense(restaurant.id)
    ui.toast(data.license_key, 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('tenants.title')" :subtitle="$t('tenants.subtitle')">
      <template v-if="isPlatform" #actions>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('tenants.add') }}
        </button>
      </template>
    </PageHeader>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('tenants.name') }}</th>
              <th>{{ $t('tenants.plan') }}</th>
              <th>{{ $t('tenants.status') }}</th>
              <th>{{ $t('tenants.staff') }}</th>
              <th>{{ $t('tenants.products') }}</th>
              <th>{{ $t('tenants.tables') }}</th>
              <th>{{ $t('tenants.license') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="8" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!restaurants.length"><td colspan="8" class="empty-state">{{ $t('tenants.empty') }}</td></tr>
            <tr v-for="item in restaurants" v-else :key="item.id">
              <td>
                <div class="cell-main">{{ item.name }}</div>
                <div class="cell-sub">{{ item.phone || item.address || '—' }}</div>
              </td>
              <td>
                <span class="badge">{{ item.subscription?.plan?.name || item.subscription?.plan_name || '—' }}</span>
                <div class="cell-sub">{{ item.subscription?.current_period_end || '' }}</div>
              </td>
              <td>
                <span class="badge" :class="item.is_active ? 'is-completed' : 'is-cancelled'">
                  {{ item.is_active ? $t('common.active') : $t('common.inactive') }}
                </span>
              </td>
              <td>{{ item.stats?.staff ?? '—' }}</td>
              <td>{{ item.stats?.products ?? '—' }}</td>
              <td>{{ item.stats?.tables ?? '—' }}</td>
              <td class="small muted">{{ item.subscription?.license_key || '—' }}</td>
              <td>
                <div class="table-actions">
                  <a v-if="item.slug" class="btn btn-secondary btn-sm" :href="`/menu?slug=${item.slug}`" target="_blank" rel="noopener">
                    {{ $t('tenants.menuLink') }}
                  </a>
                  <button v-if="isPlatform" class="btn btn-secondary btn-sm" type="button" @click="openEdit(item)">
                    {{ $t('tenants.edit') }}
                  </button>
                  <button v-if="isPlatform" class="btn btn-secondary btn-sm" type="button" @click="openRenew(item)">
                    {{ $t('tenants.renew') }}
                  </button>
                  <button v-if="isPlatform" class="btn btn-secondary btn-sm" type="button" @click="rotateLicense(item)">
                    {{ $t('tenants.rotateLicense') }}
                  </button>
                  <button
                    v-if="isPlatform"
                    class="btn btn-sm"
                    :class="item.is_active ? 'btn-danger' : 'btn-secondary'"
                    type="button"
                    @click="toggle(item)"
                  >
                    {{ item.is_active ? $t('tenants.suspend') : $t('tenants.resume') }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <p class="hint mt-sm">{{ $t('tenants.platformHint') }}</p>

    <section v-if="isPlatform" class="card" style="margin-top: 16px">
      <h2 style="margin-bottom: 4px">{{ $t('plans.editTitle') }}</h2>
      <p class="hint" style="margin-bottom: 12px">{{ $t('plans.editHint') }}</p>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('plans.title') }}</th>
              <th>{{ $t('plans.priceMonthly') }}</th>
              <th>{{ $t('plans.trialDays') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="plan in planDrafts" :key="plan.id">
              <td class="cell-main">{{ plan.name }}</td>
              <td><input v-model.number="plan.price_monthly" class="input" type="number" min="0" step="1000" /></td>
              <td><input v-model.number="plan.trial_days" class="input" type="number" min="0" max="365" /></td>
              <td>
                <button class="btn btn-secondary btn-sm" type="button" :disabled="planSaving === plan.id" @click="savePlan(plan)">
                  {{ $t('common.save') }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <ModalDialog v-if="formOpen" :title="editingId ? $t('tenants.editTitle') : $t('tenants.add')" @close="formOpen = false">
      <div v-if="form" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('tenants.name') }}</label>
          <input v-model="form.name" class="input" maxlength="150" />
          <p v-if="formErrors.name" class="field-error">{{ formErrors.name }}</p>
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.slug') }}</label>
          <input v-model="form.slug" class="input" placeholder="restoran-2" />
          <p v-if="formErrors.slug" class="field-error">{{ formErrors.slug }}</p>
          <p v-else class="hint">{{ $t('tenants.slugHint') }}</p>
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.owner') }}</label>
          <input v-model="form.owner_name" class="input" />
          <p v-if="formErrors.owner_name" class="field-error">{{ formErrors.owner_name }}</p>
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.phone') }}</label>
          <input v-model="form.phone" class="input" inputmode="tel" />
          <p v-if="formErrors.phone" class="field-error">{{ formErrors.phone }}</p>
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.email') }}</label>
          <input v-model="form.email" class="input" type="email" autocomplete="off" />
          <p v-if="formErrors.email" class="field-error">{{ formErrors.email }}</p>
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('tenants.address') }}</label>
          <input v-model="form.address" class="input" />
          <p v-if="formErrors.address" class="field-error">{{ formErrors.address }}</p>
        </div>
        <div v-if="!editingId" class="field">
          <label class="label">{{ $t('tenants.adminLogin') }}</label>
          <input v-model="form.admin_username" class="input" autocomplete="off" />
          <p v-if="formErrors.admin_username" class="field-error">{{ formErrors.admin_username }}</p>
        </div>
        <div v-if="!editingId" class="field">
          <label class="label">{{ $t('tenants.adminPassword') }}</label>
          <PasswordField v-model="form.admin_password" autocomplete="new-password" />
          <p v-if="formErrors.admin_password" class="field-error">{{ formErrors.admin_password }}</p>
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="formOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="submitForm">
          {{ $t('common.save') }}
        </button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="renewOpen" :title="$t('tenants.renewTitle')" size="sm" @close="renewOpen = false">
      <div v-if="renew" class="form-grid">
        <div class="field span-2">
          <label class="label">{{ $t('tenants.plan') }}</label>
          <select v-model="renew.plan" class="select">
            <option v-for="plan in plans" :key="plan.id" :value="plan.id">
              {{ plan.name }} — {{ plan.price_monthly }} / {{ $t('plans.month') }}
            </option>
          </select>
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('tenants.durationMode') }}</label>
          <select v-model="renew.mode" class="select">
            <option value="extend">{{ $t('tenants.modeExtend') }}</option>
            <option value="set">{{ $t('tenants.modeSet') }}</option>
          </select>
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('plans.months') }}</label>
          <input v-model.number="renew.months" type="number" min="1" max="36" class="input" />
        </div>
      </div>
      <template #footer>
        <button
          v-if="renew.hasSubscription"
          class="btn btn-danger"
          type="button"
          :disabled="saving"
          @click="removeSubscription"
        >
          {{ $t('tenants.deleteSubscription') }}
        </button>
        <button class="btn btn-ghost" type="button" @click="renewOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="saveRenew">
          {{ $t('plans.renew') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>

<style scoped>
.field-error {
  margin-top: 4px;
  font-size: 12px;
  color: var(--danger);
}
</style>
