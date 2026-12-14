<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Chart, registerables } from 'chart.js'
import PaginationControls from './PaginationControls.vue'
import {
  fetchPresentationDetail,
  fetchPresentationInsights,
  presentationEngagementBadgeClass,
} from '../analytics'
import { nextTableSort, sortArrow, sortDirection } from '../classManagement'
import { currentTheme } from '../theme'

Chart.register(...registerables)

const emit = defineEmits(['open-session'])

const categories = [
  { key: 'engaged', label: 'Engaged', color: 'var(--state-engaged)' },
  { key: 'attentive', label: 'Attentive', color: 'var(--state-attentive)' },
  { key: 'confused', label: 'Confused', color: 'var(--state-confused)' },
  { key: 'bored', label: 'Bored', color: 'var(--state-bored)' },
  { key: 'disengaged', label: 'Disengaged', color: 'var(--state-disengaged)' },
]

const pageSize = 10
const groupBy = ref('presentation')
const search = ref('')
const subjectFilter = ref('')
const sourceFilter = ref('')
const engagementBand = ref('')
const ordering = ref('')
const currentPage = ref(1)

const scope = ref('organization')
const isTeacherScope = computed(() => scope.value === 'teacher')
const loading = ref(true)
const error = ref('')
const summary = ref({
  presentations_analyzed: 0,
  total_presentations: 0,
  total_sessions: 0,
  overall_average_engagement: null,
  top_presentation: null,
  lowest_presentation: null,
})
const progress = ref({
  status: 'insufficient',
  delta: null,
  earlier_average: null,
  recent_average: null,
  latest_engagement: null,
  best_engagement: null,
  sessions_analyzed: 0,
  takeaway: '',
  points: [],
})
const subjects = ref([])
const rows = ref([])

const selectedKey = ref('')
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const sessionSearch = ref('')
const sessionSourceFilter = ref('')
const sessionOrdering = ref('')
const sessionPage = ref(1)
const progressChartCanvas = ref(null)
const slideChartCanvas = ref(null)
const detailSectionRef = ref(null)
let progressChart = null
let slideChart = null
let searchTimer = null

const hasFilters = computed(() => Boolean(
  search.value.trim() || subjectFilter.value || sourceFilter.value || engagementBand.value || ordering.value,
))

const hasSessionFilters = computed(() => Boolean(
  sessionSearch.value.trim() || sessionSourceFilter.value || sessionOrdering.value,
))

function matchesEngagementBand(value, band) {
  if (!band) return true
  if (band === 'none') return value === null || value === undefined
  if (value === null || value === undefined) return false
  if (band === 'high') return value >= 60
  if (band === 'moderate') return value >= 40 && value < 60
  if (band === 'low') return value < 40
  return true
}

function compareValues(a, b, descending = false) {
  const aMissing = a === null || a === undefined || a === ''
  const bMissing = b === null || b === undefined || b === ''
  if (aMissing && bMissing) return 0
  if (aMissing) return 1
  if (bMissing) return -1
  let result = 0
  if (typeof a === 'number' && typeof b === 'number') {
    result = a - b
  } else {
    result = String(a).localeCompare(String(b), undefined, { sensitivity: 'base' })
  }
  return descending ? -result : result
}

const filteredRows = computed(() => {
  const list = rows.value.filter((row) => (
    (!sourceFilter.value || row.data_source === sourceFilter.value)
    && matchesEngagementBand(row.average_engagement, engagementBand.value)
  ))
  if (!ordering.value) return list
  const descending = ordering.value.startsWith('-')
  const field = descending ? ordering.value.slice(1) : ordering.value
  return [...list].sort((a, b) => compareValues(a[field], b[field], descending))
})

const pagedRows = computed(() => {
  const start = (currentPage.value - 1) * pageSize
  return filteredRows.value.slice(start, start + pageSize)
})

