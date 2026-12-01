<script setup>
import { onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { subscriptionApi } from '@/api'
import { errorKey } from '@/api/http'
import PageHeader from '@/components/PageHeader.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)
const topics = ref([])
const loading = ref(true)

function text(value) {
  if (!value) return ''
  return value[ui.lang] || value.uz || value.ru || value.en || ''
}

onMounted(async () => {
  try {
    const { data } = await subscriptionApi.help()
    topics.value = data.topics || []
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div>
    <PageHeader :title="$t('help.title')" :subtitle="$t('help.subtitle')" />

    <div v-if="loading" class="card"><div class="empty-state">{{ $t('common.loading') }}</div></div>
    <div v-else class="grid" style="gap: 16px">
      <section v-for="topic in topics" :key="topic.id" class="card">
        <div class="card-head"><h2 class="card-title">{{ text(topic.title) }}</h2></div>
        <div class="card-body">
          <p>{{ text(topic.body) }}</p>
        </div>
      </section>
      <section class="card">
        <div class="card-head"><h2 class="card-title">{{ $t('help.deployTitle') }}</h2></div>
        <div class="card-body">
          <p>{{ $t('help.deployBody') }}</p>
        </div>
      </section>
      <div v-if="!topics.length" class="card"><div class="empty-state">{{ $t('help.empty') }}</div></div>
    </div>
  </div>
</template>
