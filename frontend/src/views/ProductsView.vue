<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { menuApi, inventoryApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, debounce, toWebp } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const products = ref([])
const categories = ref([])
const ingredients = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 25
const search = ref('')
const category = ref('')
const loading = ref(true)
const modalOpen = ref(false)
const saving = ref(false)
const translating = ref(false)
const editing = ref(null)
const imageFile = ref(null)
const imagePreview = ref('')
const imagePreviewError = ref(false)
const removeImage = ref(false)
const IMAGE_MAX = 8 * 1024 * 1024
const modelFile = ref(null)
const removeModel = ref(false)
const MODEL_MAX = 30 * 1024 * 1024
const langTab = ref('uz')
const recipe = ref([])

const currency = computed(() => auth.settings.currency || 'UZS')
const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))
const canWrite = computed(() => ['admin', 'manager'].includes(auth.role))
const canRecipe = computed(() => auth.hasModule('inventory'))
const nameKey = computed(() => ({ uz: 'nameUz', ru: 'nameRu', en: 'nameEn' }[langTab.value]))
const descKey = computed(() => ({ uz: 'descriptionUz', ru: 'descriptionRu', en: 'descriptionEn' }[langTab.value]))

function blankProduct() {
  return {
    name_uz: '',
    name_ru: '',
    name_en: '',
    description_uz: '',
    description_ru: '',
    description_en: '',
    category: categories.value[0]?.id || null,
    price: 0,
    cost_price: 0,
    sku: '',
    prep_minutes: 10,
    sort_order: 0,
    is_available: true,
    external_image_url: '',
  }
}

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (search.value.trim()) params.q = search.value.trim()
    if (category.value) params.category = category.value
    const { data } = await menuApi.products(params)
    products.value = data.results || []
    count.value = data.count ?? products.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

async function loadMeta() {
  try {
    const { data } = await menuApi.categories()
    categories.value = data.results || data
    if (canRecipe.value) {
      const response = await inventoryApi.ingredients()
      ingredients.value = response.data.results || response.data
    }
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

const searchDebounced = debounce(() => {
  page.value = 1
  load()
}, 350)
watch(search, searchDebounced)
watch(category, () => {
  page.value = 1
  load()
})
watch(page, load)

function openCreate() {
  editing.value = blankProduct()
  recipe.value = []
  imageFile.value = null
  imagePreview.value = ''
  imagePreviewError.value = false
  removeImage.value = false
  modelFile.value = null
  removeModel.value = false
  langTab.value = 'uz'
  modalOpen.value = true
}

function openEdit(product) {
  editing.value = { ...product }
  recipe.value = (product.recipe || []).map((row) => ({ ingredient: row.ingredient, quantity: Number(row.quantity) }))
  imageFile.value = null
  imagePreview.value = product.image_url || ''
  imagePreviewError.value = false
  removeImage.value = false
  editing.value.external_image_url = product.external_image_url || (product.image_url && !product.image ? product.image_url : '')
  modelFile.value = null
  removeModel.value = false
  langTab.value = 'uz'
  modalOpen.value = true
}

function onFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  const allowed = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']
  if (!allowed.includes(file.type)) {
    ui.toast(t('products.imageFormatError'), 'error')
    event.target.value = ''
    return
  }
  if (file.size > IMAGE_MAX) {
    ui.toast(t('products.imageSizeError'), 'error')
    event.target.value = ''
    return
  }
  imageFile.value = file
  removeImage.value = false
  editing.value.external_image_url = ''
  imagePreviewError.value = false
  imagePreview.value = URL.createObjectURL(file)
}

function onImageUrl() {
  const url = (editing.value?.external_image_url || '').trim()
  if (url && !/^https?:\/\//i.test(url)) {
    imagePreviewError.value = true
    ui.toast(t('products.imageUrlError'), 'error')
    return
  }
  imageFile.value = null
  removeImage.value = false
  imagePreviewError.value = false
  imagePreview.value = url
}

function clearImage() {
  imageFile.value = null
  editing.value.external_image_url = ''
  imagePreview.value = ''
  imagePreviewError.value = false
  removeImage.value = Boolean(editing.value.id)
  const input = document.querySelector('input[data-product-image-file]')
  if (input) input.value = ''
}

function onModel(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.glb')) {
    ui.toast(t('products.modelFormat'), 'error')
    event.target.value = ''
    return
  }
  if (file.size > MODEL_MAX) {
    ui.toast(t('products.modelTooBig'), 'error')
    event.target.value = ''
    return
  }
  modelFile.value = file
  removeModel.value = false
}

function addRecipeRow() {
  if (!ingredients.value.length) return
  recipe.value.push({ ingredient: ingredients.value[0].id, quantity: 0 })
}

function removeRecipeRow(index) {
  recipe.value.splice(index, 1)
}

