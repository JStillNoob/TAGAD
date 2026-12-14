<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Chart, registerables } from 'chart.js'
import AppLayout from '../layouts/AppLayout.vue'
import PaginationControls from '../components/PaginationControls.vue'
import CompareSessionsPanel from '../components/CompareSessionsPanel.vue'
import PresentationInsightsPanel from '../components/PresentationInsightsPanel.vue'
import { currentUser } from '../auth'
import {
  analyticsCsvUrl,
  fetchAnalyticsSessions,
  fetchSessionAnalytics,
  normalizeRecommendations,
  recommendationBadgeClass,
} from '../analytics'
import { currentTheme } from '../theme'
import { lessonState, meetingOutcome } from '../sessionLabels'
import SessionTiming from '../components/SessionTiming.vue'

Chart.register(...registerables)

const route = useRoute()
const router = useRouter()
const isOrgAdmin = computed(() => currentUser.value?.role === 'org_admin')
const activeTab = ref(
  route.query.session
    ? 'sessions'
    : (route.query.tab === 'compare'
      ? 'compare'
      : (isOrgAdmin.value && route.query.tab === 'presentations' ? 'presentations' : 'sessions')),
)

const categories = [
  { key: 'engaged', label: 'Engaged', color: 'var(--state-engaged)' },
  { key: 'attentive', label: 'Attentive', color: 'var(--state-attentive)' },
  { key: 'confused', label: 'Confused', color: 'var(--state-confused)' },
  { key: 'bored', label: 'Bored', color: 'var(--state-bored)' },
  { key: 'disengaged', label: 'Disengaged', color: 'var(--state-disengaged)' },
]
const sessions = ref([])
const sessionCount = ref(0)
const sessionPage = ref(1)
const pageSize = 20
const selectedSessionId = ref('')
const analytics = ref(null)
const loading = ref(true)
const error = ref('')
const chartCanvas = ref(null)
let chart = null

const recommendations = computed(() => normalizeRecommendations(analytics.value?.insights))

function formatDate(value) {
  return value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`)) : '—'
}

function formatTime(value) {
  return value ? new Intl.DateTimeFormat(undefined, { timeStyle: 'short' }).format(new Date(value)) : '—'
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.max(0, Math.round(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const remainingSeconds = total % 60
  if (hours) return `${hours}h ${minutes}m`
  return `${minutes}:${String(remainingSeconds).padStart(2, '0')}`
}

function percentage(value) {
  return value === null || value === undefined ? '—' : `${value}%`
}

function resolvedColor(value) {
  const token = value.startsWith('var(') ? value.slice(4, -1) : value
  return token.startsWith('--')
    ? getComputedStyle(document.documentElement).getPropertyValue(token).trim()
    : token
}

function dataSourceClass(type) {
  return {
    pipeline: 'bg-emerald-50 text-emerald-700',
    simulator: 'bg-violet-50 text-violet-700',
    mixed: 'bg-red-50 text-red-700',
    none: 'bg-gray-100 text-gray-600',
  }[type] || 'bg-gray-100 text-gray-600'
}

function dataQualityClass(level) {
  return {
    good: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    limited: 'border-amber-200 bg-amber-50 text-amber-800',
    insufficient: 'border-red-200 bg-red-50 text-red-800',
  }[level] || 'border-gray-200 bg-gray-50 text-gray-700'
}

function sessionLabel(session) {
  return `${session.subject_code} — ${session.subject_name} · ${formatDate(session.session_date)} · Class #${session.id} · ${meetingOutcome(session)}`
}

function destroyChart() {
  if (chart) chart.destroy()
  chart = null
}

