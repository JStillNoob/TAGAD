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
const latestGeneratedReport = ref(null)
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

const selectedSession = computed(() => sessions.value.find(session => String(session.id) === String(selectedSessionId.value)) || null)

const pdfCount = computed(() => reports.value.filter(report => report.report_type === 'pdf').length)
const csvCount = computed(() => reports.value.filter(report => report.report_type === 'csv').length)
const latestSession = computed(() => reports.value[0]?.session_date || null)
const summaryCards = computed(() => [
  { label: 'Total Reports', value: reportCount.value, hint: 'Saved in library', icon: 'M4 6h16M4 12h16M4 18h10' },
  { label: 'Polished PDFs', value: pdfCount.value, hint: 'On current page', icon: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6m-6 4h6' },
  { label: 'Raw CSV Exports', value: csvCount.value, hint: 'On current page', icon: 'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4' },
  { label: 'Latest Session', value: formatDate(latestSession.value), hint: 'Most recent reported date', date: true, icon: 'M5 5h14v15H5z M8 3v4m8-4v4M5 10h14m-9 4h4' },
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
  latestGeneratedReport.value = null
  const targetSession = selectedSession.value
  try {
    await generateReport(Number(selectedSessionId.value), reportType)
    reportPage.value = 1
    await loadReports(1)
    latestGeneratedReport.value = reports.value[0] || null
    const targetLabel = targetSession ? `${targetSession.subject_code} (Class #${targetSession.id})` : `Class #${selectedSessionId.value}`
    success.value = reportType === 'pdf'
      ? `Polished PDF report generated for ${targetLabel}.`
      : `Raw CSV export generated for ${targetLabel}.`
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
  latestGeneratedReport.value = null
  try {
    await deleteReport(report.id)
    const remaining = Math.max(0, reportCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(remaining / pageSize))
    await loadReports(Math.min(reportPage.value, finalPage))
    success.value = `Deleted "${report.file_name}". The classroom session and analytics remain available.`
  } catch (requestError) {
    error.value = requestError.message || 'Unable to delete the report.'
  }
}

onMounted(loadReports)
</script>

<template>
  <AppLayout page-title="Reports">
    <div class="space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Reports</h1>
          <p>Generate presentation-ready PDF reports and raw CSV exports for closed class meetings.</p>
        </div>
        <img src="/illustrations/organizations.png" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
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

      <section class="platform-data-panel page-card" aria-label="Report generator and history">
        <div class="border-b border-gray-200 p-6">
          <div class="flex flex-col xl:flex-row xl:items-end justify-between gap-4">
            <label class="block flex-1 max-w-xl text-xs font-semibold text-gray-600">
              Closed class meeting
              <select
                v-model="selectedSessionId"
                class="mt-1.5 min-h-12 w-full rounded-[14px] border border-gray-200 bg-white px-4 py-2.5 text-sm font-normal text-navy outline-none focus:border-brand disabled:bg-gray-50"
                :disabled="loading || !sessions.length || Boolean(generating)"
              >
                <option v-if="!sessions.length" value="">No closed class meetings available</option>
                <option v-for="session in sessions" :key="session.id" :value="String(session.id)">{{ sessionLabel(session) }}</option>
              </select>
            </label>

            <div class="flex flex-col sm:flex-row gap-2.5 shrink-0">
              <button class="btn-primary justify-center disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('pdf')">
                <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z" /></svg>
                {{ generating === 'pdf' ? 'Building PDF…' : 'Generate PDF' }}
              </button>
              <button class="btn-secondary justify-center disabled:opacity-50" :disabled="!selectedSessionId || Boolean(generating)" @click="createReport('csv')">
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
          <p v-else-if="!loading" class="mt-3 text-xs text-gray-500">Complete at least one classroom session to enable PDF and CSV report generation.</p>

          <PaginationControls v-if="optionCount > pageSize" class="mt-4 border-t-0 px-0 pb-0" :page="optionPage" :count="optionCount" :page-size="pageSize" :disabled="loading || Boolean(generating)" @change="changeOptionPage" />
          <div v-if="error" class="mt-3 flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">
            <span>{{ error }}</span>
            <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="error = ''">Dismiss</button>
          </div>
          <div v-if="success" class="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800" role="status" aria-live="polite">
            <div class="flex flex-wrap items-center gap-3">
              <span>{{ success }}</span>
              <a v-if="latestGeneratedReport?.download_url" :href="latestGeneratedReport.download_url" download class="font-semibold underline">Download now</a>
            </div>
            <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="success = ''; latestGeneratedReport = null">Dismiss</button>
          </div>
        </div>

        <div class="px-6 py-4 border-b border-gray-200 flex items-center justify-between gap-3">
          <div>
            <h2 class="text-sm font-semibold text-navy">Generated Reports</h2>
            <p class="text-xs text-gray-400 mt-0.5">Only sessions available to your account are shown</p>
          </div>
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
            <thead><tr><th v-for="heading in ['Report', 'Class', 'Generated', 'Actions']" :key="heading" class="text-left px-6 py-3" :class="heading === 'Actions' ? 'text-right' : ''">{{ heading }}</th></tr></thead>
            <tbody>
              <tr v-for="report in reports" :key="report.id">
                <td class="px-6 py-3.5" data-label="Report" data-primary><p class="font-medium text-navy">{{ report.report_name }}</p><span class="inline-block mt-1 px-1.5 py-0.5 rounded text-xs font-semibold" :style="{ background: formatStyle(report.format).bg, color: formatStyle(report.format).color }">{{ report.format }}</span><p class="mt-1 break-all font-mono text-xs text-gray-400">{{ report.file_name }}</p></td>
                <td class="px-6 py-3.5" data-label="Class"><p class="font-medium text-navy">{{ report.subject_code }} <span class="font-normal text-gray-400">· {{ report.subject_name }}</span></p><p class="text-xs text-gray-400 mt-0.5">{{ report.classroom }} · {{ formatDate(report.session_date) }} · Class #{{ report.session }}</p><p class="mt-1 text-xs text-gray-500">{{ meetingOutcome(report) }}<template v-if="report.lesson_id"> · Lesson {{ lessonState(report) }}</template></p><SessionTiming :session="report" /><RouterLink v-if="report.lesson_id" class="app-action-link text-xs font-semibold text-brand underline" :to="{ path: '/session', query: { lesson: report.lesson_id } }">Lesson history</RouterLink></td>
                <td class="px-6 py-3.5 text-gray-500" data-label="Generated"><span class="block">{{ report.generated_by }}</span><span class="mt-1 block text-xs text-gray-400">{{ formatDateTime(report.generated_at) }}</span></td>
                <td class="px-6 py-3.5 text-right" data-label="Actions" data-actions><div class="platform-row-actions"><a :href="report.download_url" download class="platform-action-button"><svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5M16.5 12 12 16.5m0 0L7.5 12m4.5 4.5V3" /></svg>Download</a><button type="button" class="platform-action-button is-alert" @click="removeReport(report)">Delete</button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls class="platform-pagination" :page="reportPage" :count="reportCount" :page-size="pageSize" :disabled="loading" @change="loadReports" />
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
