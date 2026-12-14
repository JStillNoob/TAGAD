<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppLayout from '../layouts/AppLayout.vue'
import AppConfirmDialog from '../components/AppConfirmDialog.vue'
import DatePickerField from '../components/DatePickerField.vue'
import PaginationControls from '../components/PaginationControls.vue'
import SearchableSelectField from '../components/SearchableSelectField.vue'
import SessionTiming from '../components/SessionTiming.vue'
import {
  REPORT_DATE_PRESETS,
  REPORT_FORMAT_OPTIONS,
  deleteReport,
  fetchReportOptions,
  fetchReportSummary,
  fetchReports,
  generateReport,
  reportDatePresetRange,
  reportPreviewUrl,
  resolveReportSummary,
} from '../reports'
import { lessonState, meetingOutcome } from '../sessionLabels'
import { useConfirmation } from '../useConfirmation'

const route = useRoute()
const reports = ref([])
const reportCount = ref(0)
const reportPage = ref(1)
const pageSize = 20
const summary = ref({ total: 0, pdf_count: 0, csv_count: 0, latest_session_date: null })
const sessions = ref([])
const optionCount = ref(0)
const optionPage = ref(1)
const optionSearch = ref('')
const selectedSessionId = ref('')
const loading = ref(true)
const optionsLoading = ref(false)
const generating = ref('')
const error = ref('')
const filterError = ref('')
const success = ref('')
const createdReport = ref(null)
const activePreset = ref('all')
const filters = reactive({
  search: '',
  report_type: '',
  date_from: '',
  date_to: '',
})
let reportSearchTimer = null
let optionSearchTimer = null
let resettingFilters = false
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

const selectedSessionRecord = ref(null)
const selectedSession = computed(() => (
  sessions.value.find(session => String(session.id) === String(selectedSessionId.value))
  || (selectedSessionRecord.value && String(selectedSessionRecord.value.id) === String(selectedSessionId.value) ? selectedSessionRecord.value : null)
))
const sessionOptions = computed(() => sessions.value.map((session) => ({
  value: String(session.id),
  label: sessionLabel(session),
})))
const selectedSessionLabel = computed(() => (selectedSession.value ? sessionLabel(selectedSession.value) : ''))
watch(
  () => [selectedSessionId.value, sessions.value],
  () => {
    const match = sessions.value.find((session) => String(session.id) === String(selectedSessionId.value))
    if (match) selectedSessionRecord.value = match
    else if (!selectedSessionId.value) selectedSessionRecord.value = null
  },
  { immediate: true },
)
const hasActiveFilters = computed(() => (
  Boolean(filters.search.trim() || filters.report_type || filters.date_from || filters.date_to)
))
const summaryCards = computed(() => [
  { label: 'Total Reports', value: summary.value.total, hint: 'Saved in library', icon: 'M4 6h16M4 12h16M4 18h10' },
  { label: 'Polished PDFs', value: summary.value.pdf_count, hint: 'Presentation-ready files', icon: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6m-6 4h6' },
  { label: 'Raw CSV Exports', value: summary.value.csv_count, hint: 'Spreadsheet data files', icon: 'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4' },
  { label: 'Latest Session', value: formatDate(summary.value.latest_session_date), hint: 'Most recent reported date', date: true, icon: 'M5 5h14v15H5z M8 3v4m8-4v4M5 10h14m-9 4h4' },
])

function formatDate(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))
}

function formatDateTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

function sessionLabel(session) {
  return `${session.subject_code} — ${session.subject_name} · ${session.classroom} · ${formatDate(session.session_date)} · Class #${session.id} · ${meetingOutcome(session)}`
}

function formatStyle(format) {
  return format === 'PDF'
    ? { bg: 'var(--primary-tint)', color: 'var(--primary-dark)' }
    : { bg: 'color-mix(in srgb, var(--state-attentive) 13%, var(--card))', color: 'var(--primary-dark)' }
}

function fieldError(requestError) {
  const first = Object.values(requestError.fields || {}).flat()[0]
  return first || requestError.message || 'Unable to generate the report.'
}

