<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useThemeStore, COLOR_KEYS } from '@/stores/theme'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import i18n from '@/i18n'
import AppIcon from '@/components/AppIcon.vue'

const theme = useThemeStore()
const auth = useAuthStore()
const ui = useUiStore()
const t = (key) => i18n.global.t(`theme.${key}`)

const editMode = ref(ui.theme === 'dark' ? 'dark' : 'light')
const palettes = computed(() => ({ light: theme.light, dark: theme.dark }))
const palette = computed(() => palettes.value[editMode.value] || {})
const colorKeys = COLOR_KEYS
const canEdit = computed(() => auth.isAdmin || auth.user?.is_superuser)

function colorOf(key) {
  return palette.value[key] || '#000000'
}

function setColor(key, value) {
  theme.preview(editMode.value, key, value)
}

function chooseTemplate(event) {
  theme.chooseTemplate(event.target.value)
}

async function save() {
  try {
    await theme.save()
    ui.toast(t('saved'), 'success')
  } catch (error) {
    ui.toast(t('saveFailed'), 'error')
  }
}

function resetTemplate() {
  theme.chooseTemplate(theme.template === 'custom' ? 'classic-green' : theme.template)
}

watch(
  () => ui.theme,
  () => {
    editMode.value = ui.theme === 'dark' ? 'dark' : 'light'
    theme.applyActive()
  },
)

onMounted(async () => {
  await theme.load()
  editMode.value = ui.theme === 'dark' ? 'dark' : 'light'
})
</script>

<template>
  <div class="theme-customizer">
    <div class="theme-toolbar">
      <div class="field">
        <label class="label" for="theme-template">{{ t('template') }}</label>
        <select id="theme-template" class="select" :value="theme.template" :disabled="!canEdit" @change="chooseTemplate">
          <option v-for="item in theme.templates" :key="item.code" :value="item.code">{{ item.name }}</option>
        </select>
      </div>
      <div class="field">
        <label class="label" for="theme-mode">{{ t('mode') }}</label>
        <select id="theme-mode" v-model="theme.mode" class="select" :disabled="!canEdit">
          <option value="light">{{ t('light') }}</option>
          <option value="dark">{{ t('dark') }}</option>
          <option value="system">{{ t('system') }}</option>
        </select>
      </div>
      <div class="segmented" role="group" :aria-label="t('palette')">
        <button type="button" :class="{ 'is-active': editMode === 'light' }" @click="editMode = 'light'">
          {{ t('light') }}
        </button>
        <button type="button" :class="{ 'is-active': editMode === 'dark' }" @click="editMode = 'dark'">
          {{ t('dark') }}
        </button>
      </div>
    </div>

    <div class="theme-colors">
      <label v-for="key in colorKeys" :key="key" class="theme-color">
        <span class="theme-color-name">{{ t(`colors.${key}`) }}</span>
        <span class="theme-color-inputs">
          <input
            type="color"
            :value="colorOf(key)"
            :disabled="!canEdit"
            :aria-label="t(`colors.${key}`)"
            @input="setColor(key, $event.target.value)"
          />
          <input
            class="input"
            :value="colorOf(key)"
            :disabled="!canEdit"
            maxlength="7"
            @change="setColor(key, $event.target.value)"
          />
        </span>
      </label>
    </div>

    <div class="theme-preview">
      <div
        v-for="mode in ['light', 'dark']"
        :key="mode"
        class="theme-preview-pane"
        :style="{
          background: palettes[mode].main_bg || '#f4ede1',
          color: palettes[mode].text || '#17211d',
          borderColor: palettes[mode].border || '#e3d6c2',
        }"
      >
        <div class="theme-preview-side" :style="{ background: palettes[mode].sidebar_bg || '#0a1a14' }" />
        <div class="theme-preview-body">
          <div
            class="theme-preview-head"
            :style="{
              background: palettes[mode].header_bg || '#fdf9f2',
              borderColor: palettes[mode].border || '#e3d6c2',
            }">
            <span class="theme-preview-title">{{ t(mode) }}</span>
          </div>
          <div
            class="theme-preview-card"
            :style="{
              background: palettes[mode].card_bg || '#fdf9f2',
              borderColor: palettes[mode].border || '#e3d6c2',
            }"
          >
            <span :style="{ color: palettes[mode].muted_text || '#6d746a' }">{{ t('palette') }}</span>
            <span class="theme-preview-actions">
              <span
                class="theme-preview-pill"
                :style="{
                  background: palettes[mode].button_bg || '#0f604a',
                  color: palettes[mode].button_text || '#ffffff',
                }"
              >{{ t('save') }}</span>
              <span
                class="theme-preview-pill"
                :style="{
                  background: palettes[mode].accent || '#e6b45a',
                  color: palettes[mode].text || '#17211d',
                }"
              >{{ t('accent') }}</span>
            </span>
          </div>
        </div>
      </div>
    </div>

    <p class="hint">{{ t('hint') }}</p>

    <div v-if="canEdit" class="row theme-actions">
      <button class="btn btn-secondary" type="button" @click="resetTemplate">
        <AppIcon name="settings" :size="16" />
        {{ t('reset') }}
      </button>
      <button class="btn btn-primary" type="button" :disabled="theme.saving" @click="save">
        {{ theme.saving ? $t('common.loading') : t('save') }}
      </button>
    </div>
    <p v-else class="hint">{{ t('adminOnly') }}</p>
  </div>
</template>

<style scoped>
.theme-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 14px;
  margin-bottom: 16px;
}
.theme-toolbar .field {
  min-width: 180px;
  margin: 0;
}
.theme-colors {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 10px;
}
.theme-color {
  display: grid;
  gap: 4px;
}
.theme-color-name {
  font-size: 12px;
  color: var(--muted);
}
.theme-color-inputs {
  display: flex;
  align-items: center;
  gap: 8px;
}
.theme-color-inputs input[type='color'] {
  width: 38px;
  height: 34px;
  padding: 2px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  cursor: pointer;
}
.theme-color-inputs .input {
  min-width: 0;
  flex: 1;
  text-transform: uppercase;
}
.theme-preview {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 12px;
  margin-top: 16px;
}
.theme-preview-pane {
  display: flex;
  min-height: 132px;
  border: 1px solid;
  border-radius: 12px;
  overflow: hidden;
}
.theme-preview-side {
  width: 26%;
  min-width: 46px;
}
.theme-preview-body {
  flex: 1;
  display: grid;
  align-content: start;
  gap: 8px;
  padding: 8px;
}
.theme-preview-head {
  border: 1px solid;
  border-radius: 8px;
  padding: 5px 8px;
}
.theme-preview-title {
  font-size: 12px;
  font-weight: 600;
}
.theme-preview-card {
  display: grid;
  gap: 8px;
  border: 1px solid;
  border-radius: 8px;
  padding: 8px;
  font-size: 11px;
}
.theme-preview-actions {
  display: flex;
  gap: 6px;
}
.theme-preview-pill {
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 11px;
}
.theme-actions {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