async function save() {
  if (!editing.value || saving.value) return
  if (!editing.value.name_uz.trim() || !editing.value.category) {
    ui.toast(t('errors.validation'), 'error')
    return
  }
  saving.value = true
  try {
    const imageUrl = (editing.value.external_image_url || '').trim()
    if (imageUrl && !/^https?:\/\//i.test(imageUrl)) {
      ui.toast(t('products.imageUrlError'), 'error')
      return
    }
    const form = new FormData()
    const fields = [
      'name_uz', 'name_ru', 'name_en',
      'description_uz', 'description_ru', 'description_en',
      'category', 'price', 'cost_price', 'sku', 'prep_minutes', 'sort_order', 'external_image_url',
    ]
    fields.forEach((field) => form.append(field, editing.value[field] ?? ''))
    form.append('is_available', editing.value.is_available ? 'true' : 'false')
    if (imageFile.value) {
      const optimized = await toWebp(imageFile.value, 1000, 0.82).catch(() => imageFile.value)
      form.append('image', optimized, imageFile.value.name.replace(/\.[^.]+$/, optimized.type === 'image/webp' ? '.webp' : `.${(optimized.type.split('/')[1] || 'jpg').replace('jpeg', 'jpg')}`))
    } else if (removeImage.value) {
      form.append('remove_image', 'true')
    }
    if (modelFile.value) form.append('model_3d', modelFile.value)
    else if (removeModel.value) form.append('remove_model_3d', 'true')
    if (canRecipe.value) {
      form.append(
        'recipe_json',
        JSON.stringify(recipe.value.filter((row) => row.ingredient && Number(row.quantity) > 0)),
      )
    }
    if (editing.value.id) {
      await menuApi.updateProduct(editing.value.id, form)
    } else {
      await menuApi.createProduct(form)
    }
    ui.toast(t('common.saved'), 'success')
    modalOpen.value = false
    await load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    saving.value = false
  }
}

