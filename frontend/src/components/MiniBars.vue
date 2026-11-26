<script setup>
import { computed } from 'vue'

const props = defineProps({
  data: { type: Array, default: () => [] },
  labelKey: { type: String, default: 'label' },
  valueKey: { type: String, default: 'value' },
  format: { type: Function, default: (value) => value },
})

const max = computed(() => Math.max(...props.data.map((row) => Number(row[props.valueKey]) || 0), 1))
</script>

<template>
  <div class="bar-chart">
    <div v-for="(row, index) in data" :key="index" class="bar-item">
      <span class="bar-value">{{ format(row[valueKey]) }}</span>
      <div class="bar-track">
        <div class="bar-fill" :style="{ height: `${Math.max(3, (Number(row[valueKey]) / max) * 100)}%` }" />
      </div>
      <span class="bar-label">{{ row[labelKey] }}</span>
    </div>
    <p v-if="!data.length" class="bar-empty">{{ $t('common.noData') }}</p>
  </div>
</template>
