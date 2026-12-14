<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import AppLayout from '../layouts/AppLayout.vue'
import DatePickerField from '../components/DatePickerField.vue'
import PaginationControls from '../components/PaginationControls.vue'
import { currentUser } from '../auth'
import {
  LOG_CATEGORY_OPTIONS,
  LOG_DATE_PRESETS,
  datePresetRange,
  fetchSystemLogs,
  logCategoryMeta,
  systemLogsCsvUrl,
} from '../systemLogs'

const logs = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const activePreset = ref('7d')
const pageSize = 20
let searchTimer = null

const defaultRange = datePresetRange('7d')
const filters = reactive({
  search: '',
  category: '',
  date_from: defaultRange.date_from,
  date_to: defaultRange.date_to,
})

const scopeLabel = computed(() => (
  currentUser.value?.role === 'org_admin'
    ? 'Organization activity'
    : 'Your activity'
))
const scopeDescription = computed(() => (
  currentUser.value?.role === 'org_admin'
    ? 'Showing actions recorded across your organization.'
    : 'Showing actions recorded on your account.'
))
const hasActiveFilters = computed(() => (
  Boolean(filters.search.trim() || filters.category || activePreset.value !== '7d')
))
const csvDownloadUrl = computed(() => systemLogsCsvUrl({
  search: filters.search.trim(),
  category: filters.category,
  date_from: filters.date_from,
  date_to: filters.date_to,
}))

