<script setup>
import AppIcon from './AppIcon.vue'

defineProps({
  label: { type: String, required: true },
  value: { type: [String, Number], default: '—' },
  hint: { type: String, default: '' },
  icon: { type: String, default: 'reports' },
  tone: { type: String, default: 'default' },
})
</script>

<template>
  <div class="stat-card" :class="`tone-${tone}`">
    <div class="stat-icon"><AppIcon :name="icon" :size="18" /></div>
    <div>
      <p class="stat-label">{{ label }}</p>
      <p class="stat-value">{{ value }}</p>
      <p v-if="hint" class="stat-hint">{{ hint }}</p>
    </div>
  </div>
</template>
