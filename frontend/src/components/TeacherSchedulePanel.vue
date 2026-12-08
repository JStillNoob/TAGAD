<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  addCalendarDays,
  calendarDateKey,
  calendarWeekStart,
  formatCalendarDate,
  formatCalendarRange,
  formatScheduleTime,
} from '../calendarDates'
import { fetchTeacherTimetable } from '../classManagement'

const emit = defineEmits(['go-subjects'])

const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const viewMode = ref('week')
const loading = ref(true)
const error = ref('')
const terms = ref([])
const selectedTerm = ref(null)
const selectedTermId = ref('')
const slots = ref([])
const weekDates = ref([])
const selectedDate = ref('')
let requestCounter = 0

const weekStart = computed(() => (
  selectedDate.value ? calendarWeekStart(selectedDate.value) : ''
))
const weekDays = computed(() => (
  weekStart.value
    ? days.map((name, index) => ({ name, date: addCalendarDays(weekStart.value, index) }))
    : []
))
const weekTitle = computed(() => (
  weekDays.value.length ? formatCalendarRange(weekDays.value[0].date, weekDays.value[6].date) : ''
))
const todayKey = computed(() => (
  selectedTerm.value?.timezone
    ? calendarDateKey(new Date(), selectedTerm.value.timezone)
    : calendarDateKey(new Date(), 'Asia/Manila')
))
const selectedDayRows = computed(() => (
  weekDates.value.filter((row) => row.date === selectedDate.value)
))
const groupedWeeklySlots = computed(() => (
  days
    .map((name, day) => ({
      name,
      rows: slots.value.filter((row) => row.weekday === day),
    }))
    .filter((group) => group.rows.length)
))
const hasAnySchedule = computed(() => slots.value.length > 0 || weekDates.value.length > 0)

function statusMeta(row) {
  if (row.cancelled) return { label: 'Cancelled', badgeClass: 'badge-disengaged' }
  if (row.meeting_status === 'live') return { label: 'Live now', badgeClass: 'badge-engaged' }
  if (row.meeting_status === 'ended') return { label: 'Completed', badgeClass: 'badge-attentive' }
  if (row.meeting_status === 'preparing') return { label: 'Preparing', badgeClass: 'badge-confused' }
  if (row.makeup) return { label: 'Makeup class', badgeClass: 'badge-bored' }
  return { label: 'Scheduled', badgeClass: 'badge-attentive' }
}

async function loadTimetable({ term = selectedTermId.value, start = weekStart.value } = {}) {
  const requestId = ++requestCounter
  loading.value = true
  error.value = ''
  try {
    const query = {}
    if (term) query.term = term
    if (start) query.start = start
    const data = await fetchTeacherTimetable(query)
    if (requestId !== requestCounter) return
    terms.value = data.terms || []
    selectedTerm.value = data.selected_term || null
    selectedTermId.value = data.selected_term ? String(data.selected_term.id) : ''
    slots.value = data.slots || []
    weekDates.value = data.week_dates || []
    if (!selectedDate.value && data.selected_term) {
      selectedDate.value = calendarDateKey(new Date(), data.selected_term.timezone)
    }
  } catch (requestError) {
    if (requestId === requestCounter) {
      error.value = requestError.message || 'Unable to load your teaching schedule.'
    }
  } finally {
    if (requestId === requestCounter) loading.value = false
  }
}

function selectToday() {
  selectedDate.value = todayKey.value
}

function changeWeek(offset) {
  if (!selectedDate.value) return
  selectedDate.value = addCalendarDays(selectedDate.value, offset)
}

function onTermChange() {
  selectedDate.value = ''
  loadTimetable({ term: selectedTermId.value, start: '' })
}

watch(weekStart, (value, previous) => {
  if (value && previous && value !== previous && selectedTermId.value) {
    loadTimetable({ term: selectedTermId.value, start: value })
  }
})

onMounted(() => loadTimetable({ term: '', start: '' }))
</script>