const filteredDetailSessions = computed(() => {
  const sourceSessions = detail.value?.sessions || []
  const query = sessionSearch.value.trim().toLowerCase()
  const list = sourceSessions.filter((session) => {
    if (sessionSourceFilter.value && session.data_source !== sessionSourceFilter.value) return false
    if (!query) return true
    return [
      session.subject_code,
      session.subject_name,
      session.classroom,
      session.teacher_name,
      session.session_date,
    ].some((value) => String(value || '').toLowerCase().includes(query))
  })
  if (!sessionOrdering.value) return list
  const descending = sessionOrdering.value.startsWith('-')
  const field = descending ? sessionOrdering.value.slice(1) : sessionOrdering.value
  return [...list].sort((a, b) => compareValues(a[field], b[field], descending))
})

const pagedDetailSessions = computed(() => {
  const start = (sessionPage.value - 1) * pageSize
  return filteredDetailSessions.value.slice(start, start + pageSize)
})

const detailSlidesWithData = computed(() => (
  (detail.value?.slides || []).filter((slide) => slide.total_classified > 0)
))

function formatPercent(value) {
  return value === null || value === undefined ? '—' : `${value}%`
}

function formatDate(value) {
  return value
    ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))
    : '—'
}

function sourceBadgeClass(type) {
  return {
    pipeline: 'bg-emerald-50 text-emerald-700',
    simulator: 'bg-violet-50 text-violet-700',
    mixed: 'bg-red-50 text-red-700',
    none: 'bg-gray-100 text-gray-600',
  }[type] || 'bg-gray-100 text-gray-600'
}

function resolvedColor(value) {
  const token = value.startsWith('var(') ? value.slice(4, -1) : value
  return token.startsWith('--')
    ? getComputedStyle(document.documentElement).getPropertyValue(token).trim()
    : token
}

function trendBadgeClass(statusKey) {
  return {
    improving: 'bg-emerald-50 text-emerald-700',
    steady: 'bg-indigo-50 text-indigo-700',
    declining: 'bg-amber-50 text-amber-800',
    insufficient: 'bg-gray-100 text-gray-600',
  }[statusKey] || 'bg-gray-100 text-gray-600'
}

function formatTrendLabel(statusKey, delta) {
  if (statusKey === 'insufficient' || delta === null || delta === undefined) {
    return 'Building baseline'
  }
  const sign = delta > 0 ? '+' : ''
  if (statusKey === 'improving') return `Improving (${sign}${delta}%)`
  if (statusKey === 'declining') return `Needs review (${sign}${delta}%)`
  return `Steady (${sign}${delta}%)`
}

function destroyProgressChart() {
  if (progressChart) progressChart.destroy()
  progressChart = null
}

function destroyChart() {
  if (slideChart) slideChart.destroy()
  slideChart = null
}

async function renderProgressChart() {
  destroyProgressChart()
  const points = progress.value?.points || []
  if (points.length < 2) return
  await nextTick()
  if (!progressChartCanvas.value) return
  const lineColor = resolvedColor('--primary')
  progressChart = new Chart(progressChartCanvas.value, {
    type: 'line',
    data: {
      labels: points.map((point) => point.label),
      datasets: [
        {
          label: 'Avg. Engagement (%)',
          data: points.map((point) => point.average_engagement),
          borderColor: lineColor,
          backgroundColor: lineColor,
          borderWidth: 2.5,
          pointRadius: 4,
          pointHoverRadius: 6,
          tension: 0.25,
          fill: false,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => {
              const point = points[items[0]?.dataIndex]
              return point ? `${point.presentation_title} (${point.label})` : ''
            },
            label: (context) => `Engaged: ${context.parsed.y}%`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: resolvedColor('--text-subtle'), font: { size: 11 } },
        },
        y: {
          min: 0,
          max: 100,
          grid: { color: resolvedColor('--border') },
          ticks: {
            color: resolvedColor('--text-subtle'),
            font: { size: 11 },
            callback: (value) => `${value}%`,
          },
        },
      },
    },
  })
}

