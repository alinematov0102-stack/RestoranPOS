<script setup>
defineProps({
  status: { type: String, default: '' },
  group: { type: String, default: 'status' },
})
</script>

<template>
  <span class="badge" :class="[`is-${status}`, `group-${group}`]">{{ $t(`${group}.${status}`) }}</span>
</template>
