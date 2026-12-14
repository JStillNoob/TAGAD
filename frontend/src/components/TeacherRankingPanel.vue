<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Chart, registerables } from 'chart.js'
import PaginationControls from './PaginationControls.vue'
import {
  fetchTeacherRanking,
  fetchTeacherRankingDetail,
  presentationEngagementBadgeClass,
} from '../analytics'
import { nextTableSort, sortArrow, sortDirection } from '../classManagement'
import { currentTheme } from '../theme'

Chart.register(...registerables)

const emit = defineEmits(['open-session'])

const pageSize = 10
const search = ref('')
const presentationFilter = ref('')
const subjectFilter = ref('')
const sourceFilter = ref('')
const engagementBand = ref('')
const ordering = ref('')
const currentPage = ref(1)

const loading = ref(true)
const error = ref('')
const selectedPresentationTitle = ref('')
const summary = ref({
  teachers_analyzed: 0,
  total_teachers: 0,
  total_sessions: 0,
  overall_average_engagement: null,
  top_teacher: null,
  needs_support_teacher: null,
})
const presentations = ref([])
const subjects = ref([])
const rows = ref([])

const selectedTeacherId = ref(null)
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const detailSectionRef = ref(null)
const sessionSearch = ref('')
const sessionSourceFilter = ref('')
const sessionOrdering = ref('')
const sessionPage = ref(1)
const progressChartCanvas = ref(null)
let progressChart = null
let searchTimer = null

const hasFilters = computed(() => Boolean(
  search.value.trim()
  || presentationFilter.value
  || subjectFilter.value
  || sourceFilter.value
  || engagementBand.value
  || ordering.value,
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
      session.presentation_title,
      session.subject_code,
      session.subject_name,
      session.classroom,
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
  if (statusKey === 'declining') return `Needs coaching (${sign}${delta}%)`
  return `Steady (${sign}${delta}%)`
}

function rankBadgeClass(rank) {
  if (rank === 1) return 'bg-emerald-50 text-emerald-700'
  if (rank === 2) return 'bg-indigo-50 text-indigo-700'
  if (rank === 3) return 'bg-amber-50 text-amber-800'
  return 'bg-gray-100 text-gray-600'
}

function resolvedColor(value) {
  const token = value.startsWith('var(') ? value.slice(4, -1) : value
  return token.startsWith('--')
    ? getComputedStyle(document.documentElement).getPropertyValue(token).trim()
    : token
}

function destroyProgressChart() {
  if (progressChart) progressChart.destroy()
  progressChart = null
}

async function renderProgressChart() {
  destroyProgressChart()
  const points = detail.value?.progress?.points || []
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

async function loadDetail(teacherId, { scroll = false } = {}) {
  if (!teacherId) {
    selectedTeacherId.value = null
    detail.value = null
    detailError.value = ''
    destroyProgressChart()
    return
  }
  selectedTeacherId.value = teacherId
  sessionPage.value = 1
  sessionSearch.value = ''
  sessionSourceFilter.value = ''
  sessionOrdering.value = ''
  detailLoading.value = true
  detailError.value = ''
  try {
    detail.value = await fetchTeacherRankingDetail(teacherId, {
      subject: subjectFilter.value,
      presentation: presentationFilter.value,
    })
  } catch (requestError) {
    detail.value = null
    detailError.value = requestError.message || 'Unable to load teacher breakdown.'
  } finally {
    detailLoading.value = false
  }
  await renderProgressChart()
  if (scroll) {
    await nextTick()
    detailSectionRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

async function loadRanking() {
  loading.value = true
  error.value = ''
  currentPage.value = 1
  try {
    const response = await fetchTeacherRanking({
      search: search.value.trim(),
      subject: subjectFilter.value,
      presentation: presentationFilter.value,
    })
    selectedPresentationTitle.value = response.selected_presentation_title || ''
    summary.value = response.summary
    presentations.value = response.presentations || []
    subjects.value = response.subjects || []
    rows.value = response.results || []

    const available = filteredRows.value
    if (available.length) {
      const stillPresent = available.some((row) => row.teacher_id === selectedTeacherId.value)
      const nextId = stillPresent ? selectedTeacherId.value : available[0].teacher_id
      await loadDetail(nextId)
    } else {
      await loadDetail(null)
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load teacher ranking.'
    rows.value = []
    await loadDetail(null)
  } finally {
    loading.value = false
  }
}

function filterByPresentationKey(key) {
  presentationFilter.value = presentationFilter.value === key ? '' : key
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
  presentationFilter.value = ''
  subjectFilter.value = ''
  sourceFilter.value = ''
  engagementBand.value = ''
  ordering.value = ''
  currentPage.value = 1
  loadRanking()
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
watch([presentationFilter, subjectFilter], () => loadRanking())
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    loadRanking()
  }, 250)
})
watch(currentTheme, renderProgressChart)

onMounted(loadRanking)
onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  destroyProgressChart()
})
</script>