async function renderSlideChart() {
  destroyChart()
  if (!detailSlidesWithData.value.length) return
  await nextTick()
  if (!slideChartCanvas.value) return
  const slides = detailSlidesWithData.value
  slideChart = new Chart(slideChartCanvas.value, {
    type: 'bar',
    data: {
      labels: slides.map((slide) => `Slide ${slide.slide_number}`),
      datasets: categories.map((category) => ({
        label: category.label,
        data: slides.map((slide) => slide[category.key] ?? 0),
        backgroundColor: resolvedColor(category.color),
        categoryPercentage: 0.68,
        barPercentage: 0.82,
        borderRadius: 0,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => {
              const slide = slides[items[0]?.dataIndex]
              if (!slide) return ''
              const sessionsLabel = `${slide.session_count} ${slide.session_count === 1 ? 'session' : 'sessions'}`
              return `Slide ${slide.slide_number} (${sessionsLabel})`
            },
            label: (context) => `${context.dataset.label}: ${context.parsed.y}%`,
          },
        },
      },
      scales: {
        x: {
          stacked: true,
          grid: { display: false },
          ticks: { color: resolvedColor('--text-subtle'), font: { size: 11 } },
        },
        y: {
          stacked: true,
          max: 100,
          grid: { color: resolvedColor('--border') },
          ticks: {
            color: resolvedColor('--text-subtle'),
            font: { size: 11 },
            callback: (value) => `${value}%`,
          },
        },
      },
    },
  })
}

async function loadDetail(key, { scroll = false } = {}) {
  if (!key) {
    selectedKey.value = ''
    detail.value = null
    detailError.value = ''
    destroyChart()
    return
  }
  selectedKey.value = key
  sessionPage.value = 1
  sessionSearch.value = ''
  sessionSourceFilter.value = ''
  sessionOrdering.value = ''
  detailLoading.value = true
  detailError.value = ''
  try {
    detail.value = await fetchPresentationDetail({
      groupBy: groupBy.value,
      key,
    })
  } catch (requestError) {
    detail.value = null
    detailError.value = requestError.message || 'Unable to load presentation breakdown.'
  } finally {
    detailLoading.value = false
  }
  await renderSlideChart()
  if (scroll) {
    await nextTick()
    detailSectionRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

async function loadInsights() {
  loading.value = true
  error.value = ''
  currentPage.value = 1
  try {
    const response = await fetchPresentationInsights({
      groupBy: groupBy.value,
      search: search.value.trim(),
      subject: subjectFilter.value,
    })
    scope.value = response.scope || 'organization'
    summary.value = response.summary
    progress.value = response.progress || {
      status: 'insufficient',
      delta: null,
      earlier_average: null,
      recent_average: null,
      latest_engagement: null,
      best_engagement: null,
      sessions_analyzed: 0,
      takeaway: '',
      points: [],
    }
    subjects.value = response.subjects || []
    rows.value = response.results || []

    await renderProgressChart()

    const available = filteredRows.value
    if (available.length) {
      const stillPresent = available.some((row) => row.key === selectedKey.value)
      const nextKey = stillPresent ? selectedKey.value : available[0].key
      await loadDetail(nextKey)
    } else {
      await loadDetail('')
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load presentation insights.'
    rows.value = []
    destroyProgressChart()
    await loadDetail('')
  } finally {
    loading.value = false
  }
}

function setGroupBy(mode) {
  if (groupBy.value === mode) return
  groupBy.value = mode
  selectedKey.value = ''
  currentPage.value = 1
  loadInsights()
}

function toggleSort(field) {
  ordering.value = nextTableSort(ordering.value, field)
  currentPage.value = 1
}

function toggleSessionSort(field) {
  sessionOrdering.value = nextTableSort(sessionOrdering.value, field)
  sessionPage.value = 1
}

function resetFilters() {
  search.value = ''
  subjectFilter.value = ''
  sourceFilter.value = ''
  engagementBand.value = ''
  ordering.value = ''
  currentPage.value = 1
  loadInsights()
}

function resetSessionFilters() {
  sessionSearch.value = ''
  sessionSourceFilter.value = ''
  sessionOrdering.value = ''
  sessionPage.value = 1
}

watch([sourceFilter, engagementBand], () => {
  currentPage.value = 1
})
watch([sessionSearch, sessionSourceFilter], () => {
  sessionPage.value = 1
})
watch(subjectFilter, () => loadInsights())
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    loadInsights()
  }, 250)
})
watch(currentTheme, () => {
  renderProgressChart()
  renderSlideChart()
})

