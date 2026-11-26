<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { menuApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const categories = ref([])
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const translating = ref(false)
const editing = ref(null)
const canWrite = computed(() => ['admin', 'manager'].includes(auth.role))

async function load() {
  loading.value = true
  try {
    const { data } = await menuApi.categories()
    categories.value = data.results || data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = { name_uz: '', name_ru: '', name_en: '', icon: '', sort_order: categories.value.length + 1, is_active: true }
  modalOpen.value = true
}

function openEdit(category) {
  editing.value = { ...category }
  modalOpen.value = true
}

async function save() {
  if (!editing.value?.name_uz.trim() || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    const payload = {
      name_uz: editing.value.name_uz,
      name_ru: editing.value.name_ru,
      name_en: editing.value.name_en,
      icon: editing.value.icon,
      sort_order: editing.value.sort_order,
      is_active: editing.value.is_active,
    }
    if (editing.value.id) await menuApi.updateCategory(editing.value.id, payload)
    else await menuApi.createCategory(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function remove(category) {
  if (!window.confirm(t('categories.deleteConfirm'))) return
  try {
    await menuApi.deleteCategory(category.id)
    ui.toast(t('common.deleted'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function autoTranslate() {
  if (!editing.value?.id || translating.value) return
  translating.value = true
  try {
    const { data } = await menuApi.translateCategory(editing.value.id)
    editing.value = { ...editing.value, ...data.category }
    if (data.failed) ui.toast(t('common.translationPartial'), 'warning')
    else if (data.updated) ui.toast(t('common.translated'), 'success')
    else ui.toast(t('common.nothingToTranslate'), 'info')
  } catch (error) {
    if (error?.response?.data?.code === 'translation_unavailable') {
      ui.toast(t('common.translationUnavailable'), 'warning')
    } else {
      ui.toast(t(errorKey(error)), 'error')
    }
  } finally {
    translating.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('categories.title')" :subtitle="$t('categories.subtitle')">
      <template #actions>
        <button v-if="canWrite" class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('categories.add') }}
        </button>
      </template>
    </PageHeader>

    <div v-if="loading" class="card empty-state">{{ $t('common.loading') }}</div>
    <div v-else-if="!categories.length" class="card empty-state">{{ $t('categories.empty') }}</div>
    <div v-else class="grid grid-3">
      <article v-for="category in categories" :key="category.id" class="card">
        <div class="card-body">
          <div class="between">
            <div class="row">
              <span class="stat-icon" style="width: 34px; height: 34px">{{ category.icon || '•' }}</span>
              <div>
                <div class="cell-main">{{ category.names?.[ui.lang] || category.names?.uz || category.name }}</div>
                <div class="cell-sub">{{ category.names?.ru }} · {{ category.names?.en }}</div>
              </div>
            </div>
            <span class="badge" :class="category.is_active ? 'is-completed' : 'is-cancelled'">
              {{ category.is_active ? $t('common.active') : $t('common.inactive') }}
            </span>
          </div>
          <div class="between mt-sm">
            <span class="muted small">{{ $t('categories.productCount') }}: {{ category.product_count || 0 }}</span>
            <div class="row">
              <button v-if="canWrite" class="btn btn-secondary btn-sm" type="button" @click="openEdit(category)">
                <AppIcon name="edit" :size="14" />
              </button>
              <button v-if="canWrite" class="btn btn-danger btn-sm" type="button" @click="remove(category)">
                <AppIcon name="trash" :size="14" />
              </button>
            </div>
          </div>
        </div>
      </article>
    </div>

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('categories.edit') : $t('categories.add')" @close="modalOpen = false">
      <div v-if="editing" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('categories.nameUz') }}</label>
          <input v-model="editing.name_uz" class="input" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('categories.nameRu') }}</label>
          <input v-model="editing.name_ru" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('categories.nameEn') }}</label>
          <input v-model="editing.name_en" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('categories.icon') }}</label>
          <input v-model="editing.icon" class="input" maxlength="8" />
        </div>
        <div class="field">
          <label class="label">{{ $t('categories.order') }}</label>
          <input v-model.number="editing.sort_order" type="number" class="input" />
        </div>
        <label class="switch" style="margin-top: 20px">
          <input v-model="editing.is_active" type="checkbox" />
          {{ $t('common.active') }}
        </label>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button
          v-if="editing?.id"
          class="btn btn-secondary"
          type="button"
          :disabled="translating"
          @click="autoTranslate"
        >
          <AppIcon name="refresh" :size="14" /> {{ $t('common.autoTranslate') }}
        </button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
