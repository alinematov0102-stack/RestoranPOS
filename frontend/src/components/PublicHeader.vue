<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useUiStore } from '@/stores/ui'
import AppIcon from '@/components/AppIcon.vue'

const props = defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  logo: { type: String, default: '' },
})

const route = useRoute()
const ui = useUiStore()
const menuLink = computed(() => (route.name === 'public-menu' ? route.fullPath : '/menu'))

function setLang(lang) {
  ui.setLang(lang)
}
</script>

<template>
  <header class="menu-header">
    <div class="menu-header-inner">
      <RouterLink class="public-logo-link" to="/menu" aria-label="Restoran3D"><img class="public-logo" :src="props.logo || '/restoran3d-logo.png'" alt="Restoran logo" /></RouterLink>
      <div class="public-brand">
        <div class="menu-title">{{ props.title || $t('appName') }}</div>
        <div class="menu-sub">{{ props.subtitle }}</div>
      </div>
      <nav class="public-nav">
        <RouterLink :to="menuLink">{{ $t('public.navMenu') }}</RouterLink>
        <RouterLink to="/my-orders">{{ $t('public.navOrders') }}</RouterLink>
        <RouterLink to="/reserve">{{ $t('public.navReserve') }}</RouterLink>
      </nav>
      <div class="menu-tools">
        <div class="segmented">
          <button type="button" :class="{ 'is-active': ui.lang === 'uz' }" @click="setLang('uz')">UZ</button>
          <button type="button" :class="{ 'is-active': ui.lang === 'ru' }" @click="setLang('ru')">RU</button>
          <button type="button" :class="{ 'is-active': ui.lang === 'en' }" @click="setLang('en')">EN</button>
        </div>
        <button class="icon-btn" type="button" @click="ui.toggleTheme()" :aria-label="$t('common.theme')">
          <AppIcon :name="ui.theme === 'dark' ? 'sun' : 'moon'" :size="18" />
        </button>
      </div>
    </div>
  </header>
</template>
