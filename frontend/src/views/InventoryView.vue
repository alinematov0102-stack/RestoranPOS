<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { inventoryApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, dateTime } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const tab = ref('ingredients')
const ingredients = ref([])
const movements = ref([])
const movementCount = ref(0)
const movementPage = ref(1)
const loading = ref(true)
const lowCount = ref(0)
const modalOpen = ref(false)
const saving = ref(false)
const editing = ref(null)
const movementOpen = ref(false)
const movement = ref({ ingredient: null, type: 'in', quantity: 0, note: '' })

const currency = computed(() => auth.settings.currency || 'UZS')
const lowItems = computed(() => ingredients.value.filter((item) => item.is_low))
const movementPages = computed(() => Math.max(1, Math.ceil(movementCount.value / 25)))

async function loadIngredients() {
  try {
    const { data } = await inventoryApi.ingredients()
    ingredients.value = data.results || data
    lowCount.value = lowItems.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function loadMovements() {
  try {
    const { data } = await inventoryApi.movements({ page: movementPage.value, page_size: 25 })
    movements.value = data.results || []
    movementCount.value = data.count ?? movements.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function load() {
  loading.value = true
  await Promise.all([loadIngredients(), loadMovements()])
  loading.value = false
}

function openCreate() {
  editing.value = { name: '', unit: 'g', stock: 0, min_stock: 0, cost_per_unit: 0 }
  modalOpen.value = true
}

function openEdit(item) {
  editing.value = { ...item }
  modalOpen.value = true
}

async function saveIngredient() {
  if (!editing.value?.name.trim() || saving.value) return ui.toast(t('errors.validation'), 'error')
  saving.value = true
  try {
    const payload = {
      name: editing.value.name.trim(),
      unit: editing.value.unit,
      stock: editing.value.stock,
      min_stock: editing.value.min_stock,
      cost_per_unit: editing.value.cost_per_unit,
    }
    if (editing.value.id) await inventoryApi.updateIngredient(editing.value.id, payload)
    else await inventoryApi.createIngredient(payload)
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    loadIngredients()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

function openMovement(item, type = 'in') {
  movement.value = { ingredient: item.id, type, quantity: 0, note: '' }
  movementOpen.value = true
}

async function saveMovement() {
  if (!movement.value.ingredient || Number(movement.value.quantity) <= 0 || saving.value) {
    return ui.toast(t('errors.validation'), 'error')
  }
  saving.value = true
  try {
    await inventoryApi.movement({
      ingredient: movement.value.ingredient,
      type: movement.value.type,
      quantity: movement.value.quantity,
      note: movement.value.note,
    })
    ui.toast(t('common.saved'), 'success')
    movementOpen.value = false
    await load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

watch(movementPage, loadMovements)
onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('inventory.title')" :subtitle="$t('inventory.subtitle')">
      <template #actions>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('inventory.addIngredient') }}
        </button>
      </template>
    </PageHeader>

    <div v-if="lowCount" class="note-box" style="margin-bottom: 12px">
      {{ $t('inventory.lowStockHint') }}: {{ lowCount }}
    </div>

    <div class="tabs" style="margin-bottom: 14px">
      <button type="button" class="tab" :class="{ 'is-active': tab === 'ingredients' }" @click="tab = 'ingredients'">
        {{ $t('inventory.ingredients') }}
      </button>
      <button type="button" class="tab" :class="{ 'is-active': tab === 'movements' }" @click="tab = 'movements'">
        {{ $t('inventory.movements') }}
      </button>
    </div>

    <section v-if="tab === 'ingredients'" class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('inventory.name') }}</th>
              <th class="numeric">{{ $t('inventory.stock') }}</th>
              <th class="numeric">{{ $t('inventory.minStock') }}</th>
              <th class="numeric">{{ $t('inventory.value') }}</th>
              <th>{{ $t('common.status') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="6" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!ingredients.length"><td colspan="6" class="empty-state">{{ $t('inventory.empty') }}</td></tr>
            <tr v-for="item in ingredients" v-else :key="item.id">
              <td>
                <div class="cell-main">{{ item.name }}</div>
                <div class="cell-sub">{{ item.unit }}</div>
              </td>
              <td class="numeric" :class="{ 'danger-text': item.is_low }">{{ number(item.stock, ui.lang) }}</td>
              <td class="numeric muted">{{ number(item.min_stock, ui.lang) }}</td>
              <td class="numeric">{{ money(item.value, currency, ui.lang) }}</td>
              <td>
                <span class="badge" :class="item.is_low ? 'is-preparing' : 'is-completed'">
                  {{ item.is_low ? $t('inventory.lowStock') : $t('common.active') }}
                </span>
              </td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="openMovement(item, 'in')">
                    {{ $t('inventory.stockIn') }}
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button" @click="openMovement(item, 'out')">
                    {{ $t('inventory.stockOut') }}
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button" @click="openEdit(item)">
                    <AppIcon name="edit" :size="14" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-else class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('common.date') }}</th>
              <th>{{ $t('inventory.name') }}</th>
              <th>{{ $t('inventory.type') }}</th>
              <th class="numeric">{{ $t('inventory.quantity') }}</th>
              <th>{{ $t('inventory.note') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!movements.length"><td colspan="5" class="empty-state">{{ $t('inventory.noMovements') }}</td></tr>
            <tr v-for="item in movements" v-else :key="item.id">
              <td class="muted small">{{ dateTime(item.created_at, ui.lang) }}</td>
              <td>{{ item.ingredient_name }}</td>
              <td><span class="badge" :class="item.type === 'in' ? 'is-completed' : 'is-preparing'">{{ $t(`stockType.${item.type}`) }}</span></td>
              <td class="numeric">{{ number(item.quantity, ui.lang) }} {{ item.unit }}</td>
              <td class="muted small">{{ item.note || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pagination">
        <span>{{ $t('common.page') }} {{ movementPage }} {{ $t('common.of') }} {{ movementPages }}</span>
        <div class="pagination-actions">
          <button class="btn btn-secondary btn-sm" type="button" :disabled="movementPage <= 1" @click="movementPage -= 1">{{ $t('common.back') }}</button>
          <button class="btn btn-secondary btn-sm" type="button" :disabled="movementPage >= movementPages" @click="movementPage += 1">{{ $t('common.next') }}</button>
        </div>
      </div>
    </section>

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('inventory.editIngredient') : $t('inventory.addIngredient')" @close="modalOpen = false">
      <div v-if="editing" class="form-grid">
        <div class="field">
          <label class="label">{{ $t('inventory.name') }}</label>
          <input v-model="editing.name" class="input" required />
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.unit') }}</label>
          <input v-model="editing.unit" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.stock') }}</label>
          <input v-model.number="editing.stock" type="number" step="0.001" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.minStock') }}</label>
          <input v-model.number="editing.min_stock" type="number" step="0.001" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.cost') }}</label>
          <input v-model.number="editing.cost_per_unit" type="number" step="0.0001" class="input" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="modalOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="saveIngredient">{{ $t('common.save') }}</button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="movementOpen" :title="$t('inventory.movementTitle')" size="sm" @close="movementOpen = false">
      <div class="grid" style="gap: 12px">
        <div class="field">
          <label class="label">{{ $t('inventory.type') }}</label>
          <select v-model="movement.type" class="select">
            <option value="in">{{ $t('inventory.stockIn') }}</option>
            <option value="out">{{ $t('inventory.stockOut') }}</option>
            <option value="waste">{{ $t('inventory.stockWaste') }}</option>
            <option value="adjust">{{ $t('inventory.stockAdjust') }}</option>
          </select>
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.quantity') }}</label>
          <input v-model.number="movement.quantity" type="number" min="0" step="0.001" class="input" />
        </div>
        <div class="field">
          <label class="label">{{ $t('inventory.note') }}</label>
          <input v-model="movement.note" class="input" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="movementOpen = false">{{ $t('common.cancel') }}</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="saveMovement">{{ $t('inventory.record') }}</button>
      </template>
    </ModalDialog>
  </div>
</template>
