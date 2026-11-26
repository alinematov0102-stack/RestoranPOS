<script setup>
import { onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { systemApi } from '@/api'
import { errorKey, downloadWithAuth } from '@/api/http'
import { dateTime } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import AppIcon from '@/components/AppIcon.vue'
import i18n from '@/i18n'

const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const backups = ref([])
const loading = ref(true)
const creating = ref(false)

function size(bytes) {
  const value = Number(bytes || 0)
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(2)} MB`
}

async function load() {
  loading.value = true
  try {
    const { data } = await systemApi.backups()
    backups.value = data.results || data
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

async function create() {
  if (creating.value) return
  creating.value = true
  try {
    await systemApi.createBackup()
    ui.toast(t('backup.created'), 'success')
    load()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    creating.value = false
  }
}

async function download(backup) {
  try {
    await downloadWithAuth(systemApi.backupUrl(backup.name), backup.name)
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('backup.title')" :subtitle="$t('backup.subtitle')">
      <template #actions>
        <button class="btn btn-primary" type="button" :disabled="creating" @click="create">
          <AppIcon name="backup" :size="16" /> {{ creating ? $t('common.loading') : $t('backup.create') }}
        </button>
      </template>
    </PageHeader>

    <div class="info-box" style="margin-bottom: 12px">{{ $t('backup.hint') }}</div>

    <section class="card">
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>{{ $t('common.name') }}</th>
              <th>{{ $t('backup.date') }}</th>
              <th>{{ $t('backup.size') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="4" class="empty-state">{{ $t('common.loading') }}</td></tr>
            <tr v-else-if="!backups.length"><td colspan="4" class="empty-state">{{ $t('backup.empty') }}</td></tr>
            <tr v-for="backup in backups" v-else :key="backup.name">
              <td class="cell-main">{{ backup.name }}</td>
              <td class="muted small">{{ dateTime(backup.created_at, ui.lang) }}</td>
              <td>{{ size(backup.size) }}</td>
              <td>
                <div class="table-actions">
                  <button class="btn btn-secondary btn-sm" type="button" @click="download(backup)">
                    <AppIcon name="download" :size="14" /> {{ $t('backup.download') }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="note-box mt">{{ $t('backup.warning') }}</div>
    <p class="hint mt-sm">{{ $t('backup.autoHint') }}</p>
    <p class="hint">{{ $t('backup.imagesHint') }}</p>
  </div>
</template>
