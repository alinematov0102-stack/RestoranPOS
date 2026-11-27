<script setup>
// Password input with a show/hide eye toggle.
// Extra attributes (id, required, placeholder, aria-*) are forwarded to the input.
import { ref } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

defineOptions({ inheritAttrs: false })

defineProps({
  modelValue: { type: String, default: '' },
  autocomplete: { type: String, default: 'current-password' },
})
const emit = defineEmits(['update:modelValue'])
const visible = ref(false)
</script>

<template>
  <span class="password-field">
    <input
      v-bind="$attrs"
      class="input"
      :type="visible ? 'text' : 'password'"
      :value="modelValue"
      :autocomplete="autocomplete"
      @input="emit('update:modelValue', $event.target.value)"
    />
    <button
      type="button"
      class="password-toggle"
      :aria-label="visible ? $t('common.hidePassword') : $t('common.showPassword')"
      :aria-pressed="visible"
      :title="visible ? $t('common.hidePassword') : $t('common.showPassword')"
      @click="visible = !visible"
    >
      <AppIcon :name="visible ? 'eye-off' : 'eye'" :size="18" />
    </button>
  </span>
</template>