<template>
  <section id="my_schedule-panel" class="page-card space-y-5 p-5" role="tabpanel" aria-labelledby="my_schedule-tab my-schedule-title">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 id="my-schedule-title" class="text-lg font-semibold text-navy">My Teaching Schedule</h2>
        <p class="mt-1 text-xs text-gray-500">
          Published classes assigned to you<template v-if="selectedTerm"> · {{ selectedTerm.academic_year }} · {{ selectedTerm.name }}</template>.
        </p>
      </div>
      <div v-if="selectedTerm" class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          :class="viewMode === 'week' ? 'btn-primary' : 'btn-secondary'"
          @click="viewMode = 'week'"
        >
          This Week
        </button>
        <button
          type="button"
          :class="viewMode === 'timetable' ? 'btn-primary' : 'btn-secondary'"
          @click="viewMode = 'timetable'"
        >
          Weekly Timetable
        </button>
      </div>
    </div>

    <div v-if="terms.length > 1" class="max-w-xs">
      <label class="logs-filter-field">
        Academic Term
        <select v-model="selectedTermId" :disabled="loading" @change="onTermChange">
          <option v-for="item in terms" :key="item.id" :value="String(item.id)">
            {{ item.academic_year }} · {{ item.name }}
          </option>
        </select>
      </label>
    </div>

    <p v-if="error" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ error }}</p>

    <div v-if="loading && !selectedTerm" class="py-10 text-center text-sm text-gray-400" role="status">
      Loading your schedule…
    </div>

    <div v-else-if="!selectedTerm || (!loading && !hasAnySchedule && viewMode === 'timetable')" class="rounded-xl border border-gray-200 p-8 text-center">
      <h3 class="font-semibold text-navy">No published schedule assigned yet</h3>
      <p class="mt-2 text-sm text-gray-500">
        When your administrator publishes a term timetable for your classes, it will appear here. You can still start classes anytime from My Subjects.
      </p>
      <button type="button" class="btn-secondary mt-4" @click="emit('go-subjects')">View My Subjects</button>
    </div>

    <template v-else-if="viewMode === 'week' && selectedDate">
      <div class="rounded-xl border border-gray-200 p-3 sm:p-4">
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 class="font-semibold text-navy">{{ weekTitle }}</h3>
          <div class="flex flex-wrap gap-2" role="group" aria-label="Week navigation">
            <button type="button" class="btn-secondary" :disabled="loading" @click="changeWeek(-7)">Previous</button>
            <button type="button" class="btn-secondary" :disabled="loading" @click="selectToday">Today</button>
            <button type="button" class="btn-secondary" :disabled="loading" @click="changeWeek(7)">Next</button>
          </div>
        </div>
        <div class="grid grid-cols-7 gap-1 sm:gap-2" role="group" aria-label="Days in selected week">
          <button
            v-for="day in weekDays"
            :key="day.date"
            type="button"
            class="teacher-schedule-day min-w-0 rounded-xl border px-0 py-2 text-sm sm:px-2"
            :class="{
              'teacher-schedule-day-selected': day.date === selectedDate,
              'teacher-schedule-day-today': day.date === todayKey && day.date !== selectedDate,
            }"
            :aria-pressed="day.date === selectedDate"
            :aria-label="formatCalendarDate(day.date, { weekday: true })"
            @click="selectedDate = day.date"
          >
            <span class="block text-xs">{{ day.name.slice(0, 3) }}</span>
            <time :datetime="day.date" class="block font-semibold">{{ Number(day.date.slice(-2)) }}</time>
          </button>
        </div>
      </div>

      <h3 class="font-semibold text-navy">{{ formatCalendarDate(selectedDate, { weekday: true }) }}</h3>

      <div v-if="loading" class="py-6 text-center text-sm text-gray-400" role="status">Loading classes for this week…</div>
      <div v-else-if="!selectedDayRows.length" class="rounded-xl border border-gray-200 p-6 text-center">
        <p class="text-sm text-gray-500">No scheduled classes on this date.</p>
        <div class="mt-3 flex flex-wrap justify-center gap-2">
          <button v-if="slots.length" type="button" class="btn-secondary" @click="viewMode = 'timetable'">View Weekly Timetable</button>
          <button type="button" class="btn-secondary" @click="emit('go-subjects')">Go to My Subjects</button>
        </div>
      </div>
      <div v-else class="overflow-hidden rounded-xl border border-gray-200">
        <table class="app-data-table responsive-data-table logs-table w-full text-left text-sm" aria-label="Scheduled classes on selected date">
          <thead>
            <tr>
              <th class="px-5 py-3 text-xs font-semibold uppercase">Time</th>
              <th class="px-5 py-3 text-xs font-semibold uppercase">Subject</th>
              <th class="px-5 py-3 text-xs font-semibold uppercase">Section</th>
              <th class="px-5 py-3 text-xs font-semibold uppercase">Classroom</th>
              <th class="px-5 py-3 text-xs font-semibold uppercase">Status</th>
              <th class="px-5 py-3 text-right text-xs font-semibold uppercase">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in selectedDayRows" :key="row.id">
              <td data-label="Time" data-primary class="px-5 py-3.5 font-semibold text-navy whitespace-nowrap">
                {{ formatScheduleTime(row.starts_at) }}–{{ formatScheduleTime(row.ends_at) }}
              </td>
              <td data-label="Subject" class="px-5 py-3.5">
                <span class="font-semibold text-navy">{{ row.subject.code }}</span>
                <span class="block text-xs text-gray-500">{{ row.subject.name }}</span>
              </td>
              <td data-label="Section" class="px-5 py-3.5 text-gray-600">{{ row.subject.section || '—' }}</td>
              <td data-label="Classroom" class="px-5 py-3.5 text-gray-600">{{ row.subject.room }}</td>
              <td data-label="Status" class="px-5 py-3.5">
                <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold" :class="statusMeta(row).badgeClass">
                  {{ statusMeta(row).label }}
                </span>
              </td>
              <td data-label="Action" data-actions class="px-5 py-3.5 text-right">
                <RouterLink
                  v-if="!row.cancelled && row.meeting_status === 'ended' && row.meeting_id"
                  :to="{ path: '/analytics', query: { session: row.meeting_id } }"
                  class="reports-action-btn"
                >
                  View Analytics
                </RouterLink>
                <RouterLink
                  v-else-if="!row.cancelled"
                  :to="`/session?subject=${row.subject.id}`"
                  class="reports-action-btn reports-action-primary"
                >
                  Open Live Session
                </RouterLink>
                <span v-else class="text-xs text-gray-400">No session</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-else-if="viewMode === 'timetable'">
      <div v-if="!groupedWeeklySlots.length" class="rounded-xl border border-gray-200 p-6 text-center text-sm text-gray-500">
        No recurring weekly slots published for this term yet.
      </div>
      <div v-else class="space-y-4">
        <div v-for="group in groupedWeeklySlots" :key="group.name" class="overflow-hidden rounded-xl border border-gray-200">
          <div class="border-b border-gray-200 px-5 py-3">
            <h3 class="text-sm font-semibold text-navy">{{ group.name }}</h3>
          </div>
          <table class="app-data-table responsive-data-table logs-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-2.5 text-xs font-semibold uppercase">Time</th>
                <th class="px-5 py-2.5 text-xs font-semibold uppercase">Subject</th>
                <th class="px-5 py-2.5 text-xs font-semibold uppercase">Section</th>
                <th class="px-5 py-2.5 text-xs font-semibold uppercase">Classroom</th>
                <th class="px-5 py-2.5 text-right text-xs font-semibold uppercase">Action</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="slot in group.rows" :key="slot.id">
                <td data-label="Time" data-primary class="px-5 py-3 font-semibold text-navy whitespace-nowrap">
                  {{ formatScheduleTime(slot.start_time) }}–{{ formatScheduleTime(slot.end_time) }}
                </td>
                <td data-label="Subject" class="px-5 py-3">
                  <span class="font-semibold text-navy">{{ slot.subject.code }}</span>
                  <span class="block text-xs text-gray-500">{{ slot.subject.name }}</span>
                </td>
                <td data-label="Section" class="px-5 py-3 text-gray-600">{{ slot.subject.section || '—' }}</td>
                <td data-label="Classroom" class="px-5 py-3 text-gray-600">{{ slot.subject.room }}</td>
                <td data-label="Action" data-actions class="px-5 py-3 text-right">
                  <RouterLink :to="`/session?subject=${slot.subject.id}`" class="reports-action-btn reports-action-primary">
                    Start Session
                  </RouterLink>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.teacher-schedule-day { border-color: var(--border); background: var(--card); color: var(--text); }
.teacher-schedule-day:hover { background: var(--primary-tint); }
.teacher-schedule-day-today { border-color: var(--primary); }
.teacher-schedule-day-selected,
.teacher-schedule-day-selected:hover { background: var(--primary-action); border-color: var(--primary-action); color: #fff; }
</style>
