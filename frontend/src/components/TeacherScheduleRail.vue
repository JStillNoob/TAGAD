<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  addCalendarDays,
  calendarDateKey,
  calendarWeekStart,
  formatCalendarDate,
  formatScheduleTime,
} from '../calendarDates'
import { fetchTeacherTimetable } from '../dashboard'

const todayIso = calendarDateKey(new Date())
const initialParts = todayIso.split('-').map(Number)

const viewYear = ref(initialParts[0])
const viewMonth = ref(initialParts[1] - 1)
const selectedDate = ref(todayIso)
const loading = ref(true)
const weekLoading = ref(false)
const error = ref('')

const selectedTerm = ref(null)
const slots = ref([])
const weeksByStart = ref({})

const weekdayHeaders = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

const monthHeading = computed(() => (
  new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(Date.UTC(viewYear.value, viewMonth.value, 1)))
))

const isViewingCurrentMonth = computed(() => (
  viewYear.value === initialParts[0] && viewMonth.value === initialParts[1] - 1
))

const selectedDateHeading = computed(() => {
  const formatted = formatCalendarDate(selectedDate.value)
  return selectedDate.value === todayIso ? `Today · ${formatted}` : formatted
})

function isoForUtc(year, monthIndex, day) {
  return new Date(Date.UTC(year, monthIndex, day)).toISOString().slice(0, 10)
}

function pythonWeekday(iso) {
  const jsDay = new Date(`${iso}T00:00:00Z`).getUTCDay()
  return (jsDay + 6) % 7
}

function withinTerm(iso) {
  const term = selectedTerm.value
  if (!term?.start_date || !term?.end_date) return false
  return iso >= term.start_date && iso <= term.end_date
}

function hasClassOnDate(iso) {
  const weekStart = calendarWeekStart(iso)
  const cachedWeek = weeksByStart.value[weekStart]
  if (cachedWeek) {
    const exact = cachedWeek.filter((row) => row.date === iso && !row.cancelled)
    if (exact.length) return true
  }
  if (!withinTerm(iso)) return false
  const dayIndex = pythonWeekday(iso)
  return slots.value.some((slot) => Number(slot.weekday) === dayIndex)
}

const calendarCells = computed(() => {
  const firstDay = new Date(Date.UTC(viewYear.value, viewMonth.value, 1))
  const startOffset = firstDay.getUTCDay()
  const gridStartIso = addCalendarDays(isoForUtc(viewYear.value, viewMonth.value, 1), -startOffset)
  const daysInMonth = new Date(Date.UTC(viewYear.value, viewMonth.value + 1, 0)).getUTCDate()
  const totalCells = startOffset + daysInMonth > 35 ? 42 : 35

  const cells = []
  for (let i = 0; i < totalCells; i += 1) {
    const iso = addCalendarDays(gridStartIso, i)
    const parts = iso.split('-').map(Number)
    cells.push({
      iso,
      dayNumber: parts[2],
      inMonth: parts[0] === viewYear.value && parts[1] - 1 === viewMonth.value,
      isToday: iso === todayIso,
      isSelected: iso === selectedDate.value,
      hasClasses: hasClassOnDate(iso),
    })
  }
  return cells
})

function statusMeta(item) {
  if (item.cancelled) return { label: 'Cancelled', cls: 'bg-gray-100 text-gray-500' }
  if (item.meeting_status === 'live') return { label: 'Live', cls: 'bg-emerald-50 text-emerald-700' }
  if (item.meeting_status === 'preparing') return { label: 'Preparing', cls: 'bg-amber-50 text-amber-700' }
  if (item.meeting_status === 'ended') return { label: 'Completed', cls: 'bg-indigo-50 text-indigo-700' }
  return { label: 'Scheduled', cls: 'bg-[var(--primary-tint)] text-[var(--primary-dark)]' }
}