async function renderChart() {
  destroyChart()
  if (!analytics.value?.has_data || !analytics.value.slides.length) return
  await nextTick()
  if (!chartCanvas.value) return
  chart = new Chart(chartCanvas.value, {
    type: 'bar',
    data: {
      labels: analytics.value.slides.map(slide => `Slide ${slide.slide_number}`),
      datasets: categories.map(category => ({
        label: category.label,
        data: analytics.value.slides.map(slide => slide[category.key] ?? 0),
        backgroundColor: resolvedColor(category.color),
        categoryPercentage: 0.68,
        barPercentage: 0.82,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: context => `${context.dataset.label}: ${context.parsed.y}%` } },
      },
      scales: {
        x: { stacked: true, grid: { display: false }, ticks: { color: resolvedColor('var(--text-muted)') } },
        y: {
          stacked: true,
          beginAtZero: true,
          max: 100,
          grid: { color: resolvedColor('var(--border)') },
          ticks: { color: resolvedColor('var(--text-muted)'), callback: value => `${value}%` },
        },
      },
    },
  })
}

async function loadAnalytics() {
  if (!selectedSessionId.value) return
  loading.value = true
  error.value = ''
  let shouldRender = false
  try {
    analytics.value = await fetchSessionAnalytics(selectedSessionId.value)
    shouldRender = true
  } catch (requestError) {
    analytics.value = null
    destroyChart()
    error.value = requestError.message || 'Unable to load session analytics.'
  } finally {
    loading.value = false
  }
  if (shouldRender) await renderChart()
}

