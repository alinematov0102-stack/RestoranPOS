<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { errorKey } from '@/api/http'
import { publicApi } from '@/api'
import AppIcon from '@/components/AppIcon.vue'
import PasswordField from '@/components/PasswordField.vue'
import { onMounted } from 'vue'
import i18n from '@/i18n'

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const username = ref('')
const password = ref('')
const error = ref('')
const submitting = ref(false)
const loginLogo = ref('/restoran3d-logo.png')
const loginRestaurantName = ref('')
onMounted(() => { publicApi.menu({ lang: ui.lang }).then(({ data }) => { loginLogo.value = data.restaurant?.logo || loginLogo.value; loginRestaurantName.value = data.restaurant?.name || '' }).catch(() => {}) })

async function submit() {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : null
    const home = auth.hasModule(auth.home) || auth.home === 'dashboard' ? auth.home : 'pos'
    router.replace(target && target.startsWith('/') ? target : { name: home })
  } catch (err) {
    const status = err?.response?.status
    error.value = i18n.global.t(status === 403 ? 'login.blocked' : status === 401 ? 'login.error' : errorKey(err))
    password.value = ''
  } finally {
    submitting.value = false
  }
}

function setLang(lang) {
  ui.setLang(lang)
}
</script>

<template>
  <div class="login-page">
    <section class="login-hero">
      <div class="login-brand">
        <img class="login-logo-img" :src="loginLogo" :alt="loginRestaurantName || $t('appName')" />
        <span>{{ loginRestaurantName || $t('appName') }}</span>
      </div>
      <div class="login-copy">
        <h1>{{ $t('appTagline') }}</h1>
        <p>{{ $t('login.subtitle') }}</p>
      </div>
      <div class="login-features">
        <span><AppIcon name="pos" :size="15" /> POS</span>
        <span><AppIcon name="kitchen" :size="15" /> {{ $t('nav.kitchen') }}</span>
        <span><AppIcon name="reports" :size="15" /> {{ $t('nav.reports') }}</span>
        <span><AppIcon name="tables" :size="15" /> QR</span>
      </div>
      <div class="login-tools">
        <div class="segmented">
          <button type="button" :class="{ 'is-active': ui.lang === 'uz' }" @click="setLang('uz')">UZ</button>
          <button type="button" :class="{ 'is-active': ui.lang === 'ru' }" @click="setLang('ru')">RU</button>
          <button type="button" :class="{ 'is-active': ui.lang === 'en' }" @click="setLang('en')">EN</button>
        </div>
        <button class="icon-btn" type="button" @click="ui.toggleTheme()" :aria-label="$t('common.theme')">
          <AppIcon :name="ui.theme === 'dark' ? 'sun' : 'moon'" :size="18" />
        </button>
      </div>
    </section>

    <section class="login-panel">
      <form class="login-card" @submit.prevent="submit">
        <div class="login-lang-mobile">
          <div class="segmented">
            <button type="button" :class="{ 'is-active': ui.lang === 'uz' }" @click="setLang('uz')">UZ</button>
            <button type="button" :class="{ 'is-active': ui.lang === 'ru' }" @click="setLang('ru')">RU</button>
            <button type="button" :class="{ 'is-active': ui.lang === 'en' }" @click="setLang('en')">EN</button>
          </div>
        </div>
        <div class="row" style="justify-content: space-between">
          <h2>{{ $t('login.title') }}</h2>
          <img class="login-card-logo" :src="loginLogo" :alt="loginRestaurantName || $t('appName')" />
        </div>
        <p class="sub">{{ $t('login.subtitle') }}</p>

        <div v-if="error" class="login-error" role="alert">{{ error }}</div>

        <div class="field" style="margin-bottom: 12px">
          <label class="label" for="login-username">{{ $t('login.username') }}</label>
          <input id="login-username" v-model="username" class="input" autocomplete="username" required autofocus />
        </div>
        <div class="field" style="margin-bottom: 18px">
          <label class="label" for="login-password">{{ $t('login.password') }}</label>
          <PasswordField id="login-password" v-model="password" autocomplete="current-password" required />
        </div>

        <button type="submit" class="btn btn-primary btn-block" :disabled="submitting">
          {{ submitting ? $t('login.submitting') : $t('login.submit') }}
        </button>
        <p class="login-hint">{{ $t('login.hint') }}</p>
      </form>
    </section>
  </div>
</template>
