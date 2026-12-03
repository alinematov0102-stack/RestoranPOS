<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { systemApi, authApi, subscriptionApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import AppIcon from '@/components/AppIcon.vue'
import PasswordField from '@/components/PasswordField.vue'
import ThemeCustomizer from '@/components/ThemeCustomizer.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const form = ref(null)
const logoFile = ref(null)
const logoPreview = ref('')
const uploadingLogo = ref(false)
const saving = ref(false)
const profile = ref({ full_name: '', phone: '', language: 'uz' })
const password = ref({ current_password: '', new_password: '' })
const savingProfile = ref(false)
const savingPassword = ref(false)
const subscription = ref(null)
const licenseKey = ref('')
const licenseError = ref('')
const activating = ref(false)
const canEdit = computed(() => auth.role === 'admin')
const publicLink = computed(() => {
  const slug = form.value?.public_slug
  return `${window.location.origin}/menu${slug ? `?slug=${slug}` : ''}`
})

async function load() {
  try {
    const [{ data }, subscriptionRes] = await Promise.all([
      systemApi.settings(),
      subscriptionApi.get().catch(() => ({ data: {} })),
    ])
    subscription.value = subscriptionRes.data?.subscription || null
    form.value = data
    logoPreview.value = data.logo || ''
    profile.value = {
      full_name: auth.user?.full_name || '',
      phone: auth.user?.phone || '',
      language: auth.user?.language || ui.lang,
    }
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function saveSettings() {
  if (!form.value || saving.value) return
  saving.value = true
  try {
    const { data } = await systemApi.updateSettings(form.value)
    form.value = data
    await auth.loadMe()
    ui.toast(t('settings.saved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

function chooseLogo(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
    ui.toast(t('settings.logoInvalid'), 'error')
    event.target.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    ui.toast(t('settings.logoTooLarge'), 'error')
    event.target.value = ''
    return
  }
  logoFile.value = file
  logoPreview.value = URL.createObjectURL(file)
}

async function uploadLogo() {
  if (!logoFile.value || uploadingLogo.value) return
  uploadingLogo.value = true
  try {
    const { data } = await systemApi.uploadLogo(logoFile.value)
    form.value = data
    logoPreview.value = data.logo || ''
    logoFile.value = null
    ui.toast(t('settings.logoSaved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    uploadingLogo.value = false
  }
}


async function saveProfile() {
  if (savingProfile.value) return
  savingProfile.value = true
  try {
    await authApi.updateProfile(profile.value)
    await auth.loadMe()
    if (profile.value.language !== ui.lang) ui.setLang(profile.value.language)
    ui.toast(t('settings.saved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    savingProfile.value = false
  }
}

async function savePassword() {
  if (savingPassword.value) return
  if (password.value.new_password.length < 8) return ui.toast(t('errors.validation'), 'error')
  savingPassword.value = true
  try {
    await authApi.changePassword(password.value)
    password.value = { current_password: '', new_password: '' }
    ui.toast(t('settings.passwordChanged'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    savingPassword.value = false
  }
}

async function activateLicense() {
  if (activating.value) return
  const key = licenseKey.value.trim()
  if (!key) {
    licenseError.value = t('plans.licenseEmpty')
    return
  }
  activating.value = true
  licenseError.value = ''
  try {
    const { data } = await subscriptionApi.activateLicense(key)
    subscription.value = data.subscription
    licenseKey.value = ''
    ui.toast(t('plans.activated'), 'success')
  } catch (error) {
    const data = error?.response?.data || {}
    if (data.code === 'used') licenseError.value = t('plans.keyTaken')
    else if (data.code === 'invalid') licenseError.value = t('plans.keyInvalid')
    else if (typeof data.license_key === 'string' && data.license_key) licenseError.value = data.license_key
    else if (typeof data.detail === 'string' && data.detail) licenseError.value = data.detail
    else ui.toast(t(errorKey(error)), 'error')
  } finally {
    activating.value = false
  }
}

async function copyPublicLink() {
  try {
    await navigator.clipboard.writeText(publicLink.value)
    ui.toast(t('settings.copied'), 'success')
  } catch (error) {
    ui.toast(t('errors.generic'), 'error')
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('settings.title')" :subtitle="$t('settings.subtitle')" />

    <section v-if="form" class="card settings-brand-card" style="margin-bottom: 18px">
      <div class="card-head"><h2 class="card-title">{{ $t('settings.branding') }}</h2></div>
      <div class="card-body">
        <div class="settings-brand-layout">
          <div class="settings-logo-preview">
            <img v-if="logoPreview" :src="logoPreview" :alt="form.name || $t('settings.name')" />
            <span v-else class="settings-logo-placeholder"><AppIcon name="image" :size="28" /></span>
          </div>
          <div class="settings-brand-fields">
            <div class="field">
              <label class="label">{{ $t('settings.name') }}</label>
              <input v-model="form.name" class="input" :disabled="!canEdit" maxlength="150" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.logo') }}</label>
              <input type="file" accept="image/png,image/jpeg,image/webp" class="input" :disabled="!canEdit || uploadingLogo" @change="chooseLogo" />
              <span class="hint">{{ $t('settings.logoHint') }}</span>
            </div>
            <div class="row" style="flex-wrap: wrap">
              <button class="btn btn-secondary" type="button" :disabled="!canEdit || !logoFile || uploadingLogo" @click="uploadLogo">{{ uploadingLogo ? $t('common.loading') : $t('settings.uploadLogo') }}</button>
              <button class="btn btn-primary" type="button" :disabled="!canEdit || saving" @click="saveSettings">{{ saving ? $t('common.loading') : $t('settings.saveName') }}</button>
            </div>
          </div>
        </div>
      </div>
    </section>


    <section class="card" style="margin-bottom: 18px">
      <div class="card-head">
        <h2 class="card-title">{{ $t('theme.title') }}</h2>
        <span class="badge">{{ $t('theme.subtitle') }}</span>
      </div>
      <div class="card-body">
        <ThemeCustomizer />
      </div>
    </section>

    <section class="card" style="margin-bottom: 18px">
      <div class="card-head">
        <h2 class="card-title">{{ $t('plans.billing') }}</h2>
        <span class="badge" :class="subscription?.status === 'active' ? 'is-completed' : 'is-cancelled'">
          {{ $t(`plans.${subscription?.status || 'trial'}`) }}
        </span>
      </div>
      <div class="card-body">
        <div class="grid grid-2" style="gap: 14px">
          <div>
            <div class="cell-sub">{{ $t('plans.current') }}</div>
            <div class="cell-main" style="font-size: 20px">
              {{ subscription?.plan?.name || subscription?.plan_name || '—' }}
            </div>
            <p class="hint">
              {{ $t('plans.validUntil') }}: {{ subscription?.current_period_end || '—' }} ·
              {{ $t('plans.daysLeft') }}: {{ subscription?.days_left ?? '—' }}
            </p>
            <div class="row" style="flex-wrap: wrap; gap: 8px">
              <span class="badge">{{ $t('plans.limitStaff') }}: {{ subscription?.plan?.max_staff ?? '—' }}</span>
              <span class="badge">{{ $t('plans.limitProducts') }}: {{ subscription?.plan?.max_products ?? '—' }}</span>
              <span class="badge">{{ $t('plans.limitTables') }}: {{ subscription?.plan?.max_tables ?? '—' }}</span>
            </div>
          </div>
          <div class="field">
            <label class="label">{{ $t('plans.currentLicense') }}</label>
            <input :value="subscription?.license_key || ''" class="input" readonly />
            <div v-if="canEdit" class="license-activate">
              <label class="label" for="license-key-input">{{ $t('plans.newLicenseKey') }}</label>
              <div class="row">
                <input
                  id="license-key-input"
                  v-model="licenseKey"
                  class="input"
                  :class="{ 'is-invalid': licenseError }"
                  :placeholder="$t('plans.licenseKeyPlaceholder')"
                  autocomplete="off"
                  @input="licenseError = ''"
                />
                <button class="btn btn-secondary" type="button" :disabled="activating" @click="activateLicense">
                  {{ activating ? $t('common.loading') : $t('plans.activate') }}
                </button>
              </div>
              <p v-if="licenseError" class="license-error">{{ licenseError }}</p>
              <span v-else class="hint">{{ $t('plans.keyHint') }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <div class="grid grid-2">
      <section class="card" v-if="form">
        <div class="card-head">
          <h2 class="card-title">{{ $t('settings.restaurant') }}</h2>
          <span class="badge" :class="canEdit ? 'is-completed' : 'is-cancelled'">
            {{ canEdit ? $t('common.active') : $t('common.inactive') }}
          </span>
        </div>
        <div class="card-body">
          <div class="form-grid">
            <div class="field">
              <label class="label">{{ $t('settings.legalName') }}</label>
              <input v-model="form.legal_name" class="input" :disabled="!canEdit" />
            </div>
            <div class="field span-2">
              <label class="label">{{ $t('settings.address') }}</label>
              <input v-model="form.address" class="input" :disabled="!canEdit" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.phone') }}</label>
              <input v-model="form.phone" class="input" :disabled="!canEdit" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.email') }}</label>
              <input v-model="form.email" type="email" class="input" :disabled="!canEdit" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.currency') }}</label>
              <input v-model="form.currency" class="input" :disabled="!canEdit" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.defaultLanguage') }}</label>
              <select v-model="form.default_language" class="select" :disabled="!canEdit">
                <option value="uz">UZ</option>
                <option value="ru">RU</option>
                <option value="en">EN</option>
              </select>
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.taxPercent') }}</label>
              <input v-model.number="form.tax_percent" type="number" step="0.01" class="input" :disabled="!canEdit" />
            </div>
            <div class="field">
              <label class="label">{{ $t('settings.serviceFeePercent') }}</label>
              <input v-model.number="form.service_fee_percent" type="number" step="0.01" class="input" :disabled="!canEdit" />
            </div>
            <div class="field span-2">
              <label class="label">{{ $t('settings.receiptFooter') }}</label>
              <input v-model="form.receipt_footer" class="input" :disabled="!canEdit" />
            </div>
            <div class="field span-2">
              <label class="label">{{ $t('settings.publicLink') }}</label>
              <div class="row">
                <input :value="publicLink" class="input" readonly />
                <button class="btn btn-secondary" type="button" @click="copyPublicLink">{{ $t('settings.copyLink') }}</button>
              </div>
            </div>
            <label class="switch">
              <input v-model="form.low_stock_alerts" type="checkbox" :disabled="!canEdit" />
              {{ $t('settings.lowStockAlerts') }}
            </label>
            <label class="switch">
              <input v-model="form.auto_backup" type="checkbox" :disabled="!canEdit" />
              {{ $t('settings.autoBackup') }}
            </label>
          </div>
          <div v-if="canEdit" class="form-actions">
            <button class="btn btn-primary" type="button" :disabled="saving" @click="saveSettings">
              {{ saving ? $t('common.loading') : $t('settings.save') }}
            </button>
          </div>
        </div>
      </section>

      <div class="grid" style="align-content: start">
        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('settings.profile') }}</h2></div>
          <div class="card-body">
            <div class="grid" style="gap: 12px">
              <div class="field">
                <label class="label">{{ $t('settings.fullName') }}</label>
                <input v-model="profile.full_name" class="input" />
              </div>
              <div class="field">
                <label class="label">{{ $t('common.phone') }}</label>
                <input v-model="profile.phone" class="input" />
              </div>
              <div class="field">
                <label class="label">{{ $t('settings.language') }}</label>
                <select v-model="profile.language" class="select">
                  <option value="uz">UZ</option>
                  <option value="ru">RU</option>
                  <option value="en">EN</option>
                </select>
              </div>
              <button class="btn btn-primary" type="button" :disabled="savingProfile" @click="saveProfile">
                {{ $t('common.save') }}
              </button>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-head"><h2 class="card-title">{{ $t('settings.changePassword') }}</h2></div>
          <div class="card-body">
            <div class="grid" style="gap: 12px">
              <div class="field">
                <label class="label">{{ $t('settings.currentPassword') }}</label>
                <PasswordField v-model="password.current_password" autocomplete="current-password" />
              </div>
              <div class="field">
                <label class="label">{{ $t('settings.newPassword') }}</label>
                <PasswordField v-model="password.new_password" autocomplete="new-password" />
              </div>
              <button class="btn btn-secondary" type="button" :disabled="savingPassword" @click="savePassword">
                <AppIcon name="settings" :size="16" /> {{ $t('settings.changePassword') }}
              </button>
              <span class="hint">{{ $t('settings.securityNote') }}</span>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.license-activate {
  margin-top: 12px;
  display: grid;
  gap: 6px;
}

.license-activate .label {
  margin-bottom: 0;
}

.license-error {
  margin: 2px 0 0;
  font-size: 13px;
  color: var(--danger);
}

.input.is-invalid {
  border-color: var(--danger);
}
</style>
