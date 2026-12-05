<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { publicApi } from '@/api'
import { errorKey } from '@/api/http'
import { useUiStore } from '@/stores/ui'
import { todayISO } from '@/utils/format'
import AppIcon from '@/components/AppIcon.vue'
import PublicHeader from '@/components/PublicHeader.vue'
import AtmosphereBg from '@/components/AtmosphereBg.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const route = useRoute()
const t = (key) => i18n.global.t(key)
const form = ref({
  name: '',
  phone: '',
  email: '',
  date: todayISO(),
  time: '18:00',
  guests: 2,
  note: '',
})
const submitting = ref(false)
const created = ref(null)
const minDate = todayISO()

function validate() {
  if (!form.value.name.trim()) return t('public.validationName')
  if (form.value.phone.replace(/\D/g, '').length < 7) return t('public.validationPhone')
  if (!form.value.date) return t('public.validationDate')
  if (!form.value.time) return t('public.validationDate')
  return ''
}

async function submit() {
  if (submitting.value) return
  const validation = validate()
  if (validation) return ui.toast(validation, 'error')
  submitting.value = true
  try {
    const payload = {
      name: form.value.name.trim(),
      phone: form.value.phone.trim(),
      email: form.value.email.trim(),
      date: form.value.date,
      time: form.value.time,
      guests: Number(form.value.guests),
      note: form.value.note.trim(),
    }
    // The backend needs the slug to attach the booking to this restaurant.
    if (route.query.slug) payload.slug = String(route.query.slug)
    const { data } = await publicApi.reserve(payload)
    created.value = data
  } catch (err) {
    ui.toast(t(errorKey(err)), 'error')
  } finally {
    submitting.value = false
  }
}

function again() {
  created.value = null
  form.value = { name: '', phone: '', email: '', date: todayISO(), time: '18:00', guests: 2, note: '' }
}
</script>

<template>
  <div class="menu-page">
    <AtmosphereBg />
    <PublicHeader :title="$t('public.reservationTitle')" :subtitle="$t('public.reservationSubtitle')" />

    <main class="public-page public-page-narrow">
      <section v-if="created" class="public-success">
        <span class="public-success-mark"><AppIcon name="check" :size="26" /></span>
        <h2>{{ $t('public.reservationSuccessTitle') }}</h2>
        <p>{{ $t('public.reservationSuccessHint') }}</p>
        <div class="public-success-grid">
          <div><small>{{ $t('public.reservationName') }}</small><strong>{{ created.name }}</strong></div>
          <div><small>{{ $t('public.reservationDate') }}</small><strong>{{ created.date }}</strong></div>
          <div><small>{{ $t('public.reservationTime') }}</small><strong>{{ String(created.time).slice(0, 5) }}</strong></div>
          <div><small>{{ $t('public.reservationGuests') }}</small><strong>{{ created.guests }}</strong></div>
        </div>
        <div class="public-success-actions">
          <button class="btn btn-secondary" type="button" @click="again">{{ $t('public.newReservation') }}</button>
          <RouterLink class="btn btn-primary" to="/menu">{{ $t('public.viewMenu') }}</RouterLink>
        </div>
      </section>

      <section v-else class="public-form-card">
        <h2>{{ $t('public.reservationFormTitle') }}</h2>
        <p class="muted small">{{ $t('public.reservationFormHint') }}</p>
        <div class="public-form-grid">
          <label class="field">
            <span class="label">{{ $t('public.reservationName') }}</span>
            <input v-model="form.name" class="input" :placeholder="$t('public.namePlaceholder')" autocomplete="name" />
          </label>
          <label class="field">
            <span class="label">{{ $t('public.reservationPhone') }}</span>
            <input v-model="form.phone" class="input" inputmode="tel" :placeholder="$t('public.phonePlaceholder')" autocomplete="tel" />
          </label>
          <label class="field">
            <span class="label">{{ $t('public.reservationEmail') }}</span>
            <input v-model="form.email" class="input" type="email" autocomplete="email" />
          </label>
          <label class="field">
            <span class="label">{{ $t('public.reservationGuests') }}</span>
            <select v-model="form.guests" class="select">
              <option v-for="count in 12" :key="count" :value="count">{{ count }}</option>
            </select>
          </label>
          <label class="field">
            <span class="label">{{ $t('public.reservationDate') }}</span>
            <input v-model="form.date" class="input" type="date" :min="minDate" />
          </label>
          <label class="field">
            <span class="label">{{ $t('public.reservationTime') }}</span>
            <input v-model="form.time" class="input" type="time" min="09:00" max="23:30" step="900" />
          </label>
          <label class="field span-2">
            <span class="label">{{ $t('public.reservationNote') }}</span>
            <textarea v-model="form.note" class="textarea" rows="3" />
          </label>
        </div>
        <button class="btn btn-primary btn-block" type="button" :disabled="submitting" @click="submit">
          {{ submitting ? $t('public.reservationSending') : $t('public.reservationSubmit') }}
        </button>
      </section>
    </main>

    <footer class="menu-foot">{{ $t('public.poweredBy') }}</footer>
  </div>
</template>
