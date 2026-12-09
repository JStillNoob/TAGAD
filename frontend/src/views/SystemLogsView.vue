<script setup>
import { onMounted, reactive, ref } from 'vue'
import PaginationControls from '../components/PaginationControls.vue'
import AppLayout from '../layouts/AppLayout.vue'
import { fetchSystemLogs } from '../systemLogs'

const logs = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const now = new Date()
const today = [
  now.getFullYear(),
  String(now.getMonth() + 1).padStart(2, '0'),
  String(now.getDate()).padStart(2, '0'),
].join('-')
const filters = reactive({ search: '', date_from: today, date_to: today })
const pageSize = 20

function formatLoggedAt(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

async function loadLogs(targetPage = 1) {
  loading.value = true
  error.value = ''
  try {
    const response = await fetchSystemLogs({
      search: filters.search.trim(),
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

function applyFilters() {
  if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) {
    error.value = 'The start date cannot be after the end date.'
    return
  }
  loadLogs(1)
}

function clearFilters() {
  filters.search = ''
  filters.date_from = today
  filters.date_to = today
  loadLogs(1)
}

onMounted(() => loadLogs())
</script>

<template>
  <AppLayout page-title="System Logs">
    <div class="space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>System Logs</h1>
          <p>Review recorded account and classroom activity across your permitted scope.</p>
        </div>
        <img src="/illustrations/platform-hero.png" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <section class="platform-data-panel page-card" aria-label="Activity log">
        <form class="platform-filter-panel grid-cols-1 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_165px_165px_auto]" @submit.prevent="applyFilters">
          <label class="platform-filter-field md:col-span-2 xl:col-span-1">
            <span>User, activity, or IP address</span>
            <span class="platform-search-field">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></svg>
              <input
                v-model="filters.search"
                type="search"
                placeholder="Search logs…"
              >
            </span>
          </label>
          <label class="platform-filter-field">
            <span>From</span>
            <input v-model="filters.date_from" type="date" class="min-h-12 w-full rounded-[14px] border border-gray-300 px-3.5 text-sm">
          </label>
          <label class="platform-filter-field">
            <span>To</span>
            <input v-model="filters.date_to" type="date" class="min-h-12 w-full rounded-[14px] border border-gray-300 px-3.5 text-sm">
          </label>
          <div class="md:col-span-2 xl:col-span-1 flex flex-wrap justify-end gap-2">
            <button type="button" class="btn-secondary disabled:opacity-50" :disabled="loading" @click="clearFilters">Clear</button>
            <button type="submit" class="btn-primary disabled:opacity-50" :disabled="loading">Apply filters</button>
          </div>
          <p v-if="error" class="md:col-span-2 xl:col-span-4 text-sm text-red-600" role="alert">{{ error }}</p>
        </form>

        <div class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table w-full text-sm">
            <thead>
              <tr>
                <th class="text-left px-6 py-3">User</th>
                <th class="text-left px-6 py-3">Activity</th>
                <th class="text-left px-6 py-3">IP Address</th>
                <th class="text-left px-6 py-3">Logged At</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="4" class="px-6 py-10 text-center text-gray-400" role="status">Loading system logs…</td>
              </tr>
              <tr v-else-if="!logs.length">
                <td colspan="4" class="px-6 py-10 text-center text-gray-400">No system logs match the selected filters.</td>
              </tr>
              <tr v-for="log in logs" v-else :key="log.id">
                <td data-label="User" data-primary class="px-6 py-3.5">
                  <p class="font-medium text-navy">{{ log.user_name }}</p>
                  <p class="text-xs text-gray-400">@{{ log.username }}<template v-if="log.organization_name"> · {{ log.organization_name }}</template></p>
                </td>
                <td data-label="Activity" class="px-6 py-3.5 text-gray-600">{{ log.activity }}</td>
                <td data-label="IP address" class="px-6 py-3.5 text-gray-400 font-mono text-xs">{{ log.ip_address || '-' }}</td>
                <td data-label="Logged at" class="px-6 py-3.5 text-gray-500 whitespace-nowrap">{{ formatLoggedAt(log.logged_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <PaginationControls v-if="!loading && total" class="platform-pagination" :page="page" :count="total" :page-size="pageSize" :disabled="loading" @change="loadLogs" />
      </section>
    </div>
  </AppLayout>
</template>