function currentReportQuery(page = reportPage.value) {
  return {
    page,
    search: filters.search.trim(),
    report_type: filters.report_type,
    date_from: filters.date_from,
    date_to: filters.date_to,
  }
}

async function fetchFilteredReports(page = reportPage.value, { refreshSummary = false } = {}) {
  if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) {
    filterError.value = 'The start date cannot be after the end date.'
    return
  }
  loading.value = true
  filterError.value = ''
  try {
    const [reportData, summaryData] = await Promise.all([
      fetchReports(currentReportQuery(page)),
      refreshSummary ? fetchReportSummary().catch(() => null) : Promise.resolve(null),
    ])
    reports.value = reportData.results
    reportCount.value = reportData.count
    reportPage.value = page
    if (summaryData) summary.value = resolveReportSummary(summaryData)
    else if (refreshSummary) summary.value = resolveReportSummary(reportData)
  } catch (requestError) {
    filterError.value = requestError.message || 'Unable to load reports.'
  } finally {
    loading.value = false
  }
}

async function loadOptions(page = optionPage.value) {
  optionsLoading.value = true
  try {
    const data = await fetchReportOptions({
      page,
      search: optionSearch.value.trim(),
      ...(optionSearch.value.trim() ? {} : (selectedSessionId.value ? { selected: selectedSessionId.value } : {})),
    })
    optionPage.value = page
    optionCount.value = data.count
    sessions.value = data.results
    if (!selectedSessionId.value && sessions.value.length) {
      selectedSessionId.value = String(sessions.value[0].id)
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load completed sessions.'
  } finally {
    optionsLoading.value = false
  }
}

async function loadPage(page = reportPage.value) {
  loading.value = true
  error.value = ''
  filterError.value = ''
  const requestedSession = typeof route.query.session === 'string' ? route.query.session.trim() : ''
  try {
    const [reportData, sessionData, summaryData] = await Promise.all([
      fetchReports(currentReportQuery(page)),
      fetchReportOptions({
        page: optionPage.value,
        search: optionSearch.value.trim(),
        ...(requestedSession ? { selected: requestedSession } : {}),
      }),
      fetchReportSummary().catch(() => null),
    ])
    reports.value = reportData.results
    reportCount.value = reportData.count
    reportPage.value = page
    summary.value = resolveReportSummary(summaryData || reportData)
    sessions.value = sessionData.results
    optionCount.value = sessionData.count
    if (requestedSession && sessions.value.some((item) => String(item.id) === requestedSession)) {
      selectedSessionId.value = requestedSession
    } else if (!selectedSessionId.value && sessions.value.length) {
      selectedSessionId.value = String(sessions.value[0].id)
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load reports.'
  } finally {
    loading.value = false
  }
}

function selectPreset(presetId) {
  activePreset.value = presetId
  const range = reportDatePresetRange(presetId)
  filters.date_from = range.date_from
  filters.date_to = range.date_to
  fetchFilteredReports(1)
}

function onCustomDateChange() {
  activePreset.value = 'custom'
  fetchFilteredReports(1)
}

function resetFilters() {
  clearTimeout(reportSearchTimer)
  resettingFilters = true
  filters.search = ''
  filters.report_type = ''
  filters.date_from = ''
  filters.date_to = ''
  activePreset.value = 'all'
  resettingFilters = false
  fetchFilteredReports(1)
}

async function createReport(reportType) {
  if (!selectedSessionId.value || generating.value) return
  generating.value = reportType
  error.value = ''
  success.value = ''
  createdReport.value = null
  try {
    const created = await generateReport(Number(selectedSessionId.value), reportType)
    createdReport.value = created
    reportPage.value = 1
    await fetchFilteredReports(1, { refreshSummary: true })
    success.value = reportType === 'pdf'
      ? 'Polished PDF report generated successfully.'
      : 'Raw CSV data generated successfully.'
  } catch (requestError) {
    error.value = fieldError(requestError)
  } finally {
    generating.value = ''
  }
}

async function removeReport(report) {
  const confirmed = await requestConfirmation({
    title: 'Delete generated report?',
    description: `${report.file_name} will be deleted. The classroom session and analytics stay available, so this report can be generated again.`,
    confirmLabel: 'Delete report',
  })
  if (!confirmed) return
  error.value = ''
  filterError.value = ''
  try {
    await deleteReport(report.id)
    if (createdReport.value?.id === report.id) createdReport.value = null
    const remaining = Math.max(0, reportCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(remaining / pageSize))
    await fetchFilteredReports(Math.min(reportPage.value, finalPage), { refreshSummary: true })
    success.value = 'Generated report deleted. The classroom session and analytics were preserved.'
  } catch (requestError) {
    error.value = requestError.message || 'Unable to delete the report.'
  }
}

watch(() => filters.search, () => {
  if (resettingFilters) return
  clearTimeout(reportSearchTimer)
  reportSearchTimer = setTimeout(() => {
    fetchFilteredReports(1)
  }, 300)
})

watch(() => filters.report_type, () => {
  if (resettingFilters) return
  fetchFilteredReports(1)
})

watch(optionSearch, () => {
  clearTimeout(optionSearchTimer)
  optionSearchTimer = setTimeout(() => {
    loadOptions(1)
  }, 300)
})

onMounted(() => loadPage(1))
onUnmounted(() => {
  clearTimeout(reportSearchTimer)
  clearTimeout(optionSearchTimer)
})
</script>

<template>
  <AppLayout page-title="Reports">
    <div class="reports-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Reports</h1>
          <p>Generate polished PDF reports with Session Summary, Slide-by-Slide Breakdown, and Teaching Recommendations, or export raw CSV data for closed class meetings.</p>
        </div>
        <img src="/illustrations/organizations.webp" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <section aria-label="Report summary" class="classes-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4">
        <div v-for="card in summaryCards" :key="card.label" class="stat-card classes-stat-card report-summary-card">
          <span class="classes-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="card.icon" /></svg>
          </span>
          <div>
            <p>{{ card.label }}</p>
            <strong class="text-right"><span :class="{ 'report-summary-date': card.date }">{{ card.value }}</span></strong>
            <small>{{ card.hint }}</small>
          </div>
        </div>
      </section>

      <section class="platform-data-panel page-card overflow-hidden" aria-label="Report generator and history">
        <div class="border-b border-gray-200 p-6">
          <div class="flex flex-col xl:flex-row xl:items-end justify-between gap-4">
            <div class="flex-1 min-w-0">
              <div class="reports-picker-label">
                <label for="reports-session-combobox">Closed class meeting</label>
                <SearchableSelectField
                  id="reports-session-combobox"
                  v-model="selectedSessionId"
                  v-model:search="optionSearch"
                  :options="sessionOptions"
                  :selected-label-fallback="selectedSessionLabel"
                  remote
                  :loading="optionsLoading"
                  :disabled="loading || Boolean(generating) || (!sessions.length && !optionSearch.trim())"
                  placeholder="No closed class meetings available"
                  search-placeholder="Find closed class meeting (subject, room, or teacher)…"
                  :empty-label="optionSearch.trim() ? 'No closed meetings match your search.' : 'No closed class meetings available.'"
                  aria-label="Find closed class meeting"
                >
                  <template v-if="optionCount > pageSize" #footer>
                    <PaginationControls
                      class="border-t-0 p-0"
                      :page="optionPage"
                      :count="optionCount"
                      :page-size="pageSize"
                      :disabled="loading || optionsLoading || Boolean(generating)"
                      @change="loadOptions"
                    />
                  </template>
                </SearchableSelectField>
              </div>
            </div>

            <div class="flex flex-col sm:flex-row gap-2.5 shrink-0">
              <button type="button" class="btn-primary justify-center disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('pdf')">
                <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z" /></svg>
                {{ generating === 'pdf' ? 'Building PDF…' : 'Generate PDF' }}
              </button>
              <button type="button" class="btn-secondary justify-center disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('csv')">
                <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5M16.5 12 12 16.5m0 0L7.5 12m4.5 4.5V3" /></svg>
                {{ generating === 'csv' ? 'Building CSV…' : 'Export CSV' }}
              </button>
            </div>
          </div>

          <div v-if="selectedSession" class="app-review-summary mt-4" aria-label="Selected report meeting summary">
            <span><span class="app-review-summary-label">Subject:</span> <strong>{{ selectedSession.subject_code }}</strong> ({{ selectedSession.subject_name }})</span>
            <span><span class="app-review-summary-label">Room:</span> <strong>{{ selectedSession.classroom }}</strong></span>
            <span><span class="app-review-summary-label">Date:</span> <strong>{{ formatDate(selectedSession.session_date) }}</strong></span>
            <span><span class="app-review-summary-label">Outcome:</span> <strong>{{ meetingOutcome(selectedSession) }}</strong></span>
          </div>
          <p v-else-if="!loading" class="mt-3 text-xs text-gray-500">Each report covers one closed meeting, including classes saved for later. Complete a classroom session to enable PDF and CSV generation.</p>

          <div v-if="error" class="mt-4 flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">
            <span>{{ error }}</span>
            <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="error = ''">Dismiss</button>
          </div>
          <div v-if="success" class="reports-success-banner mt-4" role="status" aria-live="polite">
            <div>
              <p class="text-sm font-semibold">{{ success }}</p>
              <p v-if="createdReport" class="mt-0.5 text-xs">{{ createdReport.subject_code }} · {{ createdReport.file_name }}</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <a v-if="createdReport && reportPreviewUrl(createdReport)" :href="reportPreviewUrl(createdReport)" target="_blank" rel="noopener" class="btn-secondary">Preview PDF</a>
              <a v-if="createdReport?.download_url" :href="createdReport.download_url" download class="btn-primary">Download now</a>
              <RouterLink v-if="createdReport" class="btn-secondary" :to="{ path: '/analytics', query: { session: createdReport.session } }">View Analytics</RouterLink>
              <button type="button" class="text-xs font-semibold underline px-2 py-1" @click="success = ''; createdReport = null">Dismiss</button>
            </div>
          </div>
        </div>

        <div class="logs-header px-6 py-5 border-b">
          <div class="logs-header-row">
            <div>
              <h2 class="logs-title">Generated Reports</h2>
              <p class="logs-subtitle">Filter by class date, format, or keyword. Only sessions available to your account are shown.</p>
            </div>
            <div class="logs-header-actions">
              <button type="button" class="btn-secondary" :disabled="loading" @click="fetchFilteredReports(reportPage, { refreshSummary: true })">Refresh</button>
            </div>
          </div>

          <div class="logs-presets" role="group" aria-label="Quick session date ranges">
            <button
              v-for="preset in REPORT_DATE_PRESETS"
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

          <form class="logs-filters" @submit.prevent="fetchFilteredReports(1)">
            <label class="logs-filter-field logs-filter-search">
              Search
              <input
                v-model="filters.search"
                type="search"
                placeholder="Search subject, room, or generated by…"
              >
            </label>
            <label class="logs-filter-field">
              Format
              <select v-model="filters.report_type" aria-label="Filter by format">
                <option v-for="option in REPORT_FORMAT_OPTIONS" :key="option.value || 'all'" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </label>
            <div class="logs-filter-field">
              <label for="reports-date-from">Class From</label>
              <DatePickerField id="reports-date-from" v-model="filters.date_from" :max="filters.date_to || undefined" placeholder="Any start date" aria-label="Class from date" @change="onCustomDateChange" />
            </div>
            <div class="logs-filter-field">
              <label for="reports-date-to">Class To</label>
              <DatePickerField id="reports-date-to" v-model="filters.date_to" :min="filters.date_from || undefined" placeholder="Any end date" aria-label="Class to date" @change="onCustomDateChange" />
            </div>
            <div class="logs-filter-reset">
              <button type="button" class="btn-secondary w-full justify-center" :disabled="loading || !hasActiveFilters" @click="resetFilters">
                Reset
              </button>
            </div>
          </form>

          <p v-if="filterError" class="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ filterError }}</p>
        </div>

        <div v-if="loading" class="p-12 text-center text-sm text-gray-400" role="status">Loading reports…</div>
        <div v-else-if="filterError && !reports.length" class="p-12 text-center">
          <p class="text-sm text-red-600">{{ filterError }}</p>
          <button type="button" class="btn-secondary mt-4" @click="fetchFilteredReports(1)">Try again</button>
        </div>
        <div v-else-if="!reports.length" class="p-12 text-center">
          <h3 class="font-semibold text-navy">{{ hasActiveFilters ? 'No reports match these filters' : 'No reports generated yet' }}</h3>
          <p class="text-sm text-gray-400 mt-2">
            {{ hasActiveFilters ? 'Try widening the class date range or resetting your search and format filters.' : 'Choose a completed session above and generate your first polished PDF.' }}
          </p>
          <button v-if="hasActiveFilters" type="button" class="btn-secondary mt-4" @click="resetFilters">Reset filters</button>
        </div>
        <div v-else class="overflow-x-auto responsive-data-scroll">
          <table class="app-data-table responsive-data-table logs-table w-full text-sm">
            <thead>
              <tr>
                <th v-for="heading in ['Report', 'Class', 'Generated', 'Actions']" :key="heading" class="text-left px-6 py-3" :class="heading === 'Actions' ? 'text-right' : ''">{{ heading }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="report in reports" :key="report.id">
                <td class="px-6 py-3.5" data-label="Report" data-primary>
                  <p class="font-semibold text-navy">{{ report.report_name }}</p>
                  <span class="inline-block mt-1 px-2 py-0.5 rounded-full text-xs font-semibold" :style="{ background: formatStyle(report.format).bg, color: formatStyle(report.format).color }">{{ report.format }}</span>
                  <p class="mt-1 break-all font-mono text-xs text-gray-400">{{ report.file_name }}</p>
                </td>
                <td class="px-6 py-3.5" data-label="Class">
                  <p class="font-semibold text-navy">{{ report.subject_code }} <span class="font-normal text-gray-400">· {{ report.subject_name }}</span></p>
                  <p class="text-xs text-gray-400 mt-0.5">{{ report.classroom }} · {{ formatDate(report.session_date) }} · Class #{{ report.session }}</p>
                  <p class="mt-1 text-xs text-gray-500">{{ meetingOutcome(report) }}<template v-if="report.lesson_id"> · Lesson {{ lessonState(report) }}</template></p>
                  <SessionTiming :session="report" />
                  <RouterLink v-if="report.lesson_id" class="app-action-link text-xs font-semibold text-brand underline" :to="{ path: '/session', query: { lesson: report.lesson_id } }">Lesson history</RouterLink>
                </td>
                <td class="px-6 py-3.5 text-gray-500" data-label="Generated">
                  <span class="block text-navy">{{ report.generated_by }}</span>
                  <span class="mt-1 block text-xs text-gray-400">{{ formatDateTime(report.generated_at) }}</span>
                </td>
                <td class="px-6 py-3.5 text-right" data-label="Actions" data-actions>
                  <div class="reports-row-actions">
                    <a v-if="reportPreviewUrl(report)" :href="reportPreviewUrl(report)" target="_blank" rel="noopener" class="reports-action-btn">Preview</a>
                    <a :href="report.download_url" download class="reports-action-btn reports-action-primary">Download</a>
                    <RouterLink :to="{ path: '/analytics', query: { session: report.session } }" class="reports-action-btn">Analytics</RouterLink>
                    <button type="button" class="reports-action-btn reports-action-danger" @click="removeReport(report)">Delete</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls class="platform-pagination" :page="reportPage" :count="reportCount" :page-size="pageSize" :disabled="loading" @change="fetchFilteredReports" />
      </section>
    </div>

    <AppConfirmDialog
      :open="Boolean(confirmation)"
      v-bind="confirmation || {}"
      @confirm="acceptConfirmation"
      @cancel="cancelConfirmation"
    />
  </AppLayout>
</template>

<style scoped>
.report-summary-date { font-size: clamp(1.1rem, 1.4vw, 1.35rem); line-height: 1.5; }
</style>