async function loadSessions(page = sessionPage.value, requestedId = route.query.session) {
  loading.value = true
  error.value = ''
  try {
    const response = await fetchAnalyticsSessions({ page })
    sessions.value = response.results
    sessionCount.value = response.count
    sessionPage.value = page
    if (requestedId || sessions.value.length) {
      selectedSessionId.value = String(requestedId || sessions.value[0].id)
      await loadAnalytics()
      if (analytics.value && !sessions.value.some(session => session.id === analytics.value.session.id)) {
        sessions.value.unshift(analytics.value.session)
      }
    } else {
      analytics.value = null
      loading.value = false
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load analytics sessions.'
    loading.value = false
  }
}

async function selectAnalyticsTab(tab) {
  if (tab === 'presentations' && !isOrgAdmin.value) return
  activeTab.value = tab
  const nextQuery = { ...route.query }
  if (tab === 'presentations' || tab === 'compare') {
    nextQuery.tab = tab
    delete nextQuery.session
  } else {
    delete nextQuery.tab
  }
  router.replace({ query: nextQuery })
  if (tab === 'sessions') {
    await nextTick()
    await renderChart()
  }
}

async function openSessionFromPresentations(sessionId) {
  activeTab.value = 'sessions'
  selectedSessionId.value = String(sessionId)
  router.replace({ query: { session: String(sessionId) } })
  await loadAnalytics()
  if (analytics.value && !sessions.value.some((session) => session.id === analytics.value.session.id)) {
    sessions.value.unshift(analytics.value.session)
  }
}

watch(() => route.query.session, (value) => {
  if (value) activeTab.value = 'sessions'
  loadSessions(1)
})
watch(currentTheme, renderChart)
onMounted(loadSessions)
onBeforeUnmount(destroyChart)
</script>

<template>
  <AppLayout page-title="Analytics">
    <div class="analytics-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Analytics</h1>
          <p>{{ isOrgAdmin ? 'Review per-slide classroom engagement, school-wide teaching progress, and presentation effectiveness.' : 'Review per-slide classroom engagement, compare your presentations, and track your teaching progress over time.' }}</p>
          <div v-if="activeTab === 'sessions' && selectedSessionId" class="platform-management-hero-actions">
            <a
              :href="analyticsCsvUrl(selectedSessionId)"
              class="btn-primary"
              download
            >
              <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5M16.5 12 12 16.5m0 0L7.5 12m4.5 4.5V3" />
              </svg>
              Download CSV
            </a>
          </div>
        </div>
        <img src="/illustrations/teacher-hero.webp" width="960" height="640" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <div class="page-card px-4 py-3">
        <div class="classes-section-tabs" role="tablist" aria-label="Analytics sections">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'sessions'"
            :class="{ active: activeTab === 'sessions' }"
            @click="selectAnalyticsTab('sessions')"
          >
            Session Analytics
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'compare'"
            :class="{ active: activeTab === 'compare' }"
            @click="selectAnalyticsTab('compare')"
          >
            Compare Sessions
          </button>
          <button
            v-if="isOrgAdmin"
            type="button"
            role="tab"
            :aria-selected="activeTab === 'presentations'"
            :class="{ active: activeTab === 'presentations' }"
            @click="selectAnalyticsTab('presentations')"
          >
            Presentation Insights
          </button>
        </div>
      </div>

      <CompareSessionsPanel
        v-if="activeTab === 'compare'"
        @open-session="openSessionFromPresentations"
      />

      <PresentationInsightsPanel
        v-else-if="isOrgAdmin && activeTab === 'presentations'"
        @open-session="openSessionFromPresentations"
      />

      <template v-else>
      <div v-if="analytics?.has_data" class="analytics-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div class="stat-card analytics-stat-card"><span class="analytics-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3" /><circle cx="17" cy="9" r="2" /><path d="M3 19a6 6 0 0 1 12 0m-1.5-4.3A5 5 0 0 1 21 19" /></svg></span><div class="analytics-stat-copy"><div class="analytics-stat-title">Peak Detections</div><div class="analytics-stat-value">{{ analytics.summary.students_detected }}</div><div class="analytics-stat-note">Highest in one camera sample</div></div></div>
        <div class="stat-card analytics-stat-card"><span class="analytics-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg></span><div class="analytics-stat-copy"><div class="analytics-stat-title">Session Duration</div><div class="analytics-stat-value">{{ formatDuration(analytics.session.duration_seconds) }}</div><div class="analytics-stat-note">{{ analytics.session.slides_covered }} slides covered</div></div></div>
        <div class="stat-card analytics-stat-card"><span class="analytics-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12h4l2-6 4 12 2-6h8" /></svg></span><div class="analytics-stat-copy"><div class="analytics-stat-title">Avg. Engagement</div><div class="analytics-stat-value">{{ percentage(analytics.summary.average_engagement) }}</div><div class="analytics-stat-note"><span v-if="analytics.summary.engagement_change !== null" :class="analytics.summary.engagement_change >= 0 ? 'kpi-delta-up' : 'kpi-delta-down'">{{ analytics.summary.engagement_change >= 0 ? '▲' : '▼' }} {{ Math.abs(analytics.summary.engagement_change) }}% vs previous session</span><template v-else>No previous comparison</template></div></div></div>
        <div class="stat-card analytics-stat-card" :class="{ 'kpi-is-alert': Boolean(analytics.insights) }"><span class="analytics-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m3 10 9-6 9 6-9 6-9-6Z" /><path d="M6 12v6c3 2 9 2 12 0v-6M21 10v7" /></svg></span><div class="analytics-stat-copy"><div class="analytics-stat-title">Most Confused Slide</div><div class="analytics-stat-value" :class="{ 'analytics-stat-value-alert': Boolean(analytics.insights) }">{{ analytics.insights ? `Slide ${analytics.insights.most_confusion.slide_number}` : '—' }}</div><div class="analytics-stat-note">{{ analytics.insights ? `${analytics.insights.most_confusion.percentage}% confused` : 'No supported insight' }}</div></div></div>
      </div>

      <section class="page-card analytics-breakdown overflow-hidden" aria-label="Session analytics report">
        <div class="border-b border-gray-200 px-6 py-5">
          <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
            <label for="session-select" class="flex-1 max-w-2xl text-xs font-semibold text-gray-600">
              <span>Session</span>
              <select
                id="session-select"
                v-model="selectedSessionId"
                class="analytics-session-select mt-1.5 min-h-12 w-full border border-gray-200 rounded-[14px] px-4 py-2.5 text-sm font-normal outline-none bg-white text-navy focus:border-brand"
                :disabled="loading || !sessions.length"
                @change="loadAnalytics"
              >
                <option v-for="session in sessions" :key="session.id" :value="String(session.id)">{{ sessionLabel(session) }}</option>
              </select>
            </label>
            <div v-if="analytics" class="analytics-session-meta flex flex-wrap items-center gap-2 text-xs text-gray-400 lg:pt-5">
              <span>
                {{ analytics.session.classroom }} · {{ analytics.session.teacher_name }}
                <template v-if="!analytics.session.schedule"> · {{ formatTime(analytics.session.started_at) }}–{{ formatTime(analytics.session.ended_at) }}</template>
              </span>
              <span class="rounded-full px-2.5 py-0.5 font-semibold" :class="dataSourceClass(analytics.data_source.type)">
                {{ analytics.data_source.label }}
              </span>
              <span>{{ meetingOutcome(analytics.session) }} · Class #{{ analytics.session.id }}</span>
              <template v-if="analytics.session.lesson_id">
                <span>Lesson {{ lessonState(analytics.session) }}</span>
                <RouterLink class="font-semibold text-brand underline" :to="{ path: '/session', query: { lesson: analytics.session.lesson_id } }">Lesson history</RouterLink>
              </template>
            </div>
          </div>
          <SessionTiming v-if="analytics" class="mt-2" :session="analytics.session" />
          <PaginationControls v-if="sessionCount > pageSize" class="analytics-pagination mt-3 border-t-0 px-0 pb-0" :page="sessionPage" :count="sessionCount" :page-size="pageSize" :disabled="loading" @change="page => loadSessions(page, '')" />
        </div>

        <div v-if="loading" class="p-12 text-center text-sm text-gray-400">Loading session analytics…</div>
        <div v-else-if="error" class="p-12 text-center">
          <p class="text-sm text-red-600" role="alert">{{ error }}</p>
          <button class="btn-secondary mt-4" @click="loadSessions">Try again</button>
        </div>
        <div v-else-if="!sessions.length" class="p-12 text-center">
          <h2 class="font-semibold text-navy">No classroom sessions yet</h2>
          <p class="text-sm text-gray-400 mt-2">Start and complete a classroom session to view analytics here.</p>
        </div>

        <template v-else-if="analytics">
          <div v-if="!analytics.data_source.official && analytics.data_source.type !== 'none'" class="mx-6 mt-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700" role="alert">
            {{ analytics.data_source.notice }}
          </div>
          <div class="analytics-quality mx-6 mt-5 rounded-xl border px-4 py-3" :class="dataQualityClass(analytics.data_quality.level)" role="status">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.6 2.2 18a2 2 0 0 0 1.7 3h16.2a2 2 0 0 0 1.7-3L13.7 3.6a2 2 0 0 0-3.4 0Z" /><path d="M12 9v5m0 3h.01" /></svg>
            <div><p class="font-semibold">Data quality: {{ analytics.data_quality.label }}</p><p class="mt-0.5 text-xs">{{ analytics.data_quality.explanation }}</p></div>
          </div>

          <dl v-if="analytics.has_data" class="mt-5 grid grid-cols-2 gap-4 border-y border-gray-200 px-6 py-4 lg:grid-cols-4 lg:divide-x lg:divide-gray-100">
            <div class="min-w-0 lg:pr-4">
              <dt class="text-xs font-semibold text-gray-400">Total Detections</dt>
              <dd class="mt-1 text-lg font-semibold tabular-nums text-navy">{{ analytics.summary.total_detections }}</dd>
              <p class="text-[11px] text-gray-400">Across all samples</p>
            </div>
            <div class="min-w-0 lg:px-4">
              <dt class="text-xs font-semibold text-gray-400">Unclassified</dt>
              <dd class="mt-1 text-lg font-semibold tabular-nums text-navy">{{ analytics.summary.unclassified_detections }}</dd>
              <p class="text-[11px] text-gray-400">Preserved as unknown</p>
            </div>
            <div class="min-w-0 lg:px-4">
              <dt class="text-xs font-semibold text-gray-400">Classification Coverage</dt>
              <dd class="mt-1 text-lg font-semibold tabular-nums text-navy">{{ percentage(analytics.summary.classification_coverage) }}</dd>
              <p class="text-[11px] text-gray-400">{{ analytics.summary.monitoring_windows }} monitoring windows</p>
            </div>
            <div class="min-w-0 lg:pl-4">
              <dt class="text-xs font-semibold text-gray-400">Avg. Confidence</dt>
              <dd class="mt-1 text-lg font-semibold tabular-nums text-navy">{{ percentage(analytics.summary.average_confidence) }}</dd>
              <p class="text-[11px] text-gray-400">Detection-weighted score</p>
            </div>
          </dl>

          <div v-if="!analytics.has_data" class="border-b border-gray-200 px-6 py-6 text-center">
            <h2 class="text-sm font-semibold text-navy">No engagement data for this session</h2>
            <p class="mx-auto mt-1 max-w-xl text-xs text-gray-400">Session and slide timing are available below, but no classified engagement results were submitted.</p>
          </div>

          <template v-else>
            <div class="analytics-chart-panel border-b border-gray-200 p-6">
              <div class="analytics-chart-heading">
                <div><h2 class="text-base font-semibold text-navy">Engagement per Slide</h2><p class="text-xs text-gray-400 mt-0.5">Stacked percentage breakdown among classified samples</p></div>
                <div class="analytics-chart-legend" aria-label="Engagement categories">
                  <span v-for="category in categories" :key="category.key" class="analytics-legend-item"><span class="analytics-legend-dot" :style="{ background: category.color }" aria-hidden="true"></span>{{ category.label }}</span>
                </div>
              </div>
              <div class="analytics-bar-scroll">
                <div class="analytics-bar-chart">
                  <canvas ref="chartCanvas" aria-label="Stacked engagement percentages for each slide" role="img"></canvas>
                </div>
              </div>
            </div>

            <div class="analytics-insights border-b border-gray-200 px-6 py-5">
              <h2 class="text-sm font-semibold text-navy mb-4">Key Insights</h2>
              <template v-if="analytics.insights">
                <div class="grid grid-cols-1 gap-5 sm:grid-cols-3 xl:divide-x xl:divide-gray-100">
                  <div class="min-w-0 xl:pr-4">
                    <p class="flex items-center gap-2 text-xs font-semibold" style="color:var(--primary-dark)"><span class="h-2 w-2 rounded-full" style="background:var(--state-engaged)" aria-hidden="true"></span>Highest Engagement</p>
                    <p class="mt-1 text-sm font-bold text-navy">Slide {{ analytics.insights.highest_engagement.slide_number }} · {{ analytics.insights.highest_engagement.percentage }}%</p>
                    <p class="mt-0.5 text-xs text-gray-400">{{ analytics.insights.highest_engagement.title }}</p>
                  </div>
                  <div class="min-w-0 xl:px-4">
                    <p class="flex items-center gap-2 text-xs font-semibold text-amber-600"><span class="h-2 w-2 rounded-full" style="background:var(--state-confused)" aria-hidden="true"></span>Most Confusion</p>
                    <p class="mt-1 text-sm font-bold text-navy">Slide {{ analytics.insights.most_confusion.slide_number }} · {{ analytics.insights.most_confusion.percentage }}%</p>
                    <p class="mt-0.5 text-xs text-gray-400">{{ analytics.insights.most_confusion.title }}</p>
                  </div>
                  <div class="min-w-0 xl:pl-4">
                    <p class="flex items-center gap-2 text-xs font-semibold text-rose-600"><span class="h-2 w-2 rounded-full" style="background:var(--state-disengaged)" aria-hidden="true"></span>Most Disengaged</p>
                    <p class="mt-1 text-sm font-bold text-navy">Slide {{ analytics.insights.most_disengaged.slide_number }} · {{ analytics.insights.most_disengaged.percentage }}%</p>
                    <p class="mt-0.5 text-xs text-gray-400">{{ analytics.insights.most_disengaged.title }}</p>
                  </div>
                </div>
                <div v-if="recommendations.length" class="analytics-recommendations">
                  <div class="analytics-recommendations-heading">
                    <h4>Teaching Recommendations</h4>
                    <p>Slide-targeted actions to apply in your next session</p>
                  </div>
                  <ul
                    class="analytics-recommendations-list"
                    :class="{ 'analytics-recommendations-list-single': recommendations.length === 1 }"
                  >
                    <li
                      v-for="(item, index) in recommendations"
                      :key="`${item.category}-${item.slide_number ?? 'session'}-${index}`"
                      class="analytics-rec-card"
                      :class="`analytics-rec-severity-${item.severity || 'neutral'}`"
                    >
                      <div class="analytics-rec-meta">
                        <span class="analytics-rec-target">
                          {{ item.slide_number !== null && item.slide_number !== undefined ? `Slide ${item.slide_number}` : 'Session' }}
                        </span>
                        <span :class="recommendationBadgeClass(item)">{{ item.focus_label }}</span>
                        <span v-if="item.metric_label" class="analytics-rec-metric">{{ item.metric_label }}</span>
                      </div>
                      <p class="analytics-rec-summary">{{ item.summary }}</p>
                      <p v-if="item.action" class="analytics-rec-action">{{ item.action }}</p>
                    </li>
                  </ul>
                </div>
              </template>
              <div v-else class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                <p class="font-semibold">Insights withheld</p>
                <p class="mt-1 text-xs leading-5">{{ analytics.data_quality.explanation }}</p>
              </div>
            </div>
          </template>

          <div class="analytics-breakdown-heading px-6 py-4 border-b border-gray-200"><span class="analytics-breakdown-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 9h18M8 9v11" /></svg></span><h2 class="font-semibold text-sm text-navy">Slide-by-Slide Breakdown</h2></div>
          <div class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table analytics-breakdown-table w-full text-sm">
              <thead><tr><th v-for="heading in ['Slide', 'Topic', 'Duration', 'Samples', 'Engagement distribution']" :key="heading" class="text-left px-6 py-3">{{ heading }}</th></tr></thead>
              <tbody>
                <tr v-if="!analytics.slides.length"><td colspan="5" class="px-6 py-10 text-center text-gray-400">No slide activity was recorded.</td></tr>
                <tr v-for="row in analytics.slides" :key="row.slide_id">
                  <td data-label="Slide" data-primary class="px-6 py-3 text-gray-400 font-mono text-xs"><span class="font-semibold text-navy">{{ String(row.slide_number).padStart(2, '0') }}</span><span class="block mt-1 font-sans font-normal text-gray-400">{{ formatTime(row.entered_at) }}</span></td>
                  <td data-label="Topic" class="px-6 py-3 font-medium text-navy">{{ row.title }}</td>
                  <td data-label="Duration" class="px-6 py-3 text-gray-500">{{ formatDuration(row.duration_seconds) }}</td>
                  <td data-label="Samples" class="px-6 py-3 text-gray-500">
                    <template v-if="row.has_data">
                      <span>{{ row.detected }} detected</span>
                      <span v-if="row.unclassified" class="block mt-1 text-xs text-gray-400">{{ row.unclassified }} unclassified</span>
                    </template>
                    <span v-else class="text-xs text-gray-400">{{ row.unclassified ? `${row.unclassified} unclassified` : 'No samples' }}</span>
                  </td>
                  <td data-label="Engagement distribution" class="px-6 py-3 text-gray-500">
                    <span v-if="row.has_data" class="analytics-distribution-list">
                      <span v-for="category in categories" :key="category.key"><span class="analytics-legend-dot" :style="{ background: category.color }" aria-hidden="true"></span>{{ category.label }} {{ percentage(row[category.key]) }}</span>
                    </span>
                    <span v-else class="text-xs text-gray-400">No engagement samples recorded</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
      </template>
    </div>
  </AppLayout>
</template>