const agendaItems = computed(() => {
  const iso = selectedDate.value
  const weekStart = calendarWeekStart(iso)
  const cachedWeek = weeksByStart.value[weekStart] || []
  const exact = cachedWeek
    .filter((row) => row.date === iso)
    .map((row) => ({
      key: `occ-${row.id}`,
      subjectId: row.subject?.id,
      subjectCode: row.subject?.code || 'Class',
      subjectName: row.subject?.name || '',
      section: row.subject?.section || '',
      room: row.subject?.room || '',
      timeRange: `${formatScheduleTime(row.starts_at)} - ${formatScheduleTime(row.ends_at)}`,
      cancelled: Boolean(row.cancelled),
      meetingId: row.meeting_id || null,
      meetingStatus: row.meeting_status || null,
      status: statusMeta(row),
      to: row.meeting_status === 'ended' && row.meeting_id
        ? { path: '/analytics', query: { session: String(row.meeting_id) } }
        : { path: '/session', query: row.subject?.id ? { subject: String(row.subject.id) } : {} },
    }))
  if (exact.length) return exact

  if (!withinTerm(iso)) return []
  const dayIndex = pythonWeekday(iso)
  return slots.value
    .filter((slot) => Number(slot.weekday) === dayIndex)
    .map((slot) => ({
      key: `slot-${slot.id}-${iso}`,
      subjectId: slot.subject?.id,
      subjectCode: slot.subject?.code || 'Class',
      subjectName: slot.subject?.name || '',
      section: slot.subject?.section || '',
      room: slot.subject?.room || '',
      timeRange: `${formatScheduleTime(slot.start_time)} - ${formatScheduleTime(slot.end_time)}`,
      cancelled: false,
      meetingId: null,
      meetingStatus: null,
      status: statusMeta({}),
      to: { path: '/session', query: slot.subject?.id ? { subject: String(slot.subject.id) } : {} },
    }))
})

async function loadWeek(iso, { initial = false } = {}) {
  const weekStart = calendarWeekStart(iso)
  if (!initial && weeksByStart.value[weekStart]) return
  if (initial) loading.value = true
  else weekLoading.value = true
  error.value = ''
  try {
    const data = await fetchTeacherTimetable({ start: weekStart })
    selectedTerm.value = data.selected_term || null
    slots.value = data.slots || []
    if (data.week_start) {
      weeksByStart.value = {
        ...weeksByStart.value,
        [data.week_start]: data.week_dates || [],
      }
    }
  } catch (requestError) {
    error.value = requestError.message || 'Unable to load class schedule.'
  } finally {
    loading.value = false
    weekLoading.value = false
  }
}

function shiftMonth(delta) {
  const next = new Date(Date.UTC(viewYear.value, viewMonth.value + delta, 1))
  viewYear.value = next.getUTCFullYear()
  viewMonth.value = next.getUTCMonth()
}

function jumpToToday() {
  viewYear.value = initialParts[0]
  viewMonth.value = initialParts[1] - 1
  selectDay(todayIso)
}

function selectDay(iso) {
  selectedDate.value = iso
  const parts = iso.split('-').map(Number)
  viewYear.value = parts[0]
  viewMonth.value = parts[1] - 1
  loadWeek(iso)
}

onMounted(() => loadWeek(todayIso, { initial: true }))
</script>

