<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { systemApi } from '@/api'
import { errorKey } from '@/api/http'
import { dateTime, debounce } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const logs = ref([])
const count = ref(0)
const page = ref(1)
const pageSize = 30
const search = ref('')
const loading = ref(true)

const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (search.value.trim()) params.search = search.value.trim()
    const { data } = await systemApi.audit(params)
    logs.value = data.results || []
    count.value = data.count ?? logs.value.length
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

const searchDebounced = debounce(() => {
  page.value = 1
  load()
}, 350)
watch(search, searchDebounced)
watch(page, load)

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('audit.title')" :subtitle="$t('audit.subtitle')" />

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="16" />
        <input v-model="search" class="input" :placeholder="$t('audit.searchPlaceholder')" />
      </div>
      <span class="spacer" />
      <span class="muted small">{{ count }}</span>
    </div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('audit.date') }}</th>
              <th>{{ $t('audit.actor') }}</th>
              <th>{{ $t('audit.action') }}</th>
              <th>{{ $t('audit.entity') }}</th>
              <th>{{ $t('audit.ip') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="5" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!logs.length"><td colspan="5" class="empty-state">{{ $t('audit.empty') }}</td></tr>
            <tr v-for="log in logs" v-else :key="log.id">
              <td class="muted small">{{ dateTime(log.created_at, ui.lang) }}</td>
              <td>{{ log.actor_name || '—' }}</td>
              <td><span class="badge">{{ log.action }}</span></td>
              <td>{{ log.entity }}{{ log.entity_id ? ` #${log.entity_id}` : '' }}</td>
              <td class="muted small">{{ log.ip || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pagination">
        <span>{{ $t('common.page') }} {{ page }} {{ $t('common.of') }} {{ pages }}</span>
        <div class="pagination-actions">
          <button class="btn btn-secondary btn-sm" type="button" :disabled="page <= 1" @click="page -= 1">{{ $t('common.back') }}</button>
          <button class="btn btn-secondary btn-sm" type="button" :disabled="page >= pages" @click="page += 1">{{ $t('common.next') }}</button>
        </div>
      </div>
    </section>
  </div>
</template>
