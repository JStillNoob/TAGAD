<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  fetchAnalyticsSessions,
  fetchSessionAnalytics,
  normalizeRecommendations,
  presentationEngagementBadgeClass,
} from '../analytics'

const emit = defineEmits(['open-session'])

const categories = [
  { key: 'engaged', label: 'Engaged', color: 'var(--state-engaged)' },
  { key: 'attentive', label: 'Attentive', color: 'var(--state-attentive)' },
  { key: 'confused', label: 'Confused', color: 'var(--state-confused)' },
  { key: 'bored', label: 'Bored', color: 'var(--state-bored)' },
  { key: 'disengaged', label: 'Disengaged', color: 'var(--state-disengaged)' },
]

const sessions = ref([])
const loadingSessions = ref(true)
const listError = ref('')

const leftId = ref('')
const rightId = ref('')
const samePresentationOnly = ref(false)

const leftData = ref(null)
const rightData = ref(null)
const loadingLeft = ref(false)
const loadingRight = ref(false)
const leftError = ref('')
const rightError = ref('')
let leftSeq = 0
let rightSeq = 0

function formatDate(value) {
  return value
    ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))
    : '—'
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.max(0, Math.round(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const remaining = total % 60
  if (hours) return `${hours}h ${minutes}m`
  return `${minutes}:${String(remaining).padStart(2, '0')}`
}

function formatPercent(value) {
  return value === null || value === undefined ? '—' : `${value}%`
}

function sessionOptionLabel(session) {
  const title = session.presentation_title ? `${session.presentation_title} — ` : ''
  return `${title}${formatDate(session.session_date)} · ${session.subject_code} (${session.classroom}) · Class #${session.id}`
}

const leftPresentationTitle = computed(() => (
  (leftData.value?.session?.presentation_title || '').trim().toLowerCase()
))

const rightSessionOptions = computed(() => {
  if (!samePresentationOnly.value || !leftPresentationTitle.value) {
    return sessions.value
  }
  const leftIdStr = String(leftId.value)
  return sessions.value.filter((item) => {
    if (String(item.id) === leftIdStr) return true
    if (item.presentation_title) {
      return item.presentation_title.trim().toLowerCase() === leftPresentationTitle.value
    }
    return true
  })
})

const sameSessionSelected = computed(() => (
  Boolean(leftId.value && rightId.value && String(leftId.value) === String(rightId.value))
))

const leftRecommendations = computed(() => normalizeRecommendations(leftData.value?.insights))
const rightRecommendations = computed(() => normalizeRecommendations(rightData.value?.insights))

const comparisonVerdict = computed(() => {
  if (sameSessionSelected.value) return null
  if (!leftData.value || !rightData.value) return null
  const scoreA = leftData.value.summary?.average_engagement
  const scoreB = rightData.value.summary?.average_engagement
  if (scoreA === null || scoreA === undefined || scoreB === null || scoreB === undefined) {
    return {
      status: 'neutral',
      badge: 'Not enough data yet',
      text: 'One of the selected sessions has no classified engagement detections yet.',
    }
  }
  const delta = Number((scoreB - scoreA).toFixed(1))
  if (delta >= 3) {
    return {
      status: 'up',
      badge: `Session 2 is +${delta}% higher`,
      text: `Engagement rose from ${scoreA}% in Session 1 to ${scoreB}% in Session 2.`,
    }
  }
  if (delta <= -3) {
    return {
      status: 'down',
      badge: `Session 2 is ${delta}% lower`,
      text: `Engagement dropped from ${scoreA}% in Session 1 to ${scoreB}% in Session 2.`,
    }
  }
  const sign = delta > 0 ? '+' : ''
  return {
    status: 'steady',
    badge: `About the same (${sign}${delta}%)`,
    text: `Both sessions had similar engagement (${scoreA}% vs ${scoreB}%).`,
  }
})

function verdictBadgeClass(status) {
  return {
    up: 'bg-emerald-50 text-emerald-700',
    down: 'bg-amber-50 text-amber-800',
    steady: 'bg-indigo-50 text-indigo-700',
    neutral: 'bg-gray-100 text-gray-600',
  }[status] || 'bg-gray-100 text-gray-600'
}

async function loadSide(side, id) {
  const isLeft = side === 'left'
  const seq = isLeft ? ++leftSeq : ++rightSeq
  if (!id) {
    if (isLeft) {
      leftData.value = null
      leftError.value = ''
      loadingLeft.value = false
    } else {
      rightData.value = null
      rightError.value = ''
      loadingRight.value = false
    }
    return
  }
  if (isLeft) {
    loadingLeft.value = true
    leftError.value = ''
  } else {
    loadingRight.value = true
    rightError.value = ''
  }
  try {
    const data = await fetchSessionAnalytics(id)
    if ((isLeft && seq !== leftSeq) || (!isLeft && seq !== rightSeq)) return
    if (isLeft) leftData.value = data
    else rightData.value = data
  } catch (error) {
    if ((isLeft && seq !== leftSeq) || (!isLeft && seq !== rightSeq)) return
    if (isLeft) {
      leftData.value = null
      leftError.value = error.message || 'Unable to load Session 1.'
    } else {
      rightData.value = null
      rightError.value = error.message || 'Unable to load Session 2.'
    }
  } finally {
    if (isLeft && seq === leftSeq) loadingLeft.value = false
    if (!isLeft && seq === rightSeq) loadingRight.value = false
  }
}

function swapSessions() {
  const prevLeft = leftId.value
  leftId.value = rightId.value
  rightId.value = prevLeft
}

async function loadSessionList() {
  loadingSessions.value = true
  listError.value = ''
  try {
    const response = await fetchAnalyticsSessions({ page: 1, pageSize: 50 })
    sessions.value = response.results || []
    if (sessions.value.length >= 2) {
      // Put earlier session on the left and latest session on the right so reading Left -> Right feels natural
      leftId.value = String(sessions.value[1].id)
      rightId.value = String(sessions.value[0].id)
    } else if (sessions.value.length === 1) {
      leftId.value = String(sessions.value[0].id)
      rightId.value = ''
    }
  } catch (error) {
    listError.value = error.message || 'Unable to load sessions for comparison.'
  } finally {
    loadingSessions.value = false
  }
}

watch(leftId, (id) => loadSide('left', id))
watch(rightId, (id) => loadSide('right', id))
onMounted(loadSessionList)
</script>

<template>
  <div class="space-y-5">
    <div v-if="loadingSessions" class="page-card p-10 text-center text-sm text-gray-500" role="status">
      Loading your sessions…
    </div>

    <div v-else-if="listError" class="page-card p-10 text-center">
      <p class="text-sm text-red-600" role="alert">{{ listError }}</p>
      <button type="button" class="btn-secondary mt-4" @click="loadSessionList">Try again</button>
    </div>

    <div v-else-if="sessions.length < 2" class="page-card p-10 text-center space-y-2">
      <h2 class="text-base font-semibold text-navy">Need at least 2 sessions to compare</h2>
      <p class="text-sm text-gray-500">
        Once you have run two classroom sessions, they will appear here side by side so you can compare engagement and slide performance.
      </p>
    </div>

    <template v-else>
      <section class="page-card p-5" aria-label="Comparison summary">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="min-w-0">
            <h2 class="text-base font-semibold text-navy">Side-by-Side Session Comparison</h2>
            <p class="mt-0.5 text-xs text-gray-500">
              Pick any two sessions below — the same presentation or two different ones — to compare them side by side.
            </p>
          </div>
          <div class="flex flex-wrap items-center gap-3">
            <label class="inline-flex items-center gap-2 text-xs font-medium text-gray-600 cursor-pointer">
              <input
                v-model="samePresentationOnly"
                type="checkbox"
                class="h-4 w-4 rounded border-gray-300"
              >
              Same PPT only
            </label>
            <button type="button" class="btn-secondary min-h-10 px-3.5 py-2 text-xs" @click="swapSessions">
              Swap Left &amp; Right
            </button>
          </div>
        </div>

        <div
          v-if="sameSessionSelected"
          class="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800"
          role="status"
        >
          You selected the same session on both sides. Pick a different session on the right to compare.
        </div>

        <div
          v-else-if="comparisonVerdict"
          class="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-200 px-4 py-3"
        >
          <div class="flex flex-wrap items-center gap-2.5">
            <span
              class="inline-flex rounded-full px-3 py-1 text-xs font-semibold tabular-nums"
              :class="verdictBadgeClass(comparisonVerdict.status)"
            >
              {{ comparisonVerdict.badge }}
            </span>
            <span class="text-sm text-gray-700">{{ comparisonVerdict.text }}</span>
          </div>
          <span
            v-if="leftData?.session?.presentation_title && rightData?.session?.presentation_title"
            class="text-xs font-medium text-gray-500"
          >
            {{ leftData.session.presentation_title.trim().toLowerCase() === rightData.session.presentation_title.trim().toLowerCase()
              ? 'Comparing same presentation'
              : 'Comparing different presentations' }}
          </span>
        </div>
      </section>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <!-- LEFT: SESSION 1 -->
        <section class="page-card p-5 space-y-5" aria-label="Session 1 comparison card">
          <div>
            <label for="compare-session-left" class="block text-xs font-semibold text-gray-600">
              Session 1 (Left)
            </label>
            <select
              id="compare-session-left"
              v-model="leftId"
              class="mt-1.5 min-h-11 w-full rounded-xl border border-gray-200 bg-white px-3.5 py-2 text-sm text-navy outline-none focus:border-brand"
            >
              <option v-for="session in sessions" :key="`left-${session.id}`" :value="String(session.id)">
                {{ sessionOptionLabel(session) }}
              </option>
            </select>
          </div>

          <div v-if="loadingLeft" class="py-10 text-center text-sm text-gray-500" role="status">
            Loading Session 1…
          </div>
          <div v-else-if="leftError" class="py-8 text-center">
            <p class="text-sm text-red-600" role="alert">{{ leftError }}</p>
            <button type="button" class="btn-secondary mt-3 text-xs" @click="loadSide('left', leftId)">Retry</button>
          </div>
          <template v-else-if="leftData">
            <div class="flex items-start justify-between gap-3 border-b border-gray-200 pb-4">
              <div class="min-w-0">
                <h3 class="text-base font-semibold text-navy truncate" :title="leftData.session.presentation_title">
                  {{ leftData.session.presentation_title || 'Untitled Presentation' }}
                </h3>
                <p class="mt-0.5 text-xs text-gray-500">
                  {{ leftData.session.subject_code }} · {{ leftData.session.classroom }} · {{ formatDate(leftData.session.session_date) }}
                </p>
              </div>
              <button
                type="button"
                class="platform-action-button flex-shrink-0"
                @click="emit('open-session', leftData.session.id)"
              >
                Full Report →
              </button>
            </div>

            <div class="grid grid-cols-3 gap-3">
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Engaged</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ formatPercent(leftData.summary.average_engagement) }}
                </p>
              </div>
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Duration</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ formatDuration(leftData.session.duration_seconds) }}
                </p>
              </div>
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Peak Students</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ leftData.summary.students_detected ?? 0 }}
                </p>
              </div>
            </div>

            <div v-if="leftData.has_data" class="space-y-2">
              <p class="text-xs font-semibold text-gray-600">Overall Engagement Mix</p>
              <div class="flex h-3 w-full overflow-hidden rounded-full bg-gray-100">
                <span
                  v-for="cat in categories"
                  :key="`left-bar-${cat.key}`"
                  :style="{ width: `${leftData.distribution?.[cat.key] || 0}%`, background: cat.color }"
                  :title="`${cat.label}: ${leftData.distribution?.[cat.key] || 0}%`"
                />
              </div>
              <div class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-600 tabular-nums">
                <span v-for="cat in categories" :key="`left-leg-${cat.key}`" class="inline-flex items-center gap-1">
                  <span class="h-2 w-2 rounded-full" :style="{ background: cat.color }" />
                  {{ cat.label }}: <strong class="text-navy">{{ leftData.distribution?.[cat.key] ?? 0 }}%</strong>
                </span>
              </div>
            </div>

            <div class="space-y-2">
              <p class="text-xs font-semibold text-gray-600">Slide-by-Slide Engagement</p>
              <div v-if="leftData.slides?.length" class="divide-y divide-gray-100 rounded-xl border border-gray-200">
                <div
                  v-for="slide in leftData.slides"
                  :key="`left-slide-${slide.slide_number}`"
                  class="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                >
                  <div class="min-w-0">
                    <span class="font-semibold text-navy">Slide {{ slide.slide_number }}</span>
                    <span class="ml-2 text-gray-500">{{ formatDuration(slide.duration_seconds) }}</span>
                  </div>
                  <span
                    class="inline-flex rounded-full px-2.5 py-0.5 font-semibold tabular-nums"
                    :class="presentationEngagementBadgeClass(slide.engaged)"
                  >
                    {{ formatPercent(slide.engaged) }} engaged
                  </span>
                </div>
              </div>
              <p v-else class="rounded-xl border border-gray-200 p-4 text-center text-xs text-gray-400">
                No slide engagement data recorded for this session.
              </p>
            </div>

            <div v-if="leftRecommendations.length" class="rounded-xl border border-gray-200 p-3.5 text-xs">
              <p class="font-semibold text-navy">Top Takeaway</p>
              <p class="mt-1 text-gray-600">{{ leftRecommendations[0].summary }} {{ leftRecommendations[0].action }}</p>
            </div>
          </template>
        </section>

        <!-- RIGHT: SESSION 2 -->
        <section class="page-card p-5 space-y-5" aria-label="Session 2 comparison card">
          <div>
            <label for="compare-session-right" class="block text-xs font-semibold text-gray-600">
              Session 2 (Right)
            </label>
            <select
              id="compare-session-right"
              v-model="rightId"
              class="mt-1.5 min-h-11 w-full rounded-xl border border-gray-200 bg-white px-3.5 py-2 text-sm text-navy outline-none focus:border-brand"
            >
              <option v-for="session in rightSessionOptions" :key="`right-${session.id}`" :value="String(session.id)">
                {{ sessionOptionLabel(session) }}
              </option>
            </select>
          </div>

          <div v-if="loadingRight" class="py-10 text-center text-sm text-gray-500" role="status">
            Loading Session 2…
          </div>
          <div v-else-if="rightError" class="py-8 text-center">
            <p class="text-sm text-red-600" role="alert">{{ rightError }}</p>
            <button type="button" class="btn-secondary mt-3 text-xs" @click="loadSide('right', rightId)">Retry</button>
          </div>
          <template v-else-if="rightData">
            <div class="flex items-start justify-between gap-3 border-b border-gray-200 pb-4">
              <div class="min-w-0">
                <h3 class="text-base font-semibold text-navy truncate" :title="rightData.session.presentation_title">
                  {{ rightData.session.presentation_title || 'Untitled Presentation' }}
                </h3>
                <p class="mt-0.5 text-xs text-gray-500">
                  {{ rightData.session.subject_code }} · {{ rightData.session.classroom }} · {{ formatDate(rightData.session.session_date) }}
                </p>
              </div>
              <button
                type="button"
                class="platform-action-button flex-shrink-0"
                @click="emit('open-session', rightData.session.id)"
              >
                Full Report →
              </button>
            </div>

            <div class="grid grid-cols-3 gap-3">
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Engaged</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ formatPercent(rightData.summary.average_engagement) }}
                </p>
              </div>
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Duration</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ formatDuration(rightData.session.duration_seconds) }}
                </p>
              </div>
              <div class="rounded-xl border border-gray-200 p-3">
                <p class="text-[11px] font-semibold text-gray-500">Peak Students</p>
                <p class="mt-1 text-xl font-semibold tabular-nums text-navy">
                  {{ rightData.summary.students_detected ?? 0 }}
                </p>
              </div>
            </div>

            <div v-if="rightData.has_data" class="space-y-2">
              <p class="text-xs font-semibold text-gray-600">Overall Engagement Mix</p>
              <div class="flex h-3 w-full overflow-hidden rounded-full bg-gray-100">
                <span
                  v-for="cat in categories"
                  :key="`right-bar-${cat.key}`"
                  :style="{ width: `${rightData.distribution?.[cat.key] || 0}%`, background: cat.color }"
                  :title="`${cat.label}: ${rightData.distribution?.[cat.key] || 0}%`"
                />
              </div>
              <div class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-600 tabular-nums">
                <span v-for="cat in categories" :key="`right-leg-${cat.key}`" class="inline-flex items-center gap-1">
                  <span class="h-2 w-2 rounded-full" :style="{ background: cat.color }" />
                  {{ cat.label }}: <strong class="text-navy">{{ rightData.distribution?.[cat.key] ?? 0 }}%</strong>
                </span>
              </div>
            </div>

            <div class="space-y-2">
              <p class="text-xs font-semibold text-gray-600">Slide-by-Slide Engagement</p>
              <div v-if="rightData.slides?.length" class="divide-y divide-gray-100 rounded-xl border border-gray-200">
                <div
                  v-for="slide in rightData.slides"
                  :key="`right-slide-${slide.slide_number}`"
                  class="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                >
                  <div class="min-w-0">
                    <span class="font-semibold text-navy">Slide {{ slide.slide_number }}</span>
                    <span class="ml-2 text-gray-500">{{ formatDuration(slide.duration_seconds) }}</span>
                  </div>
                  <span
                    class="inline-flex rounded-full px-2.5 py-0.5 font-semibold tabular-nums"
                    :class="presentationEngagementBadgeClass(slide.engaged)"
                  >
                    {{ formatPercent(slide.engaged) }} engaged
                  </span>
                </div>
              </div>
              <p v-else class="rounded-xl border border-gray-200 p-4 text-center text-xs text-gray-400">
                No slide engagement data recorded for this session.
              </p>
            </div>

            <div v-if="rightRecommendations.length" class="rounded-xl border border-gray-200 p-3.5 text-xs">
              <p class="font-semibold text-navy">Top Takeaway</p>
              <p class="mt-1 text-gray-600">{{ rightRecommendations[0].summary }} {{ rightRecommendations[0].action }}</p>
            </div>
          </template>
        </section>
      </div>
    </template>
  </div>
</template>
