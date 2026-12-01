<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { tenantApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const restaurants = ref([])
const plans = ref([])
const loading = ref(true)
const isPlatform = computed(() => Boolean(auth.user?.is_superuser))
const createOpen = ref(false)
const renewOpen = ref(false)
const form = ref(null)
const renew = ref(null)
const saving = ref(false)

async function load() {
  loading.value = true
  try {
    const [listRes, planRes] = await Promise.all([tenantApi.list(), tenantApi.plans()])
    restaurants.value = listRes.data.results || listRes.data
    plans.value = planRes.data.results || planRes.data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.value = {
    name: '',
    slug: '',
    owner_name: '',
    phone: '',
    email: '',
    address: '',
    admin_username: '',
    admin_password: '',
  }
  createOpen.value = true
}

async function createRestaurant() {
  if (!form.value?.name.trim() || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    await tenantApi.create(form.value)
    ui.toast(t('tenants.created'), 'success')
    createOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

function openRenew(restaurant) {
  renew.value = { id: restaurant.id, plan: plans.value[0]?.id || '', months: 1 }
  renewOpen.value = true
}

async function saveRenew() {
  if (!renew.value?.plan) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    await tenantApi.renew(renew.value.id, { plan: renew.value.plan, months: renew.value.months })
    ui.toast(t('common.saved'), 'success')
    renewOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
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

    <ModalDialog v-if="createOpen" :title="$t('tenants.add')" @close="createOpen = false">
      <div v-if="form" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('tenants.name') }}</label>
          <input v-model="form.name" class="input" maxlength="150" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.slug') }}</label>
          <input v-model="form.slug" class="input" placeholder="restoran-2" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.owner') }}</label>
          <input v-model="form.owner_name" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.phone') }}</label>
          <input v-model="form.phone" class="input" inputmode="tel" />
        </div>
        <div class="field span-2">
          <label class="label">{{ $t('tenants.address') }}</label>
          <input v-model="form.address" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.adminLogin') }}</label>
          <input v-model="form.admin_username" class="input" autocomplete="off" />
        </div>
        <div class="field">
          <label class="label">{{ $t('tenants.adminPassword') }}</label>
          <input v-model="form.admin_password" type="password" class="input" autocomplete="new-password" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="createOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="createRestaurant">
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
          <label class="label">{{ $t('plans.months') }}</label>
          <input v-model.number="renew.months" type="number" min="1" max="36" class="input" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="renewOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="saveRenew">
          {{ $t('plans.renew') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>