<template>
  <aside class="teacher-schedule-rail page-card p-5" aria-label="Class calendar and agenda">
    <div class="teacher-calendar-header">
      <button
        type="button"
        class="teacher-calendar-nav"
        aria-label="Previous month"
        @click="shiftMonth(-1)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
      </button>
      <div class="text-center min-w-0">
        <h2 class="text-sm font-semibold text-navy truncate">{{ monthHeading }}</h2>
      </div>
      <button
        type="button"
        class="teacher-calendar-nav"
        aria-label="Next month"
        @click="shiftMonth(1)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6" /></svg>
      </button>
    </div>

    <div v-if="!isViewingCurrentMonth || selectedDate !== todayIso" class="mt-2 flex justify-center">
      <button type="button" class="text-xs font-semibold text-brand hover:underline" @click="jumpToToday">
        Back to today
      </button>
    </div>

    <div class="teacher-calendar-weekdays mt-4" aria-hidden="true">
      <span v-for="day in weekdayHeaders" :key="day">{{ day }}</span>
    </div>

    <div class="teacher-calendar-grid mt-1.5" role="grid" :aria-label="monthHeading">
      <button
        v-for="cell in calendarCells"
        :key="cell.iso"
        type="button"
        class="teacher-calendar-day"
        :class="{
          'is-outside': !cell.inMonth,
          'is-today': cell.isToday,
          'is-selected': cell.isSelected,
        }"
        :aria-pressed="cell.isSelected"
        :aria-label="`${formatCalendarDate(cell.iso, { weekday: true })}${cell.hasClasses ? ', has scheduled classes' : ''}`"
        @click="selectDay(cell.iso)"
      >
        <span>{{ cell.dayNumber }}</span>
        <span v-if="cell.hasClasses" class="teacher-calendar-dot" aria-hidden="true"></span>
      </button>
    </div>

    <div class="mt-5 border-t border-gray-200 pt-5">
      <div class="flex items-center justify-between gap-2 mb-3">
        <div class="min-w-0">
          <h3 class="text-sm font-semibold text-navy">Agenda</h3>
          <p class="text-xs text-gray-400 mt-0.5 truncate">{{ selectedDateHeading }}</p>
        </div>
        <RouterLink
          :to="{ path: '/classes', query: { section: 'my_schedule' } }"
          class="text-xs font-semibold text-brand hover:underline flex-shrink-0"
        >
          My Schedule
        </RouterLink>
      </div>

      <p v-if="error" class="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700" role="alert">
        {{ error }}
      </p>
      <p v-else-if="loading || weekLoading" class="py-6 text-center text-xs text-gray-400">
        Loading classes…
      </p>
      <div v-else-if="!agendaItems.length" class="rounded-xl border border-gray-200 px-4 py-5 text-center">
        <p class="text-xs font-medium text-gray-500">No classes scheduled for this date.</p>
        <p v-if="!selectedTerm" class="mt-1 text-[11px] text-gray-400">Published class timetables appear here automatically.</p>
      </div>
      <div v-else class="space-y-2.5">
        <RouterLink
          v-for="item in agendaItems"
          :key="item.key"
          :to="item.to"
          class="teacher-agenda-item"
          :class="{ 'is-cancelled': item.cancelled }"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-[11px] font-semibold text-gray-500">{{ item.timeRange }}</span>
            <span class="rounded-full px-2 py-0.5 text-[11px] font-semibold flex-shrink-0" :class="item.status.cls">
              {{ item.status.label }}
            </span>
          </div>
          <p class="mt-1 text-sm font-semibold text-navy truncate">
            {{ item.subjectCode }}<template v-if="item.subjectName"> · {{ item.subjectName }}</template>
          </p>
          <p class="mt-0.5 text-xs text-gray-500 truncate">
            {{ [item.room ? `Room ${item.room}` : '', item.section].filter(Boolean).join(' · ') || 'Classroom session' }}
          </p>
        </RouterLink>
      </div>
    </div>

    <div class="mt-5 border-t border-gray-200 pt-4 teacher-actions-panel">
      <h3 class="text-xs font-semibold uppercase tracking-wide text-gray-400 mb-2.5">Quick Actions</h3>
      <div class="space-y-1 text-sm teacher-action-list">
        <RouterLink to="/session" class="block rounded-lg px-3 py-2 text-gray-600 hover:bg-gray-50">
          Start Monitoring
          <span class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="m7 4 13 8-13 8V4Z" /></svg></span>
          <span class="teacher-action-arrow" aria-hidden="true">→</span>
        </RouterLink>
        <RouterLink to="/reports" class="block rounded-lg px-3 py-2 text-gray-600 hover:bg-gray-50">
          View Reports
          <span class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h3v-6H4v6Zm6 0h3V9h-3v11Zm6 0h3V4h-3v16Z" /></svg></span>
          <span class="teacher-action-arrow" aria-hidden="true">→</span>
        </RouterLink>
        <RouterLink :to="{ path: '/classes', query: { section: 'my_schedule' } }" class="block rounded-lg px-3 py-2 text-gray-600 hover:bg-gray-50">
          My Schedule
          <span class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18v13H3zM8 21l4-4 4 4" /></svg></span>
          <span class="teacher-action-arrow" aria-hidden="true">→</span>
        </RouterLink>
      </div>
    </div>
  </aside>
</template>