onMounted(loadInsights)
onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  destroyProgressChart()
  destroyChart()
})
</script>

<template>
  <div class="space-y-6">
    <div class="analytics-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Presentations Analyzed</div>
          <div class="analytics-stat-value">{{ summary.presentations_analyzed }}</div>
          <div class="analytics-stat-note">{{ summary.total_sessions }} {{ summary.total_sessions === 1 ? 'session' : 'sessions' }} across {{ summary.total_presentations }} {{ summary.total_presentations === 1 ? 'deck' : 'decks' }}</div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M2 12h4l2-6 4 12 2-6h8" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">{{ isTeacherScope ? 'My Avg. Engagement' : 'School Avg. Engagement' }}</div>
          <div class="analytics-stat-value">{{ formatPercent(summary.overall_average_engagement) }}</div>
          <div class="analytics-stat-note">Weighted across classified detections</div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="m12 3 2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.8 6.2 21l1.1-6.5L2.6 9.8l6.5-.9L12 3Z" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Highest Engagement PPT</div>
          <div class="analytics-stat-value">{{ summary.top_presentation ? formatPercent(summary.top_presentation.average_engagement) : '—' }}</div>
          <div class="analytics-stat-note truncate" :title="summary.top_presentation?.title || ''">
            {{ summary.top_presentation ? summary.top_presentation.title : 'No analyzed decks yet' }}
          </div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card" :class="{ 'kpi-is-alert': Boolean(summary.lowest_presentation) }">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 9v4m0 4h.01M10.3 3.9 2.6 17.3A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.7L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Needs Material Review</div>
          <div class="analytics-stat-value" :class="{ 'analytics-stat-value-alert': Boolean(summary.lowest_presentation) }">
            {{ summary.lowest_presentation ? formatPercent(summary.lowest_presentation.average_engagement) : '—' }}
          </div>
          <div class="analytics-stat-note truncate" :title="summary.lowest_presentation?.title || ''">
            {{ summary.lowest_presentation ? summary.lowest_presentation.title : 'Compare 2+ decks to rank' }}
          </div>
        </div>
      </div>
    </div>

    <section class="page-card p-6" aria-label="Teaching engagement progress over time">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 class="text-base font-semibold text-navy">
            {{ isTeacherScope ? 'My Teaching Engagement Progress' : 'Organization Engagement Progress' }}
          </h2>
          <p class="mt-1 text-xs text-gray-500">
            {{ isTeacherScope
              ? 'Private self-reflection trend tracking how your engagement evolves across sessions as you refine slides and pacing.'
              : 'Tracks how engagement evolves across sessions over time to measure instructional improvement.' }}
          </p>
        </div>
        <span
          class="inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold tabular-nums"
          :class="trendBadgeClass(progress.status)"
        >
          {{ formatTrendLabel(progress.status, progress.delta) }}
        </span>
      </div>

      <p v-if="progress.takeaway" class="mt-3 text-sm text-gray-700">
        {{ progress.takeaway }}
      </p>

      <div v-if="progress.points && progress.points.length >= 2" class="mt-4 h-56">
        <canvas ref="progressChartCanvas" aria-label="Engagement progress line chart" />
      </div>
      <div v-else class="mt-4 rounded-xl border border-gray-200 px-4 py-5 text-center text-xs text-gray-500">
        Run at least 2 sessions with engagement detections to plot your session-by-session growth curve.
      </div>
    </section>

    <div class="platform-data-panel page-card overflow-hidden">
      <div class="classes-section-switcher border-b border-gray-200 px-4 py-3">
        <div class="classes-section-tabs" role="group" aria-label="Presentation grouping mode">
          <button
            type="button"
            :aria-pressed="groupBy === 'presentation'"
            :class="{ active: groupBy === 'presentation' }"
            @click="setGroupBy('presentation')"
          >
            Exact Deck
          </button>
          <button
            type="button"
            :aria-pressed="groupBy === 'title'"
            :class="{ active: groupBy === 'title' }"
            @click="setGroupBy('title')"
          >
            Combine Same Title
          </button>
        </div>
        <label class="classes-section-search">
          <span class="sr-only">Search presentations</span>
          <input v-model="search" type="search" placeholder="Search presentation or subject…">
        </label>
      </div>

      <section class="classes-panel overflow-hidden" aria-label="Presentation engagement ranking">
        <div class="classes-panel-heading classes-panel-header">
          <div>
            <h2 class="font-bold text-gray-900">Presentation Engagement Ranking</h2>
            <p class="mt-1 text-xs text-gray-500">
              Compare average engagement across lesson presentations. Filter by subject, source, or score, or sort any column.
            </p>
          </div>
          <div class="classes-panel-actions">
            <span class="classes-count-pill">
              {{ filteredRows.length }} {{ filteredRows.length === 1 ? 'presentation' : 'presentations' }}
            </span>
          </div>
        </div>

        <div class="classes-table-filters">
          <label class="classes-filter-field">
            <span>Subject</span>
            <select v-model="subjectFilter" aria-label="Filter presentations by subject">
              <option value="">All subjects</option>
              <option v-for="subject in subjects" :key="subject.id" :value="String(subject.id)">{{ subject.label }}</option>
            </select>
          </label>
          <label class="classes-filter-field">
            <span>Source</span>
            <select v-model="sourceFilter" aria-label="Filter presentations by data source">
              <option value="">All sources</option>
              <option value="pipeline">Official pipeline</option>
              <option value="simulator">Simulator</option>
              <option value="mixed">Mixed sources</option>
            </select>
          </label>
          <label class="classes-filter-field">
            <span>Engagement</span>
            <select v-model="engagementBand" aria-label="Filter presentations by engagement level">
              <option value="">All scores</option>
              <option value="high">High (60%+)</option>
              <option value="moderate">Moderate (40–59%)</option>
              <option value="low">Low (&lt; 40%)</option>
              <option value="none">No data</option>
            </select>
          </label>
          <button v-if="hasFilters" type="button" class="classes-filter-reset" @click="resetFilters">Reset</button>
        </div>

        <div v-if="loading" class="p-10 text-center text-sm text-gray-500" role="status">Loading presentation insights…</div>
        <div v-else-if="error" class="p-10 text-center">
          <p class="text-sm text-red-600" role="alert">{{ error }}</p>
          <button type="button" class="btn-secondary mt-4" @click="loadInsights">Try again</button>
        </div>
        <div v-else-if="!filteredRows.length" class="p-10 text-center text-sm text-gray-500">
          {{ hasFilters ? 'No presentations match the current filters.' : 'Run classroom sessions with uploaded presentations to compare engagement here.' }}
          <button v-if="hasFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetFilters">Reset filters</button>
        </div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'title')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'title') !== 'none' }" @click="toggleSort('title')">
                    Presentation <span aria-hidden="true">{{ sortArrow(ordering, 'title') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3">Subjects</th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'session_count')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'session_count') !== 'none' }" @click="toggleSort('session_count')">
                    Sessions <span aria-hidden="true">{{ sortArrow(ordering, 'session_count') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'average_engagement')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'average_engagement') !== 'none' }" @click="toggleSort('average_engagement')">
                    Avg. Engagement <span aria-hidden="true">{{ sortArrow(ordering, 'average_engagement') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3">Session Range</th>
                <th class="px-5 py-3">Best / Lowest Slide</th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'total_alerts')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'total_alerts') !== 'none' }" @click="toggleSort('total_alerts')">
                    Alerts <span aria-hidden="true">{{ sortArrow(ordering, 'total_alerts') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, index) in pagedRows"
                :key="row.key"
                :class="{ 'bg-[var(--primary-tint)]/45': row.key === selectedKey }"
              >
                <td data-label="Presentation" data-primary class="px-5 py-4">
                  <div class="flex items-start gap-2.5">
                    <span class="mt-0.5 inline-flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full bg-gray-100 text-xs font-semibold text-gray-600 tabular-nums">
                      {{ (currentPage - 1) * pageSize + index + 1 }}
                    </span>
                    <div class="min-w-0">
                      <strong class="block text-sm font-semibold text-gray-900">{{ row.title }}</strong>
                      <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-gray-500">
                        <span v-if="groupBy === 'title' && row.deck_count > 1" class="rounded-md bg-indigo-50 px-2 py-0.5 font-semibold text-indigo-700">
                          {{ row.deck_count }} decks combined
                        </span>
                        <span class="rounded-full px-2 py-0.5 font-medium" :class="sourceBadgeClass(row.data_source)">
                          {{ row.data_source_label }}
                        </span>
                      </div>
                    </div>
                  </div>
                </td>
                <td data-label="Subjects" class="px-5 py-4 text-xs text-gray-600">
                  {{ row.subjects.join(', ') || '—' }}
                </td>
                <td data-label="Sessions" class="px-5 py-4 tabular-nums text-gray-700">
                  {{ row.session_count }}
                  <span class="block text-xs text-gray-400">Last: {{ formatDate(row.last_session_date) }}</span>
                </td>
                <td data-label="Avg. Engagement" class="px-5 py-4">
                  <div class="flex flex-col items-start gap-1">
                    <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold tabular-nums" :class="presentationEngagementBadgeClass(row.average_engagement)">
                      {{ formatPercent(row.average_engagement) }}
                    </span>
                    <span
                      v-if="row.improvement"
                      class="inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums"
                      :class="trendBadgeClass(row.improvement.status)"
                      :title="`First run ${row.improvement.first_engagement}% → Latest run ${row.improvement.latest_engagement}%`"
                    >
                      {{ row.improvement.change > 0 ? '+' : '' }}{{ row.improvement.change }}% vs 1st run
                    </span>
                  </div>
                </td>
                <td data-label="Session Range" class="px-5 py-4 text-xs tabular-nums text-gray-600">
                  <template v-if="row.high_session_engagement !== null">
                    <span class="font-semibold text-gray-900">{{ row.high_session_engagement }}%</span> high ·
                    <span>{{ row.low_session_engagement }}%</span> low
                  </template>
                  <template v-else>—</template>
                </td>
                <td data-label="Best / Lowest Slide" class="px-5 py-4 text-xs text-gray-600">
                  <template v-if="row.best_slide">
                    <span class="block">Best: <strong class="text-gray-900">Slide {{ row.best_slide.slide_number }}</strong> ({{ row.best_slide.engaged }}%)</span>
                    <span v-if="row.lowest_slide && row.lowest_slide.slide_number !== row.best_slide.slide_number" class="block text-gray-500">
                      Lowest: Slide {{ row.lowest_slide.slide_number }} ({{ row.lowest_slide.engaged }}%)
                    </span>
                  </template>
                  <template v-else>—</template>
                </td>
                <td data-label="Alerts" class="px-5 py-4 tabular-nums text-gray-600">
                  {{ row.total_alerts }}
                </td>
                <td data-label="Actions" data-actions class="px-5 py-4">
                  <div class="platform-row-actions">
                    <button
                      type="button"
                      class="platform-action-button"
                      @click="loadDetail(row.key, { scroll: true })"
                    >
                      {{ row.key === selectedKey ? 'Comparing' : 'Compare' }}
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <PaginationControls
          class="platform-pagination"
          :page="currentPage"
          :count="filteredRows.length"
          :page-size="pageSize"
          :disabled="loading"
          @change="page => { currentPage = page }"
        />
      </section>
    </div>

    <div v-if="selectedKey" ref="detailSectionRef" class="platform-data-panel page-card overflow-hidden">
      <section class="classes-panel overflow-hidden" aria-label="Same-presentation comparison">
        <div class="classes-panel-heading classes-panel-header border-b border-gray-200">
          <div>
            <h2 class="font-bold text-gray-900">
              {{ detail?.presentation?.title || 'Presentation Breakdown' }}
            </h2>
            <p class="mt-1 text-xs text-gray-500">
              <template v-if="detail?.presentation">
                Generalized across {{ detail.presentation.session_count }} {{ detail.presentation.session_count === 1 ? 'session' : 'sessions' }}
                <template v-if="detail.presentation.deck_count > 1"> ({{ detail.presentation.deck_count }} matching decks)</template>
                · Overall engagement: <strong class="text-gray-900">{{ formatPercent(detail.presentation.average_engagement) }}</strong>
                <template v-if="detail.presentation.improvement">
                  · First → Latest:
                  <strong class="text-gray-900">
                    {{ detail.presentation.improvement.first_engagement }}% → {{ detail.presentation.improvement.latest_engagement }}%
                    ({{ detail.presentation.improvement.change > 0 ? '+' : '' }}{{ detail.presentation.improvement.change }}%)
                  </strong>
                </template>
              </template>
              <template v-else>Loading slide averages and session comparison…</template>
            </p>
          </div>
          <div v-if="detailSlidesWithData.length" class="flex flex-wrap items-center gap-3 text-xs text-gray-500">
            <span v-for="category in categories" :key="category.key" class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-sm" :style="{ background: category.color }" />
              {{ category.label }}
            </span>
          </div>
        </div>

        <div v-if="detailLoading" class="p-10 text-center text-sm text-gray-500" role="status">Loading presentation comparison…</div>
        <div v-else-if="detailError" class="p-10 text-center">
          <p class="text-sm text-red-600" role="alert">{{ detailError }}</p>
          <button type="button" class="btn-secondary mt-4" @click="loadDetail(selectedKey)">Try again</button>
        </div>
        <template v-else-if="detail">
          <div class="border-b border-gray-200 p-6">
            <div class="mb-3">
              <h3 class="text-sm font-semibold text-navy">Generalized Slide-by-Slide Engagement</h3>
              <p class="mt-0.5 text-xs text-gray-500">
                Aggregated engagement distribution per slide number across all sessions that presented this deck.
              </p>
            </div>
            <div v-if="detailSlidesWithData.length" class="h-64">
              <canvas ref="slideChartCanvas" aria-label="Generalized slide engagement chart" />
            </div>
            <p v-else class="py-6 text-center text-sm text-gray-400">
              No classified slide engagement detections recorded for this presentation yet.
            </p>
          </div>

          <div class="classes-panel-heading classes-panel-header">
            <div>
              <h3 class="font-bold text-gray-900">Sessions Using This Presentation</h3>
              <p class="mt-1 text-xs text-gray-500">
                Compare how the same presentation performed across different classes, rooms, dates, and teachers.
              </p>
            </div>
            <div class="classes-panel-actions">
              <span class="classes-count-pill">
                {{ filteredDetailSessions.length }} {{ filteredDetailSessions.length === 1 ? 'session' : 'sessions' }}
              </span>
            </div>
          </div>

          <div class="classes-table-filters">
            <label class="classes-filter-field">
              <span>Search</span>
              <input v-model="sessionSearch" type="search" placeholder="Subject, room, teacher…" aria-label="Filter sessions using this presentation">
            </label>
            <label class="classes-filter-field">
              <span>Source</span>
              <select v-model="sessionSourceFilter" aria-label="Filter sessions by data source">
                <option value="">All sources</option>
                <option value="pipeline">Official pipeline</option>
                <option value="simulator">Simulator</option>
                <option value="mixed">Mixed sources</option>
              </select>
            </label>
            <button v-if="hasSessionFilters" type="button" class="classes-filter-reset" @click="resetSessionFilters">Reset</button>
          </div>

          <div v-if="!filteredDetailSessions.length" class="p-10 text-center text-sm text-gray-500">
            No sessions match the current filters.
            <button v-if="hasSessionFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetSessionFilters">Reset filters</button>
          </div>
          <div v-else class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
              <thead>
                <tr>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'session_date')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'session_date') !== 'none' }" @click="toggleSessionSort('session_date')">
                      Date <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'session_date') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'subject_code')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'subject_code') !== 'none' }" @click="toggleSessionSort('subject_code')">
                      Subject <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'subject_code') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3">Classroom</th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'teacher_name')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'teacher_name') !== 'none' }" @click="toggleSessionSort('teacher_name')">
                      Teacher <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'teacher_name') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'average_engagement')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'average_engagement') !== 'none' }" @click="toggleSessionSort('average_engagement')">
                      Engagement <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'average_engagement') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'alerts')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'alerts') !== 'none' }" @click="toggleSessionSort('alerts')">
                      Alerts <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'alerts') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3">Source</th>
                  <th class="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="session in pagedDetailSessions" :key="session.id">
                  <td data-label="Date" data-primary class="px-5 py-4 font-semibold text-gray-900">
                    {{ formatDate(session.session_date) }}
                    <span class="block text-xs font-normal text-gray-500">Class #{{ session.id }}</span>
                  </td>
                  <td data-label="Subject" class="px-5 py-4 text-gray-700">
                    <span class="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-bold text-indigo-700">{{ session.subject_code }}</span>
                    <span class="block mt-1 text-xs text-gray-600">{{ session.subject_name }}</span>
                  </td>
                  <td data-label="Classroom" class="px-5 py-4 text-gray-600">{{ session.classroom }}</td>
                  <td data-label="Teacher" class="px-5 py-4 text-gray-700">{{ session.teacher_name }}</td>
                  <td data-label="Engagement" class="px-5 py-4">
                    <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold tabular-nums" :class="presentationEngagementBadgeClass(session.average_engagement)">
                      {{ formatPercent(session.average_engagement) }}
                    </span>
                  </td>
                  <td data-label="Alerts" class="px-5 py-4 tabular-nums text-gray-600">{{ session.alerts }}</td>
                  <td data-label="Source" class="px-5 py-4">
                    <span class="rounded-full px-2.5 py-0.5 text-xs font-medium" :class="sourceBadgeClass(session.data_source)">
                      {{ session.data_source_label }}
                    </span>
                  </td>
                  <td data-label="Actions" data-actions class="px-5 py-4">
                    <div class="platform-row-actions">
                      <button
                        type="button"
                        class="platform-action-button"
                        @click="emit('open-session', session.id)"
                      >
                        View Session →
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <PaginationControls
            class="platform-pagination"
            :page="sessionPage"
            :count="filteredDetailSessions.length"
            :page-size="pageSize"
            :disabled="detailLoading"
            @change="page => { sessionPage = page }"
          />
        </template>
      </section>
    </div>
  </div>
</template>
