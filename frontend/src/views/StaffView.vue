<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { staffApi } from '@/api'
import { errorKey } from '@/api/http'
import { dateTime } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import PasswordField from '@/components/PasswordField.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const staff = ref([])
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const editing = ref(null)
const passwordModal = ref(false)
const passwordUser = ref(null)
const newPassword = ref('')
const roles = ['admin', 'manager', 'cashier', 'waiter', 'kitchen']

async function load() {
  loading.value = true
  try {
    const { data } = await staffApi.list()
    staff.value = data.results || data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = {
    username: '',
    full_name: '',
    role: 'waiter',
    phone: '',
    language: 'uz',
    password: '',
    is_active: true,
  }
  modalOpen.value = true
}

function openEdit(user) {
  editing.value = {
    id: user.id,
    username: user.username,
    full_name: user.full_name,
    role: user.role,
    phone: user.phone,
    language: user.language,
    is_active: user.is_active,
  }
  modalOpen.value = true
}

async function save() {
  if (!editing.value || saving.value) return
  if (!editing.value.username.trim() || (!editing.value.id && editing.value.password.length < 8)) {
    ui.toast(t('errors.validation'), 'error')
    return
  }
  saving.value = true
  try {
    const payload = {
      username: editing.value.username.trim(),
      full_name: editing.value.full_name,
      role: editing.value.role,
      phone: editing.value.phone,
      language: editing.value.language,
      is_active: editing.value.is_active,
    }
    if (editing.value.password) payload.password = editing.value.password
    if (editing.value.id) await staffApi.update(editing.value.id, payload)
    else await staffApi.create(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function toggle(user) {
  try {
    await staffApi.toggle(user.id)
    ui.toast(t('common.saved'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

function openPassword(user) {
  passwordUser.value = user
  newPassword.value = ''
  passwordModal.value = true
}

async function savePassword() {
  if (!passwordUser.value || newPassword.value.length < 8) return ui.toast(t('errors.validation'), 'error')
  try {
    await staffApi.resetPassword(passwordUser.value.id, newPassword.value)
    ui.toast(t('common.saved'), 'success')
    passwordModal.value = false
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('staff.title')" :subtitle="$t('staff.subtitle')">
      <template #actions>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('staff.add') }}
        </button>
      </template>
    </PageHeader>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('common.name') }}</th>
              <th>{{ $t('staff.role') }}</th>
              <th>{{ $t('staff.username') }}</th>
              <th>{{ $t('common.phone') }}</th>
              <th>{{ $t('common.status') }}</th>
              <th>{{ $t('staff.lastLogin') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="7" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!staff.length"><td colspan="7" class="empty-state">{{ $t('staff.empty') }}</td></tr>
            <tr v-for="user in staff" v-else :key="user.id">
              <td>
                <div class="row">
                  <span class="avatar">{{ user.initials }}</span>
                  <div>
                    <div class="cell-main">{{ user.display_name }}</div>
                    <div class="cell-sub">{{ user.username }}</div>
                  </div>
                </div>
              </td>
              <td><span class="badge">{{ $t(`roles.${user.role}`) }}</span></td>
              <td>{{ user.username }}</td>
              <td>{{ user.phone || '—' }}</td>
              <td>
                <span class="badge" :class="user.is_active ? 'is-completed' : 'is-cancelled'">
                  {{ user.is_active ? $t('common.active') : $t('common.inactive') }}
                </span>
              </td>
              <td class="muted small">{{ user.last_login ? dateTime(user.last_login, ui.lang) : '—' }}</td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="openEdit(user)">
                    <AppIcon name="edit" :size="14" />
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button" @click="openPassword(user)">
                    {{ $t('common.password') }}
                  </button>
                  <button
                    class="btn btn-sm"
                    :class="user.is_active ? 'btn-danger' : 'btn-secondary'"
                    type="button"
                    :disabled="user.id === auth.user?.id"
                    @click="toggle(user)"
                  >
                    {{ user.is_active ? $t('staff.deactivate') : $t('staff.activate') }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <p class="hint mt-sm">{{ $t('staff.accessNote') }}</p>

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('staff.edit') : $t('staff.add')" @close="modalOpen = false">
      <div v-if="editing" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('staff.username') }}</label>
          <input v-model="editing.username" class="input" autocomplete="off" />
        </div>
        <div class="field">
          <label class="label">{{ $t('staff.fullName') }}</label>
          <input v-model="editing.full_name" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('staff.role') }}</label>
          <select v-model="editing.role" class="select">
            <option v-for="role in roles" :key="role" :value="role">{{ $t(`roles.${role}`) }}</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('staff.phone') }}</label>
          <input v-model="editing.phone" class="input" inputmode="tel" />
        </div>
        <div class="field">
          <label class="label">{{ $t('staff.language') }}</label>
          <select v-model="editing.language" class="select">
            <option value="uz">UZ</option>
            <option value="ru">RU</option>
            <option value="en">EN</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('staff.password') }}</label>
          <PasswordField v-model="editing.password" :placeholder="$t('staff.passwordHint')" autocomplete="new-password" />
        </div>
        <label class="switch">
          <input v-model="editing.is_active" type="checkbox" />
          {{ $t('common.active') }}
        </label>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="passwordModal" :title="$t('staff.resetPassword')" size="sm" @close="passwordModal = false">
      <div class="field">
        <label class="label">{{ $t('staff.newPassword') }}</label>
        <PasswordField v-model="newPassword" autocomplete="new-password" />
        <span class="hint">{{ $t('staff.passwordHint') }}</span>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="passwordModal = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" @click="savePassword">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
