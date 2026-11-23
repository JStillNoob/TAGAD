<script setup>
import { computed, onMounted, ref } from 'vue'
import AppLayout from '../layouts/AppLayout.vue'
import AppConfirmDialog from '../components/AppConfirmDialog.vue'
import PaginationControls from '../components/PaginationControls.vue'
import SessionTiming from '../components/SessionTiming.vue'
import { deleteReport, fetchReportOptions, fetchReports, generateReport } from '../reports'
import { lessonState, meetingOutcome } from '../sessionLabels'
import { useConfirmation } from '../useConfirmation'

const reports = ref([])
const reportCount = ref(0)
const reportPage = ref(1)
const pageSize = 20
const sessions = ref([])
const optionCount = ref(0)
const optionPage = ref(1)
const selectedSessionId = ref('')
const loading = ref(true)
const generating = ref('')
const error = ref('')
const success = ref('')
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

const pdfCount = computed(() => reports.value.filter(report => report.report_type === 'pdf').length)
const csvCount = computed(() => reports.value.filter(report => report.report_type === 'csv').length)
const latestSession = computed(() => reports.value[0]?.session_date || null)
const summaryCards = computed(() => [
  { label: 'Total Reports', value: reportCount.value, icon: 'M4 6h16M4 12h16M4 18h10' },
  { label: 'Polished PDFs', value: pdfCount.value, icon: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6m-6 4h6' },
  { label: 'Raw CSV Exports', value: csvCount.value, icon: 'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4' },
  { label: 'Latest Reported Session', value: formatDate(latestSession.value), date: true, icon: 'M5 5h14v15H5z M8 3v4m8-4v4M5 10h14m-9 4h4' },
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

async function loadReports(page = reportPage.value) {
  loading.value = true
  error.value = ''
  try {
    const [reportData, sessionData] = await Promise.all([
      fetchReports({ page }),
      fetchReportOptions({ page: optionPage.value }),
    ])
    reports.value = reportData.results
    reportCount.value = reportData.count
    reportPage.value = page
    sessions.value = sessionData.results
    optionCount.value = sessionData.count
    if (!selectedSessionId.value && sessions.value.length) selectedSessionId.value = String(sessions.value[0].id)
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load reports.'
  } finally {
    loading.value = false
  }
}

async function changeOptionPage(page) {
  error.value = ''
  try {
    const data = await fetchReportOptions({ page })
    optionPage.value = page
    optionCount.value = data.count
    sessions.value = data.results
    selectedSessionId.value = data.results.length ? String(data.results[0].id) : ''
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load completed sessions.'
  }
}

async function createReport(reportType) {
  if (!selectedSessionId.value || generating.value) return
  generating.value = reportType
  error.value = ''
  success.value = ''
  try {
    await generateReport(Number(selectedSessionId.value), reportType)
    reportPage.value = 1
    await loadReports(1)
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
  try {
    await deleteReport(report.id)
    const remaining = Math.max(0, reportCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(remaining / pageSize))
    await loadReports(Math.min(reportPage.value, finalPage))
    success.value = 'Generated report deleted. The classroom session and analytics were preserved.'
  } catch (requestError) {
    error.value = requestError.message || 'Unable to delete the report.'
  }
}

onMounted(loadReports)
</script>

<template>
  <AppLayout page-title="Reports">
    <section class="page-card p-6 mb-6">
      <div class="flex flex-col xl:flex-row xl:items-end justify-between gap-5">
        <div class="max-w-2xl">
          <p class="text-xs font-semibold uppercase tracking-widest text-brand">Post-lesson reporting</p>
          <h1 class="text-xl font-bold text-navy mt-1">Create a report for each class meeting</h1>
          <p class="text-sm text-gray-500 mt-2">The PDF is the presentation-ready report for teachers and administrators. CSV is a secondary export for Excel, statistics, and research.</p>
          <p class="text-sm text-gray-500 mt-2">Each report covers one closed meeting, including classes saved for later. Continued lessons keep a separate report for each meeting.</p>
        </div>
        <label class="block w-full xl:w-[430px] text-xs font-semibold text-gray-600">
          Closed class meeting
          <select
            v-model="selectedSessionId"
            class="mt-1.5 w-full rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm text-navy outline-none focus:border-brand disabled:bg-gray-50"
            :disabled="loading || !sessions.length || Boolean(generating)"
          >
            <option v-if="!sessions.length" value="">No closed class meetings available</option>
            <option v-for="session in sessions" :key="session.id" :value="String(session.id)">{{ sessionLabel(session) }}</option>
          </select>
        </label>
      </div>

      <PaginationControls class="mt-4 rounded-xl border border-gray-100" :page="optionPage" :count="optionCount" :page-size="pageSize" :disabled="loading || Boolean(generating)" @change="changeOptionPage" />

      <div class="flex flex-col sm:flex-row gap-3 mt-5">
        <button class="btn-primary justify-center disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('pdf')">
          <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z" /></svg>
          {{ generating === 'pdf' ? 'Building PDF…' : 'Generate polished PDF' }}
        </button>
        <button class="inline-flex items-center justify-center gap-2 rounded-lg border border-gray-200 px-4 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('csv')">
          <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5M16.5 12 12 16.5m0 0L7.5 12m4.5 4.5V3" /></svg>
          {{ generating === 'csv' ? 'Building CSV…' : 'Export raw CSV' }}
        </button>
      </div>
      <p v-if="error" class="mt-4 text-sm text-red-600" role="alert">{{ error }}</p>
      <p v-if="success" class="mt-4 text-sm text-emerald-600" role="status">{{ success }}</p>
    </section>

    <section aria-label="Report summary" class="classes-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 mb-6">
      <div v-for="card in summaryCards" :key="card.label" class="stat-card classes-stat-card report-summary-card">
        <span class="classes-stat-icon self-center" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="card.icon" /></svg>
        </span>
        <div>
          <p>{{ card.label }}</p>
          <strong class="text-right"><span :class="{ 'report-summary-date': card.date }">{{ card.value }}</span></strong>
        </div>
      </div>
    </section>

    <section class="page-card">
      <div class="px-6 py-5 border-b border-gray-50">
        <h3 class="text-sm font-semibold text-navy">Generated Reports</h3>
        <p class="text-xs text-gray-400 mt-0.5">Only sessions available to your account are shown</p>
      </div>
      <div v-if="loading" class="p-12 text-center text-sm text-gray-400">Loading reports…</div>
      <div v-else-if="error && !reports.length" class="p-12 text-center">
        <p class="text-sm text-red-600">{{ error }}</p>
        <button class="btn-secondary mt-4" @click="loadReports()">Try again</button>
      </div>
      <div v-else-if="!reports.length" class="p-12 text-center">
        <h3 class="font-semibold text-navy">No reports generated yet</h3>
        <p class="text-sm text-gray-400 mt-2">Choose a completed session above and generate your first polished PDF.</p>
      </div>
      <div v-else class="overflow-x-auto responsive-data-scroll">
        <table class="app-data-table responsive-data-table w-full text-sm">
          <thead><tr class="border-b border-gray-50"><th v-for="heading in ['Report', 'Class', 'Generated', 'Actions']" :key="heading" class="text-left px-6 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wide">{{ heading }}</th></tr></thead>
          <tbody class="divide-y divide-gray-50">
            <tr v-for="report in reports" :key="report.id" class="hover:bg-gray-50/50 transition-colors">
              <td class="px-6 py-3.5" data-label="Report" data-primary><p class="font-medium text-navy">{{ report.report_name }}</p><span class="inline-block mt-1 px-1.5 py-0.5 rounded text-xs font-semibold" :style="{ background: formatStyle(report.format).bg, color: formatStyle(report.format).color }">{{ report.format }}</span><p class="mt-1 break-all font-mono text-xs text-gray-400">{{ report.file_name }}</p></td>
              <td class="px-6 py-3.5" data-label="Class"><p class="font-medium text-navy">{{ report.subject_code }} <span class="font-normal text-gray-400">— {{ report.subject_name }}</span></p><p class="text-xs text-gray-400 mt-0.5">{{ report.classroom }} · {{ formatDate(report.session_date) }} · Class #{{ report.session }}</p><p class="mt-1 text-xs text-gray-500">{{ meetingOutcome(report) }}<template v-if="report.lesson_id"> · Lesson {{ lessonState(report) }}</template></p><SessionTiming :session="report" /><RouterLink v-if="report.lesson_id" class="app-action-link text-xs font-semibold text-brand underline" :to="{ path: '/session', query: { lesson: report.lesson_id } }">Lesson history</RouterLink></td>
              <td class="px-6 py-3.5 text-gray-500" data-label="Generated"><span class="block">{{ report.generated_by }}</span><span class="mt-1 block text-xs text-gray-400">{{ formatDateTime(report.generated_at) }}</span></td>
              <td class="px-6 py-3.5 text-right" data-label="Actions" data-actions><div class="flex justify-end gap-2"><a :href="report.download_url" download class="inline-flex min-h-11 items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-brand hover:bg-brand-light"><svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5M16.5 12 12 16.5m0 0L7.5 12m4.5 4.5V3" /></svg>Download</a><button type="button" class="rounded-lg px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50" @click="removeReport(report)">Delete</button></div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginationControls :page="reportPage" :count="reportCount" :page-size="pageSize" :disabled="loading" @change="loadReports" />
    </section>
    <AppConfirmDialog
      :open="Boolean(confirmation)"
      v-bind="confirmation || {}"
      @confirm="acceptConfirmation"
      @cancel="cancelConfirmation"
    />
  </AppLayout>
</template>

<style scoped>
.report-summary-card { align-items: stretch; }
.report-summary-card > div { grid-template-rows: 1fr auto; gap: 0.25rem; }
.report-summary-date { font-size: clamp(1rem, 1.2vw, 1.25rem); }
</style>