function formatLoggedAt(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function formatRelativeTime(value) {
  if (!value) return ''
  const diffSeconds = Math.floor((Date.now() - new Date(value).getTime()) / 1000)
  if (Number.isNaN(diffSeconds) || diffSeconds < 0) return ''
  if (diffSeconds < 60) return 'Just now'
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)}m ago`
  if (diffSeconds < 86400) return `${Math.floor(diffSeconds / 3600)}h ago`
  if (diffSeconds < 604800) return `${Math.floor(diffSeconds / 86400)}d ago`
  return ''
}

async function loadLogs(targetPage = 1) {
  if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) {
    error.value = 'The start date cannot be after the end date.'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const response = await fetchSystemLogs({
      search: filters.search.trim(),
      category: filters.category,
      date_from: filters.date_from,
      date_to: filters.date_to,
      page: targetPage,
    })
    logs.value = response.results
    total.value = response.count
    page.value = targetPage
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load system logs.'
  } finally {
    loading.value = false
  }
}

function selectPreset(presetId) {
  activePreset.value = presetId
  const range = datePresetRange(presetId)
  filters.date_from = range.date_from
  filters.date_to = range.date_to
  loadLogs(1)
}

function onCustomDateChange() {
  activePreset.value = 'custom'
  loadLogs(1)
}

let resetting = false

function resetFilters() {
  clearTimeout(searchTimer)
  resetting = true
  filters.search = ''
  filters.category = ''
  activePreset.value = '7d'
  const range = datePresetRange('7d')
  filters.date_from = range.date_from
  filters.date_to = range.date_to
  resetting = false
  loadLogs(1)
}

watch(() => filters.search, () => {
  if (resetting) return
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    loadLogs(1)
  }, 300)
})

watch(() => filters.category, () => {
  if (resetting) return
  loadLogs(1)
})

onMounted(() => loadLogs(1))
onUnmounted(() => clearTimeout(searchTimer))
</script>

<template>
  <AppLayout page-title="System Logs">
    <div class="logs-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>System Logs</h1>
          <p>{{ scopeDescription }}</p>
        </div>
        <img src="/illustrations/platform-hero.webp" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <section class="page-card logs-panel platform-data-panel overflow-hidden" aria-label="Activity log">
        <div class="logs-header px-6 py-5 border-b">
          <div class="logs-header-row">
            <div>
              <div class="flex flex-wrap items-center gap-2.5">
                <h2 class="logs-title">Activity Log</h2>
                <span class="logs-scope-pill">{{ scopeLabel }}</span>
              </div>
              <p class="logs-subtitle">Filter by date range, category, user, or IP address.</p>
            </div>
            <div class="logs-header-actions">
              <button type="button" class="btn-secondary" :disabled="loading" @click="loadLogs(page)">
                Refresh
              </button>
              <a :href="csvDownloadUrl" class="btn-primary" download>
                Export CSV
              </a>
            </div>
          </div>

          <div class="logs-presets" role="group" aria-label="Quick date ranges">
            <button
              v-for="preset in LOG_DATE_PRESETS"
              :key="preset.id"
              type="button"
              class="logs-preset-btn"
              :class="{ active: activePreset === preset.id }"
              :aria-pressed="activePreset === preset.id"
              :disabled="loading"
              @click="selectPreset(preset.id)"
            >
              {{ preset.label }}
            </button>
          </div>

          <form class="logs-filters" @submit.prevent="loadLogs(1)">
            <label class="logs-filter-field logs-filter-search">
              Search
              <input
                v-model="filters.search"
                type="search"
                placeholder="Search user, activity, or IP address…"
              >
            </label>
            <label class="logs-filter-field">
              Category
              <select v-model="filters.category" aria-label="Filter by category">
                <option v-for="option in LOG_CATEGORY_OPTIONS" :key="option.value || 'all'" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </label>
            <div class="logs-filter-field">
              <label for="logs-date-from">From</label>
              <DatePickerField id="logs-date-from" v-model="filters.date_from" :max="filters.date_to || undefined" placeholder="Any start date" aria-label="Logs from date" @change="onCustomDateChange" />
            </div>
            <div class="logs-filter-field">
              <label for="logs-date-to">To</label>
              <DatePickerField id="logs-date-to" v-model="filters.date_to" :min="filters.date_from || undefined" placeholder="Any end date" aria-label="Logs to date" @change="onCustomDateChange" />
            </div>
            <div class="logs-filter-reset">
              <button type="button" class="btn-secondary w-full justify-center" :disabled="loading || !hasActiveFilters" @click="resetFilters">
                Reset
              </button>
            </div>
          </form>

          <div v-if="error" class="mt-4 flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">
            <span>{{ error }}</span>
            <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="error = ''">Dismiss</button>
          </div>
        </div>

        <div class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table logs-table w-full text-sm">
            <thead>
              <tr>
                <th class="text-left px-6 py-3">Category</th>
                <th class="text-left px-6 py-3">User</th>
                <th class="text-left px-6 py-3">Activity</th>
                <th class="text-left px-6 py-3">IP Address</th>
                <th class="text-left px-6 py-3">Logged At</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="5" class="px-6 py-10 text-center text-gray-400" role="status">Loading system logs…</td>
              </tr>
              <tr v-else-if="!logs.length">
                <td colspan="5" class="px-6 py-12 text-center">
                  <p class="text-sm font-semibold text-navy">No activity logs found for this filter</p>
                  <p class="mt-1 text-xs text-gray-500">Try expanding the date range or clearing the search and category filter.</p>
                  <div class="mt-4 flex flex-wrap justify-center gap-2">
                    <button v-if="activePreset !== 'all'" type="button" class="btn-secondary" @click="selectPreset('all')">Show all time</button>
                    <button v-if="hasActiveFilters" type="button" class="btn-secondary" @click="resetFilters">Reset filters</button>
                  </div>
                </td>
              </tr>
              <tr v-for="log in logs" v-else :key="log.id">
                <td data-label="Category" class="px-6 py-3.5 whitespace-nowrap">
                  <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold" :class="logCategoryMeta(log.category).badgeClass">
                    {{ logCategoryMeta(log.category).label }}
                  </span>
                </td>
                <td data-label="User" data-primary class="px-6 py-3.5">
                  <p class="font-semibold text-navy">{{ log.user_name }}</p>
                  <p class="text-xs text-gray-400">@{{ log.username }}<template v-if="log.organization_name"> · {{ log.organization_name }}</template></p>
                </td>
                <td data-label="Activity" class="px-6 py-3.5 logs-activity-cell">{{ log.activity }}</td>
                <td data-label="IP Address" class="px-6 py-3.5 text-gray-400 font-mono text-xs whitespace-nowrap">{{ log.ip_address || '—' }}</td>
                <td data-label="Logged At" class="px-6 py-3.5 whitespace-nowrap">
                  <span class="block text-sm text-navy">{{ formatLoggedAt(log.logged_at) }}</span>
                  <span v-if="formatRelativeTime(log.logged_at)" class="block text-xs text-gray-400">{{ formatRelativeTime(log.logged_at) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <PaginationControls
          class="platform-pagination"
          :page="page"
          :count="total"
          :page-size="pageSize"
          :disabled="loading"
          @change="loadLogs"
        />
      </section>
    </div>
  </AppLayout>
</template>