async function toggle(product) {
  try {
    const { data } = await menuApi.toggleProduct(product.id)
    product.is_available = data.is_available
    ui.toast(t('common.saved'), 'success')
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

async function autoTranslate() {
  if (!editing.value?.id || translating.value) return
  translating.value = true
  try {
    const { data } = await menuApi.translateProduct(editing.value.id)
    editing.value = { ...editing.value, ...data.product }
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

async function archive(product) {
  if (!window.confirm(t('products.archiveConfirm'))) return
  try {
    await menuApi.deleteProduct(product.id)
    ui.toast(t('common.deleted'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

onMounted(async () => {
  await loadMeta()
  await load()
})
</script>

<template>
  <div>
    <PageHeader :title="$t('products.title')" :subtitle="$t('products.subtitle')">
      <template #actions>
        <button v-if="canWrite" class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="plus" :size="16" /> {{ $t('products.add') }}
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="16" />
        <input v-model="search" class="input" :placeholder="$t('products.searchPlaceholder')" />
      </div>
      <select v-model="category" class="select" style="width: auto">
        <option value="">{{ $t('common.all') }}</option>
        <option v-for="item in categories" :key="item.id" :value="item.id">
          {{ item.names?.[ui.lang] || item.names?.uz || item.name }}
        </option>
      </select>
      <span class="spacer" />
      <span class="muted small">{{ count }}</span>
    </div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('common.name') }}</th>
              <th>{{ $t('products.category') }}</th>
              <th class="numeric">{{ $t('common.price') }}</th>
              <th class="numeric">{{ $t('products.cost') }}</th>
              <th>{{ $t('products.available') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="6" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!products.length"><td colspan="6" class="empty-state">{{ $t('products.empty') }}</td></tr>
            <tr v-for="product in products" v-else :key="product.id">
              <td>
                <div class="row">
                  <div class="cart-thumb">
                    <img v-if="product.image_url" :src="product.image_url" alt="" loading="lazy" />
                    <span v-else>{{ (product.names?.[ui.lang] || product.names?.uz || product.name).slice(0, 2) }}</span>
                  </div>
                  <div>
                    <div class="cell-main">{{ product.names?.[ui.lang] || product.names?.uz || product.name }}</div>
                    <div class="cell-sub">
                      {{ product.names?.ru }} · {{ product.names?.en }}
                      <span v-if="product.is_low_stock" class="badge is-preparing" style="margin-left: 6px">{{ $t('products.lowStock') }}</span>
                    </div>
                  </div>
                </div>
              </td>
              <td>{{ product.category_name }}</td>
              <td class="numeric">{{ money(product.price, currency, ui.lang) }}</td>
              <td class="numeric muted">{{ money(product.cost_price, currency, ui.lang) }}</td>
              <td>
                <label class="switch" @click.prevent="canWrite && toggle(product)">
                  <input type="checkbox" :checked="product.is_available" :disabled="!canWrite" readonly />
                </label>
              </td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="openEdit(product)">
                    <AppIcon name="edit" :size="14" /> {{ $t('common.edit') }}
                  </button>
                  <button v-if="canWrite" class="btn btn-danger btn-sm" type="button" @click="archive(product)">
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
          <button class="btn btn-secondary btn-sm" type="button" :disabled="page >= pages" @click="page += 1">{{ $t('common.view') }}</button>
        </div>
      </div>
    </section>

    <ModalDialog v-if="modalOpen" :title="editing?.id ? $t('products.edit') : $t('products.add')" size="lg" @close="modalOpen = false">
      <div v-if="editing">
        <div class="tabs" style="margin-bottom: 14px">
          <button type="button" class="tab" :class="{ 'is-active': langTab === 'uz' }" @click="langTab = 'uz'">UZ</button>
          <button type="button" class="tab" :class="{ 'is-active': langTab === 'ru' }" @click="langTab = 'ru'">RU</button>
          <button type="button" class="tab" :class="{ 'is-active': langTab === 'en' }" @click="langTab = 'en'">EN</button>
        </div>

        <div class="form-grid">
          <div class="field">
            <label class="label">{{ $t(`products.${nameKey}`) }}</label>
            <input v-model="editing[`name_${langTab}`]" class="input" required />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.category') }}</label>
            <select v-model.number="editing.category" class="select">
              <option v-for="item in categories" :key="item.id" :value="item.id">
                {{ item.names?.[ui.lang] || item.names?.uz || item.name }}
              </option>
            </select>
          </div>
          <div class="field span-2">
            <label class="label">{{ $t(`products.${descKey}`) }}</label>
            <textarea v-model="editing[`description_${langTab}`]" class="textarea" />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.price') }}</label>
            <input v-model.number="editing.price" type="number" min="0" step="0.01" class="input" />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.cost') }}</label>
            <input v-model.number="editing.cost_price" type="number" min="0" step="0.01" class="input" />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.sku') }}</label>
            <input v-model="editing.sku" class="input" />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.prepMinutes') }}</label>
            <input v-model.number="editing.prep_minutes" type="number" min="0" class="input" />
          </div>
          <div class="field">
            <label class="label">{{ $t('products.sortOrder') }}</label>
            <input v-model.number="editing.sort_order" type="number" class="input" />
          </div>
          <label class="switch" style="margin-top: 20px">
            <input v-model="editing.is_available" type="checkbox" />
            {{ $t('products.available') }}
          </label>

          <div class="field span-2">
            <label class="label">{{ $t('products.image') }}</label>
            <div class="row" style="align-items: flex-start; flex-wrap: wrap">
              <img v-if="imagePreview && !imagePreviewError" :src="imagePreview" :key="imagePreview" class="product-image-preview" alt="Product preview" @error="imagePreviewError = true" />
              <div v-else class="cart-thumb" style="width: 76px; height: 76px">
                <AppIcon name="products" :size="22" />
              </div>
              <input data-product-image-file type="file" accept="image/jpeg,image/png,image/webp,image/gif" class="input" style="flex: 1; min-width: 180px" @change="onFile" />
              <button v-if="imagePreview || editing.image_url" class="btn btn-ghost btn-sm" type="button" @click="clearImage">{{ $t('products.removeImage') }}</button>
            </div>
            <div class="field" style="margin-top: 8px">
              <label class="label">{{ $t('products.imageUrl') }}</label>
              <input
                v-model.trim="editing.external_image_url"
                type="url"
                inputmode="url"
                class="input"
                placeholder="https://example.com/product.jpg"
                @change="onImageUrl"
              />
            </div>
            <span v-if="imagePreviewError && editing.external_image_url" class="hint" style="color: var(--danger)">{{ $t('products.imagePreviewError') }}</span>
            <span class="hint">{{ $t('products.imageHint') }}</span>
          </div>

          <div class="field span-2 model-field">
            <label class="label">🧊 {{ $t('products.model3d') }}</label>
            <span v-if="editing.model_3d_url && !removeModel && !modelFile" class="model-chip">
              ✓ {{ $t('products.modelAttached') }}
              <button class="link-btn" type="button" @click="removeModel = true">{{ $t('products.modelRemove') }}</button>
            </span>
            <span v-if="removeModel" class="muted small">{{ $t('products.modelWillRemove') }}</span>
            <input type="file" accept=".glb,model/gltf-binary" class="input" @change="onModel" />
            <span class="hint">{{ $t('products.modelHint') }}</span>
          </div>

          <div v-if="canRecipe" class="field span-2">
            <div class="between">
              <label class="label">{{ $t('products.recipe') }}</label>
              <button class="link-btn" type="button" @click="addRecipeRow">+ {{ $t('products.addIngredient') }}</button>
            </div>
            <div v-for="(row, index) in recipe" :key="index" class="row" style="margin-bottom: 6px">
              <select v-model.number="row.ingredient" class="select" style="flex: 1">
                <option v-for="item in ingredients" :key="item.id" :value="item.id">
                  {{ item.name }} ({{ item.unit }})
                </option>
              </select>
              <input v-model.number="row.quantity" type="number" min="0" step="0.001" class="input" style="width: 110px" />
              <button class="icon-btn" type="button" @click="removeRecipeRow(index)">
                <AppIcon name="trash" :size="16" />
              </button>
            </div>
            <span class="hint">{{ $t('products.recipeHint') }}</span>
          </div>
        </div>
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
        <button class="btn btn-primary" type="button" :disabled="saving" @click="save">
          {{ saving ? $t('common.loading') : $t('common.save') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>
