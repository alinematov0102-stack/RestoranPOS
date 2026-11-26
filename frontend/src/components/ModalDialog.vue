<script setup>
import { onMounted, onUnmounted } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  title: { type: String, default: '' },
  size: { type: String, default: 'md' },
  closable: { type: Boolean, default: true },
})
const emit = defineEmits(['close'])

function onKey(event) {
  if (event.key === 'Escape' && props.closable) emit('close')
}

onMounted(() => {
  document.addEventListener('keydown', onKey)
  document.body.classList.add('modal-open')
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKey)
  document.body.classList.remove('modal-open')
})
</script>

<template>
  <Teleport to="body">
    <div class="modal-backdrop" @mousedown.self="closable && emit('close')">
      <div class="modal" :class="`modal-${size}`" role="dialog" aria-modal="true" :aria-label="title">
        <header v-if="title || $slots.header" class="modal-head">
          <slot name="header"><h2 class="modal-title">{{ title }}</h2></slot>
          <button v-if="closable" type="button" class="icon-btn" @click="emit('close')" :aria-label="$t('common.close')">
            <AppIcon name="close" :size="18" />
          </button>
        </header>
        <div class="modal-body"><slot /></div>
        <footer v-if="$slots.footer" class="modal-foot"><slot name="footer" /></footer>
      </div>
    </div>
  </Teleport>
</template>
