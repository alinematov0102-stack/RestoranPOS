<script setup>
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
</script>

<template>
  <div class="toast-host" aria-live="polite">
    <TransitionGroup name="toast">
      <div v-for="toast in ui.toasts" :key="toast.id" class="toast" :class="`is-${toast.kind}`">
        <span class="toast-dot" />
        <span>{{ toast.message }}</span>
        <button type="button" class="toast-close" @click="ui.dismiss(toast.id)" aria-label="close">×</button>
      </div>
    </TransitionGroup>
  </div>
</template>
