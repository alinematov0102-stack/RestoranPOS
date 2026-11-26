<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { money } from '@/utils/format'
import { useUiStore } from '@/stores/ui'
import i18n from '@/i18n'

const props = defineProps({
  product: { type: Object, required: true },
  currency: { type: String, default: 'UZS' },
})
const emit = defineEmits(['close', 'add'])

const ui = useUiStore()
const t = (key) => i18n.global.t(key)
const has3d = computed(() => !!props.product.model_3d_url)
const mode = ref(has3d.value ? '3d' : 'photo')
const viewerReady = ref(false)
const stage = ref(null)

// model-viewer is heavy: load it only when a product with a 3D model is opened.
async function ensureViewer() {
  if (!has3d.value || customElements.get('model-viewer')) {
    viewerReady.value = true
    return
  }
  try {
    await import('@google/model-viewer')
  } catch (err) {
    mode.value = 'photo'
  }
  viewerReady.value = true
}

function onKey(e) {
  if (e.key === 'Escape') emit('close')
}

function onMove(e) {
  if (mode.value === '3d' || !stage.value) return
  if (!(window.matchMedia && matchMedia('(hover: hover) and (pointer: fine)').matches)) return
  const r = stage.value.getBoundingClientRect()
  const dx = (e.clientX - r.left) / r.width - 0.5
  const dy = (e.clientY - r.top) / r.height - 0.5
  stage.value.style.setProperty('--ry', (dx * 10).toFixed(2) + 'deg')
  stage.value.style.setProperty('--rx', (-dy * 8).toFixed(2) + 'deg')
}

watch(() => props.product.id, () => {
  mode.value = has3d.value ? '3d' : 'photo'
  ensureViewer()
})

onMounted(() => {
  document.body.classList.add('modal-open')
  document.addEventListener('keydown', onKey)
  ensureViewer()
})
onUnmounted(() => {
  document.body.classList.remove('modal-open')
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div class="pm-overlay" @click.self="emit('close')">
    <div class="pm-card" role="dialog" aria-modal="true" :aria-label="product.name">
      <button class="pm-close" type="button" :aria-label="t('common.close')" @click="emit('close')">✕</button>

      <div ref="stage" class="pm-stage" :class="{ 'mode-3d': mode === '3d' && has3d }" @pointermove="onMove">
        <img v-if="product.image_url" :src="product.image_url" :alt="product.name" />
        <div v-else class="pm-empty">🍽️</div>

        <model-viewer
          v-if="has3d && viewerReady"
          class="pm-model"
          :src="product.model_3d_url"
          :poster="product.image_url || undefined"
          :alt="product.name"
          camera-controls
          auto-rotate
          auto-rotate-delay="0"
          rotation-per-second="22deg"
          interaction-prompt="auto"
          camera-orbit="25deg 72deg auto"
          min-camera-orbit="auto 15deg auto"
          max-camera-orbit="auto 95deg auto"
          shadow-intensity="1.3"
          shadow-softness="1"
          exposure="1.05"
          environment-image="neutral"
          tone-mapping="neutral"
          ar
          ar-modes="webxr scene-viewer quick-look"
          touch-action="pan-y"
        >
          <div slot="progress-bar" class="pm-progress">
            <span>{{ t('public.model.loading') }}</span><i></i>
          </div>
          <button slot="ar-button" class="pm-ar-btn" type="button">📱 {{ t('public.model.ar') }}</button>
        </model-viewer>

        <div v-if="has3d" class="pm-tabs">
          <button type="button" class="pm-tab" :class="{ active: mode === 'photo' }" @click="mode = 'photo'">
            📷 {{ t('public.model.photo') }}
          </button>
          <button type="button" class="pm-tab" :class="{ active: mode === '3d' }" @click="mode = '3d'">🧊 3D</button>
        </div>
        <div v-if="has3d && mode === '3d'" class="pm-hint">{{ t('public.model.hint') }}</div>
      </div>

      <div class="pm-body">
        <h3>{{ product.name }}</h3>
        <p v-if="product.description">{{ product.description }}</p>
        <span class="pm-price">{{ money(product.price, currency, ui.lang) }}</span>
        <button class="btn btn-primary" type="button" :disabled="!product.is_available" @click="emit('add', product)">
          {{ product.is_available ? t('public.addToCart') : t('public.unavailable') }}
        </button>
      </div>
    </div>
  </div>
</template>