<template>
  <div class="space-y-6">
    <div class="analytics-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="9" cy="8" r="3" /><circle cx="17" cy="9" r="2" /><path d="M3 19a6 6 0 0 1 12 0m-1.5-4.3A5 5 0 0 1 21 19" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Teachers Ranked</div>
          <div class="analytics-stat-value">{{ summary.teachers_analyzed }}</div>
          <div class="analytics-stat-note">
            {{ summary.total_sessions }} {{ summary.total_sessions === 1 ? 'session' : 'sessions' }} across {{ summary.total_teachers }} {{ summary.total_teachers === 1 ? 'teacher' : 'teachers' }}
          </div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M2 12h4l2-6 4 12 2-6h8" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">School Avg. Engagement</div>
          <div class="analytics-stat-value">{{ formatPercent(summary.overall_average_engagement) }}</div>
          <div class="analytics-stat-note truncate" :title="selectedPresentationTitle || 'Weighted across classified detections'">
            {{ selectedPresentationTitle ? `For: ${selectedPresentationTitle}` : 'Weighted across classified detections' }}
          </div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="m12 3 2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.8 6.2 21l1.1-6.5L2.6 9.8l6.5-.9L12 3Z" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Top Performing Teacher</div>
          <div class="analytics-stat-value">{{ summary.top_teacher ? formatPercent(summary.top_teacher.average_engagement) : '—' }}</div>
          <div class="analytics-stat-note truncate" :title="summary.top_teacher?.teacher_name || ''">
            {{ summary.top_teacher ? summary.top_teacher.teacher_name : 'No analyzed teachers yet' }}
          </div>
        </div>
      </div>

      <div class="stat-card analytics-stat-card" :class="{ 'kpi-is-alert': Boolean(summary.needs_support_teacher) }">
        <span class="analytics-stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 9v4m0 4h.01M10.3 3.9 2.6 17.3A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.7L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          </svg>
        </span>
        <div class="analytics-stat-copy">
          <div class="analytics-stat-title">Coaching Priority</div>
          <div class="analytics-stat-value" :class="{ 'analytics-stat-value-alert': Boolean(summary.needs_support_teacher) }">
            {{ summary.needs_support_teacher ? formatPercent(summary.needs_support_teacher.average_engagement) : '—' }}
          </div>
          <div class="analytics-stat-note truncate" :title="summary.needs_support_teacher?.teacher_name || ''">
            {{ summary.needs_support_teacher ? summary.needs_support_teacher.teacher_name : 'Compare 2+ teachers to rank' }}
          </div>
        </div>
      </div>
    </div>

    <div class="platform-data-panel page-card overflow-hidden">
      <section class="classes-panel overflow-hidden" aria-label="Teacher engagement ranking">
        <div class="classes-panel-heading classes-panel-header">
          <div>
            <h2 class="font-bold text-gray-900">
              {{ selectedPresentationTitle ? `Teacher Ranking — ${selectedPresentationTitle}` : 'Teacher Engagement Ranking' }}
            </h2>
            <p class="mt-1 text-xs text-gray-500">
              {{ selectedPresentationTitle
                ? 'Teachers ranked by average classroom engagement while presenting this specific PPTX.'
                : 'Rank teachers by average engagement across all classes, or pick a specific PPTX below to see who achieved the highest engagement with that lesson.' }}
            </p>
          </div>
          <div class="classes-panel-actions">
            <span class="classes-count-pill">
              {{ filteredRows.length }} {{ filteredRows.length === 1 ? 'teacher' : 'teachers' }}
            </span>
          </div>
        </div>

        <div class="classes-table-filters">
          <label class="classes-filter-field">
            <span>Presentation (PPTX)</span>
            <select v-model="presentationFilter" aria-label="Filter teacher ranking by presentation">
              <option value="">All presentations (Overall)</option>
              <option v-for="pres in presentations" :key="pres.key" :value="pres.key">
                {{ pres.title }} ({{ pres.session_count }})
              </option>
            </select>
          </label>
          <label class="classes-filter-field">
            <span>Subject</span>
            <select v-model="subjectFilter" aria-label="Filter teacher ranking by subject">
              <option value="">All subjects</option>
              <option v-for="subject in subjects" :key="subject.id" :value="String(subject.id)">
                {{ subject.label }}
              </option>
            </select>
          </label>
          <label class="classes-filter-field">
            <span>Search Teacher</span>
            <input v-model="search" type="search" placeholder="Name or username…" aria-label="Search teacher ranking">
          </label>
          <label class="classes-filter-field">
            <span>Engagement</span>
            <select v-model="engagementBand" aria-label="Filter by engagement band">
              <option value="">All levels</option>
              <option value="high">High (60%+)</option>
              <option value="moderate">Moderate (40–59%)</option>
              <option value="low">Needs coaching (&lt;40%)</option>
              <option value="none">No data yet</option>
            </select>
          </label>
          <label class="classes-filter-field">
            <span>Source</span>
            <select v-model="sourceFilter" aria-label="Filter by data source">
              <option value="">All sources</option>
              <option value="pipeline">Official pipeline</option>
              <option value="simulator">Simulator</option>
              <option value="mixed">Mixed sources</option>
              <option value="none">No data</option>
            </select>
          </label>
          <button v-if="hasFilters" type="button" class="classes-filter-reset" @click="resetFilters">Reset</button>
        </div>

        <div v-if="loading" class="p-10 text-center text-sm text-gray-500" role="status">Loading teacher ranking…</div>
        <div v-else-if="error" class="p-10 text-center">
          <p class="text-sm text-red-600" role="alert">{{ error }}</p>
          <button type="button" class="btn-secondary mt-4" @click="loadRanking">Try again</button>
        </div>
        <div v-else-if="!filteredRows.length" class="p-10 text-center text-sm text-gray-500">
          {{ hasFilters ? 'No teachers match the current filters.' : 'No classroom sessions with engagement data have been recorded yet.' }}
          <button v-if="hasFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetFilters">Reset filters</button>
        </div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'teacher_name')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'teacher_name') !== 'none' }" @click="toggleSort('teacher_name')">
                    Rank &amp; Teacher <span aria-hidden="true">{{ sortArrow(ordering, 'teacher_name') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3">Subjects</th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'session_count')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'session_count') !== 'none' }" @click="toggleSort('session_count')">
                    Sessions <span aria-hidden="true">{{ sortArrow(ordering, 'session_count') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'presentation_count')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'presentation_count') !== 'none' }" @click="toggleSort('presentation_count')">
                    PPTX Decks <span aria-hidden="true">{{ sortArrow(ordering, 'presentation_count') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3" :aria-sort="sortDirection(ordering, 'average_engagement')">
                  <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(ordering, 'average_engagement') !== 'none' }" @click="toggleSort('average_engagement')">
                    Avg. Engagement <span aria-hidden="true">{{ sortArrow(ordering, 'average_engagement') }}</span>
                  </button>
                </th>
                <th class="px-5 py-3">Class Range</th>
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
                v-for="row in pagedRows"
                :key="row.teacher_id"
                :class="{ 'bg-[var(--primary-tint)]/45': row.teacher_id === selectedTeacherId }"
              >
                <td data-label="Teacher" data-primary class="px-5 py-4">
                  <div class="flex items-start gap-2.5">
                    <span
                      class="mt-0.5 inline-flex h-7 min-w-7 px-1.5 flex-shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums"
                      :class="rankBadgeClass(row.rank)"
                    >
                      {{ row.rank ? `#${row.rank}` : '—' }}
                    </span>
                    <div class="min-w-0">
                      <strong class="block text-sm font-semibold text-gray-900">{{ row.teacher_name }}</strong>
                      <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-gray-500">
                        <span>@{{ row.username }}</span>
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
                <td data-label="PPTX Decks" class="px-5 py-4 tabular-nums text-gray-700">
                  {{ row.presentation_count }}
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
                      :title="`First class ${row.improvement.first_engagement}% → Latest class ${row.improvement.latest_engagement}%`"
                    >
                      {{ row.improvement.change > 0 ? '+' : '' }}{{ row.improvement.change }}% vs 1st class
                    </span>
                  </div>
                </td>
                <td data-label="Class Range" class="px-5 py-4 text-xs tabular-nums text-gray-600">
                  <template v-if="row.high_session_engagement !== null">
                    <span class="font-semibold text-gray-900">{{ row.high_session_engagement }}%</span> high ·
                    <span>{{ row.low_session_engagement }}%</span> low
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
                      @click="loadDetail(row.teacher_id, { scroll: true })"
                    >
                      {{ row.teacher_id === selectedTeacherId ? 'Inspecting' : 'Inspect' }}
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

    <div v-if="selectedTeacherId" ref="detailSectionRef" class="platform-data-panel page-card overflow-hidden">
      <section class="classes-panel overflow-hidden" aria-label="Teacher performance breakdown">
        <div class="classes-panel-heading classes-panel-header border-b border-gray-200">
          <div>
            <h2 class="font-bold text-gray-900">
              {{ detail?.teacher?.teacher_name || 'Teacher Breakdown' }}
            </h2>
            <p class="mt-1 text-xs text-gray-500">
              <template v-if="detail?.teacher">
                {{ detail.teacher.session_count }} {{ detail.teacher.session_count === 1 ? 'session' : 'sessions' }}
                <template v-if="selectedPresentationTitle"> on <strong>{{ selectedPresentationTitle }}</strong></template>
                · Average engagement: <strong class="text-gray-900">{{ formatPercent(detail.teacher.average_engagement) }}</strong>
              </template>
              <template v-else>Loading teacher session history and progression…</template>
            </p>
          </div>
          <span
            v-if="detail?.progress"
            class="inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold tabular-nums"
            :class="trendBadgeClass(detail.progress.status)"
          >
            {{ formatTrendLabel(detail.progress.status, detail.progress.delta) }}
          </span>
        </div>

        <div v-if="detailLoading" class="p-10 text-center text-sm text-gray-500" role="status">Loading teacher performance…</div>
        <div v-else-if="detailError" class="p-10 text-center">
          <p class="text-sm text-red-600" role="alert">{{ detailError }}</p>
          <button type="button" class="btn-secondary mt-4" @click="loadDetail(selectedTeacherId)">Try again</button>
        </div>
        <template v-else-if="detail">
          <div class="border-b border-gray-200 p-6 space-y-4">
            <div>
              <h3 class="text-sm font-semibold text-navy">Engagement Trend Over Time</h3>
              <p class="mt-0.5 text-xs text-gray-600">{{ detail.progress.takeaway }}</p>
            </div>
            <div v-if="detail.progress.points && detail.progress.points.length >= 2" class="h-56">
              <canvas ref="progressChartCanvas" aria-label="Teacher engagement progress chart" />
            </div>
            <p v-else class="rounded-xl border border-gray-200 px-4 py-4 text-center text-xs text-gray-500">
              At least 2 analyzed sessions are needed to plot this teacher’s trend line.
            </p>

            <div v-if="detail.presentations?.length" class="space-y-2 pt-1">
              <p class="text-xs font-semibold text-gray-600">
                Presentations Taught (click a PPTX to rank all teachers on that exact lesson)
              </p>
              <div class="flex flex-wrap gap-2">
                <button
                  v-for="pres in detail.presentations"
                  :key="pres.key"
                  type="button"
                  class="inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium transition"
                  :class="presentationFilter === pres.key
                    ? 'border-[var(--primary-action)] bg-[var(--primary-tint)] text-[var(--primary-dark)] font-semibold'
                    : 'border-gray-200 bg-white text-gray-700 hover:border-[var(--primary)]'"
                  @click="filterByPresentationKey(pres.key)"
                >
                  <span class="truncate max-w-[220px]">{{ pres.title }}</span>
                  <span class="rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums" :class="presentationEngagementBadgeClass(pres.average_engagement)">
                    {{ formatPercent(pres.average_engagement) }}
                  </span>
                </button>
              </div>
            </div>
          </div>

          <div class="classes-panel-heading classes-panel-header">
            <div>
              <h3 class="font-bold text-gray-900">Sessions Conducted by {{ detail.teacher.teacher_name }}</h3>
              <p class="mt-1 text-xs text-gray-500">
                Inspect any session below to review per-slide breakdowns and teaching recommendations.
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
              <input v-model="sessionSearch" type="search" placeholder="Presentation, subject, room…" aria-label="Filter teacher sessions">
            </label>
            <label class="classes-filter-field">
              <span>Source</span>
              <select v-model="sessionSourceFilter" aria-label="Filter teacher sessions by source">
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
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'presentation_title')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'presentation_title') !== 'none' }" @click="toggleSessionSort('presentation_title')">
                      Presentation <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'presentation_title') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(sessionOrdering, 'subject_code')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(sessionOrdering, 'subject_code') !== 'none' }" @click="toggleSessionSort('subject_code')">
                      Subject <span aria-hidden="true">{{ sortArrow(sessionOrdering, 'subject_code') }}</span>
                    </button>
                  </th>
                  <th class="px-5 py-3">Classroom</th>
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
                  <td data-label="Presentation" class="px-5 py-4 font-medium text-gray-900">
                    {{ session.presentation_title }}
                  </td>
                  <td data-label="Subject" class="px-5 py-4 text-gray-700">
                    <span class="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-bold text-indigo-700">{{ session.subject_code }}</span>
                    <span class="block mt-1 text-xs text-gray-600">{{ session.subject_name }}</span>
                  </td>
                  <td data-label="Classroom" class="px-5 py-4 text-gray-600">{{ session.classroom }}</td>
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
