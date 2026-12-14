<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import AppDialog from './AppDialog.vue'
import AppConfirmDialog from './AppConfirmDialog.vue'
import DatePickerField from './DatePickerField.vue'
import SearchablePicker from './SearchablePicker.vue'
import SearchableSelectField from './SearchableSelectField.vue'
import TimePickerField from './TimePickerField.vue'
import { apiRequest } from '../api'
import {
  addCalendarDays,
  addMinutesToTime,
  calendarDateKey,
  calendarWeekStart,
  formatCalendarDate,
  formatCalendarRange,
  formatScheduleDuration,
  formatScheduleTime,
  parseScheduleTime,
  scheduleDurationMinutes,
  toTimeInputValue,
  weeklyDateRange,
} from '../calendarDates'
import { fetchConfigurationOptions } from '../configurationOptions'
import { compareScheduleTimes, getTimezoneOptions } from '../formControls'
import { useConfirmation } from '../useConfirmation'

const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const durationPresets = [
  { label: '+1 hr', minutes: 60 },
  { label: '+1.5 hrs', minutes: 90 },
  { label: '+2 hrs', minutes: 120 },
  { label: '+3 hrs', minutes: 180 },
]
const termsUrl = '/api/auth/academic-terms/'
const terms = ref([])
const pilot = ref(null)
const termId = ref('')
const term = computed(() => terms.value.find(item => item.id === Number(termId.value)))
const scheduleUrl = computed(() => `${termsUrl}${termId.value}/schedule/`)
const schedule = ref({ classes: [], slots: [], draft_count: 0 })
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const conflictSlot = ref(null)
const formError = ref('')
const modal = ref('')
const editingSlot = ref(null)
const editingClass = ref(null)
const dateSubject = ref(null)
const singleDate = ref(false)
const dates = ref([])
const editingTimetable = ref(false)
const termActions = ref(null)
const selectedDate = ref('')
const weekRows = ref([])
const loadingWeek = ref(false)
const weekError = ref('')
const query = ref('')
const roomFilter = ref('')
const teacherFilter = ref('')
const existingClass = ref('')
const copiedClasses = ref([])
const termForm = reactive({ id: null, academic_year: '', name: '', start_date: '', end_date: '', timezone: 'Asia/Manila' })
const classForm = reactive({ subject_code: '', subject_name: '', section: '', classroom: '', teacher: '' })
const slotForms = ref([])
const makeup = reactive({ date: '', start_time: '', end_time: '' })
const makeupOpen = ref(false)
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()
const termClosed = computed(() => term.value?.status === 'closed')
const scheduleReadOnly = computed(() => termClosed.value || Boolean(term.value?.has_ended))
const weekStart = computed(() => selectedDate.value && calendarWeekStart(selectedDate.value))
const weekDays = computed(() => days.map((name, index) => ({ name, date: addCalendarDays(weekStart.value, index) })))
const weekTitle = computed(() => formatCalendarRange(weekStart.value, weekDays.value[6].date))
const filterClasses = computed(() => editingTimetable.value ? schedule.value.classes : [
  ...schedule.value.classes, ...weekRows.value.map(row => row.subject),
])
const roomChoices = computed(() => new Map(filterClasses.value.map(item => [item.classroom, item.room])))
const teacherChoices = computed(() => new Map(filterClasses.value.map(item => [item.teacher_id, item.teacher])))
function matchesFilters({ subject }) {
  return (!roomFilter.value || roomFilter.value === subject.classroom)
    && (!teacherFilter.value || teacherFilter.value === subject.teacher_id)
    && `${subject.code} ${subject.name} ${subject.section}`.toLowerCase().includes(query.value.trim().toLowerCase())
}
const selectedDayRows = computed(() => weekRows.value.filter(row => row.date === selectedDate.value))
const visibleDates = computed(() => selectedDayRows.value.filter(matchesFilters))
const visibleDays = computed(() => days.map((name, day) => ({
  name, rows: schedule.value.slots.filter(row => row.weekday === day && matchesFilters(row)),
})).filter(day => day.rows.length))
const dialogTitle = computed(() => ({ term: termForm.id ? 'Edit Academic Term' : 'Create Academic Term',
  copy: 'Copy to a New Term', extend: 'Extend Academic Term',
  class: editingClass.value ? 'Edit Class' : editingSlot.value ? 'Edit Weekly Slot' : 'Add Class',
  dates: singleDate.value ? 'Class Date Details' : 'Class Dates' })[modal.value])
const timezoneOptions = computed(() => getTimezoneOptions(termForm.timezone))

const send = (url, method, data) => apiRequest(url, { method, ...(data ? { body: JSON.stringify(data) } : {}) })
const loadRooms = params => fetchConfigurationOptions('classrooms', params)
const loadTeachers = params => fetchConfigurationOptions('teachers', params)
const datesUrl = () => `${scheduleUrl.value}classes/${dateSubject.value.id}/dates/`
const classLabel = item => `${item.code} · ${item.section} · ${item.name}`
const meetingTimes = fields => ({
  ...fields, start_time: parseScheduleTime(fields.start_time), end_time: parseScheduleTime(fields.end_time),
})

function selectToday() {
  selectedDate.value = calendarDateKey(new Date(), term.value.timezone)
}

function clearFilters() {
  roomFilter.value = teacherFilter.value = query.value = ''
}

function changeWeek(offset) {
  selectedDate.value = addCalendarDays(selectedDate.value, offset)
}

let weekRequest = 0
async function loadWeek() {
  const request = ++weekRequest
  if (!term.value || !weekStart.value) return
  loadingWeek.value = true
  weekError.value = ''
  try {
    const rows = await apiRequest(`${scheduleUrl.value}week/?start=${weekStart.value}`)
    if (request !== weekRequest) return
    weekRows.value = rows
    if (!editingTimetable.value) {
      if (roomFilter.value && !roomChoices.value.has(roomFilter.value)) roomFilter.value = ''
      if (teacherFilter.value && !teacherChoices.value.has(teacherFilter.value)) teacherFilter.value = ''
    }
  } catch (failure) {
    if (request === weekRequest) weekError.value = failure.message
  } finally {
    if (request === weekRequest) loadingWeek.value = false
  }
}

function showTimetable(editing) {
  editingTimetable.value = editing
  clearFilters()
}

function dismissTermActions() {
  termActions.value.open = false
  termActions.value.querySelector('summary').focus()
}

async function loadTerms(selectId = termId.value) {
  const result = []
  for (let page = 1; ; page += 1) {
    const data = await apiRequest(`${termsUrl}?page=${page}`)
    result.push(...data.results)
    if (!data.next) break
  }
  terms.value = result
  const now = new Date()
  const current = result.find(item => (
    item.status === 'active' && !item.has_ended && item.start_date <= calendarDateKey(now, item.timezone)
  ))
  termId.value = selectId || current?.id || result[0]?.id || ''
}

let requestNumber = 0
async function loadSchedule() {
  if (!termId.value) return
  const request = ++requestNumber
  loading.value = true
  try {
    const data = await apiRequest(scheduleUrl.value)
    if (request === requestNumber) schedule.value = data
  } catch (failure) {
    if (request === requestNumber) error.value = failure.message
  } finally {
    if (request === requestNumber) loading.value = false
  }
}

onMounted(async () => {
  loading.value = true
  try {
    await Promise.all([loadTerms(), apiRequest('/api/auth/schedule-pilot/').then(data => { pilot.value = data })])
  } catch (failure) { error.value = failure.message }
  finally { if (!termId.value) loading.value = false }
})
watch(termId, () => {
  schedule.value = { classes: [], slots: [], draft_count: 0 }
  clearFilters()
  notice.value = error.value = ''
  conflictSlot.value = null
  if (term.value) selectToday()
  loadSchedule()
})
watch([termId, weekStart], () => {
  weekRows.value = []
  loadWeek()
})
watch(() => term.value?.timezone, zone => { if (zone) selectToday() })

function editTerm(item = null) {
  Object.assign(termForm, { id: null, academic_year: '', name: '', start_date: '', end_date: '', timezone: term.value?.timezone || 'Asia/Manila' }, item || {})
  formError.value = ''
  modal.value = 'term'
}

function copyTerm() {
  editTerm()
  copiedClasses.value = schedule.value.classes.map(item => item.id)
  modal.value = 'copy'
}

function extendTerm() {
  editTerm(term.value)
  modal.value = 'extend'
}

function closeTerm() {
  return runAction(async () => {
    if (!await requestConfirmation({
      title: 'Close this academic term?',
      description: `${term.value.name} will stop accepting new class sessions. Teachers can still save or finish a live class. Saved lessons and reports will remain available.`,
      confirmLabel: 'Close Term', cancelLabel: 'Keep Term Open',
    })) return
    await send(`${termsUrl}${termId.value}/close/`, 'POST')
    await loadTerms()
    await Promise.all([loadSchedule(), loadWeek()])
    notice.value = 'Term closed. Class history and saved lessons remain available.'
  })
}

function applyDuration(target, minutes) {
  if (!target.start_time) target.start_time = '08:00'
  target.end_time = addMinutesToTime(target.start_time, minutes)
}

function handleStartTimeChange(target) {
  if (!target.start_time) return
  const diff = compareScheduleTimes(target.start_time, target.end_time)
  if (!target.end_time || diff === null || diff <= 0) {
    target.end_time = addMinutesToTime(target.start_time, 60)
  }
}

function isDurationActive(target, minutes) {
  return scheduleDurationMinutes(target.start_time, target.end_time) === minutes
}

function newSlot() {
  return { weekdays: [], start_time: '08:00', end_time: '09:00', effective_start: term.value.start_date, effective_end: term.value.end_date }
}

function editClass(slot = null, subject = null) {
  editingSlot.value = slot
  editingClass.value = subject
  existingClass.value = ''
  Object.assign(classForm, { subject_code: subject?.code || '', subject_name: subject?.name || '', section: subject?.section || '', classroom: subject?.classroom || '', teacher: subject?.teacher_id || '' })
  slotForms.value = subject ? [] : [slot ? {
    weekdays: [slot.weekday], start_time: toTimeInputValue(slot.start_time), end_time: toTimeInputValue(slot.end_time),
    effective_start: slot.effective_start, effective_end: slot.effective_end,
  } : newSlot()]
  modal.value = 'class'
  formError.value = ''
}

async function runAction(action, { inDialog = false } = {}) {
  if (busy.value) return
  busy.value = true
  const message = inDialog ? formError : error
  message.value = ''
  try { await action() } catch (failure) {
    message.value = failure.message
    if (!inDialog) conflictSlot.value = Number(failure.fields?.schedule_id) || null
  } finally { busy.value = false }
}

function saveTerm() {
  return runAction(async () => {
    const { id, academic_year, name, start_date, end_date, timezone } = termForm
    if (modal.value === 'extend') {
      if (!end_date) throw new Error('Select a new end date.')
    } else {
      if (!start_date || !end_date) throw new Error('Select both start and end dates.')
      if (end_date < start_date) throw new Error('End date must be on or after the start date.')
      if (!timezone) throw new Error('Select a time zone.')
    }
    const draft = { academic_year, name, start_date, end_date, timezone }
    const action = modal.value
    const item = action === 'copy'
      ? await send(`${termsUrl}${termId.value}/copy/`, 'POST', { ...draft, subject_ids: copiedClasses.value })
      : action === 'extend'
        ? await send(`${termsUrl}${termId.value}/extend/`, 'POST', { end_date })
        : await send(id ? `${termsUrl}${id}/` : termsUrl, id ? 'PATCH' : 'POST', draft)
    await loadTerms(item.id)
    if (action === 'copy') showTimetable(true)
    modal.value = ''
    notice.value = action === 'copy' ? 'Draft term created. Review the copied schedule before publishing.'
      : action === 'extend' ? 'Term extended. Review and publish any classes for the added dates.' : 'Term saved.'
  }, { inDialog: true })
}

function saveClass() {
  return runAction(async () => {
    if (slotForms.value.some(slot => !slot.weekdays.length)) throw new Error('Select at least one day for each time slot.')
    for (const [index, slot] of slotForms.value.entries()) {
      if (!slot.start_time || !slot.end_time) throw new Error(`Select both start and end times for Weekly Slot ${index + 1}.`)
      const diff = compareScheduleTimes(slot.start_time, slot.end_time)
      if (diff !== null && diff <= 0) throw new Error(`Weekly Slot ${index + 1}: end time must be after start time.`)
      if (!slot.effective_start || !slot.effective_end) throw new Error(`Select first and last dates for Weekly Slot ${index + 1}.`)
      if (slot.effective_end < slot.effective_start) throw new Error(`Weekly Slot ${index + 1}: last date must be on or after the first date.`)
    }
    const slots = slotForms.value.flatMap(({ weekdays, ...fields }) => {
      const times = meetingTimes(fields)
      return weekdays.map(weekday => ({ ...times, weekday }))
    })
    if (editingClass.value) await send(`/api/auth/subjects/${editingClass.value.id}/`, 'PATCH', classForm)
    else if (editingSlot.value) await send(`${scheduleUrl.value}slots/${editingSlot.value.id}/`, 'PATCH', slots[0])
    else await send(scheduleUrl.value, 'POST', { slots, ...(existingClass.value ? { subject_id: existingClass.value } : { class: classForm }) })
    modal.value = ''
    error.value = ''
    conflictSlot.value = null
    notice.value = 'Draft saved. Publish the schedule when you are ready.'
    if (!editingTimetable.value) showTimetable(true)
    await loadSchedule()
  }, { inDialog: true })
}

function publishSchedule() {
  return runAction(async () => {
    const accepted = await requestConfirmation({ title: 'Publish schedule?', description: `${schedule.value.draft_count} draft changes will update the class timetable.`, confirmLabel: 'Publish Schedule', tone: 'primary' })
    if (!accepted) return
    await send(`${scheduleUrl.value}publish/`, 'POST')
    await loadTerms()
    await Promise.all([loadSchedule(), loadWeek()])
    conflictSlot.value = null
    notice.value = 'Schedule published.'
  })
}

function enableScheduledStarts() {
  return runAction(async () => {
    if (!await requestConfirmation({
      title: 'Enable scheduled starts?',
      description: 'Teachers will start from Today’s Classes. Confirm that the timetable is published and IT has set up the dedicated processing station.',
      confirmLabel: 'Enable Scheduled Starts', tone: 'primary',
    })) return
    pilot.value = await send('/api/auth/schedule-pilot/', 'POST')
    notice.value = 'Scheduled starts enabled for this organization.'
  })
}

function removeSlot(row) {
  return runAction(async () => {
    if (!await requestConfirmation({ title: 'Remove weekly slot?', description: `${classLabel(row.subject)} on ${days[row.weekday]} at ${formatScheduleTime(row.start_time)}. Published upcoming dates are removed when you publish the change.`, confirmLabel: 'Remove Slot' })) return
    await send(`${scheduleUrl.value}slots/${row.id}/`, 'DELETE')
    await loadSchedule()
  })
}

function openDates(subject, row = null) {
  singleDate.value = Boolean(row)
  dates.value = row ? [row] : []
  dateSubject.value = subject
  formError.value = ''
  makeupOpen.value = false
  Object.assign(makeup, { date: '', start_time: '08:00', end_time: '09:00' })
  modal.value = 'dates'
  if (!row) return runAction(async () => { dates.value = await apiRequest(datesUrl()) }, { inDialog: true })
}

function saveMakeup() {
  return runAction(async () => {
    if (!makeup.date) throw new Error('Select a makeup class date.')
    if (!makeup.start_time || !makeup.end_time) throw new Error('Select both start and end times for the makeup class.')
    const diff = compareScheduleTimes(makeup.start_time, makeup.end_time)
    if (diff !== null && diff <= 0) throw new Error('Makeup end time must be after start time.')
    const row = await send(datesUrl(), 'POST', meetingTimes(makeup))
    if (!dates.value.some(item => item.id === row.id)) {
      dates.value = [...dates.value, row].sort((first, second) => Date.parse(first.starts_at) - Date.parse(second.starts_at))
    }
    makeupOpen.value = false
    Object.assign(makeup, { date: '', start_time: '08:00', end_time: '09:00' })
    await loadWeek()
  }, { inDialog: true })
}

function cancelDate(row) {
  return runAction(async () => {
    if (!await requestConfirmation({ title: 'Cancel this class date?', description: `${classLabel(row.subject)} on ${formatCalendarDate(row.date, { weekday: true })} at ${formatScheduleTime(row.starts_at)}.`, confirmLabel: 'Cancel This Date', cancelLabel: 'Keep Class' })) return
    const updated = await send(`${scheduleUrl.value}dates/${row.id}/cancel/`, 'POST')
    dates.value = dates.value.map(item => item.id === updated.id ? updated : item)
    await loadWeek()
  }, { inDialog: true })
}
</script>

<template>
  <section id="schedule-panel" class="space-y-4 p-5" role="tabpanel" aria-labelledby="schedule-tab">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="text-base font-semibold text-navy">{{ editingTimetable ? 'Edit Weekly Timetable' : 'Class Schedule' }}</h2>
        <p class="mt-1 text-sm text-gray-500">{{ editingTimetable ? 'Publish weekly changes to update the dated schedule.' : 'Published weekly timetable dates for Today’s Classes. Classes added here automatically use their classroom’s cameras.' }}</p>
      </div>
      <div v-if="term" class="flex flex-wrap items-start gap-2">
        <button v-if="!scheduleReadOnly" class="btn-primary" type="button" :disabled="busy || loading" @click="editClass()">Add Class</button>
        <button class="btn-secondary" type="button" :disabled="busy" @click="showTimetable(!editingTimetable)">
          {{ editingTimetable ? 'Back to Published Schedule' : scheduleReadOnly ? 'View Weekly Timetable' : 'Edit Weekly Timetable' }}
        </button>
        <details ref="termActions" class="relative" @keydown.esc.stop="dismissTermActions">
          <summary class="btn-secondary cursor-pointer">Term Actions <span aria-hidden="true">▾</span></summary>
          <div class="page-card z-10 mt-2 grid min-w-max gap-2 p-3 sm:absolute sm:end-0" @click="dismissTermActions">
            <button class="btn-secondary" type="button" :disabled="busy" @click="editTerm()">Create Term</button>
            <button v-if="term.status === 'draft'" class="btn-secondary" type="button" :disabled="busy" @click="editTerm(term)">Edit Term</button>
            <button v-if="schedule.classes.length" class="btn-secondary" type="button" :disabled="busy || loading" @click="copyTerm">Copy to New Term</button>
            <template v-if="term.status === 'active'">
              <button class="btn-secondary" type="button" :disabled="busy" @click="extendTerm">Extend Term</button>
              <button class="btn-danger" type="button" :disabled="busy" @click="closeTerm">Close Term</button>
            </template>
          </div>
        </details>
      </div>
    </div>
    <p v-if="error" class="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{{ error }} <button v-if="conflictSlot" class="underline" type="button" @click="editClass(schedule.slots.find(row => row.id === conflictSlot))">Edit affected slot</button></p>
    <p v-if="notice" class="text-sm" role="status">{{ notice }}</p>
    <div v-if="pilot?.configured && terms.some(item => item.status === 'active')" class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-200 p-4">
      <p class="text-sm">{{ pilot.enabled ? 'Scheduled starts are enabled.' : 'The pilot station is configured. Enable scheduled starts when staff are ready.' }}</p>
      <button v-if="!pilot.enabled" type="button" class="btn-secondary" :disabled="busy" @click="enableScheduledStarts">Enable Scheduled Starts</button>
    </div>
    <p v-if="loading && (!term || editingTimetable)" role="status">Loading schedule…</p>
    <div v-else-if="!terms.length && !error" class="border-t border-gray-200 pt-4">
      <p class="mb-3">Create an academic term to start scheduling classes.</p>
      <button class="btn-primary" type="button" @click="editTerm()">Create Term</button>
    </div>
    <template v-if="term">
      <div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <label class="col-span-2 min-w-0 sm:col-span-1">Academic Term<select v-model="termId" :disabled="busy" class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"><option v-for="item in terms" :key="item.id" :value="item.id">{{ item.academic_year }} · {{ item.name }} ({{ item.status === 'active' && item.has_ended ? 'ended' : item.status }})</option></select></label>
        <label class="min-w-0">Room<select v-model="roomFilter" class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"><option value="">All rooms</option><option v-for="[id, room] in roomChoices" :key="id" :value="id">{{ room }}</option></select></label>
        <label class="min-w-0">Teacher<select v-model="teacherFilter" class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"><option value="">All teachers</option><option v-for="[id, teacher] in teacherChoices" :key="id" :value="id">{{ teacher }}</option></select></label>
        <label class="col-span-2 min-w-0 sm:col-span-1">Subject or Section<input v-model="query" type="search" placeholder="Search classes" class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"></label>
      </div>
      <p v-if="term.status === 'active' && term.has_ended" class="text-sm text-gray-500">This term has ended. Extend it to schedule more classes, or close it to keep it as history.</p>
      <template v-if="!editingTimetable && selectedDate">
        <div class="border-t border-gray-200 pt-4">
          <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 class="font-semibold">{{ weekTitle }}</h3>
            <div class="flex flex-wrap gap-2" aria-label="Week navigation" role="group">
              <button class="btn-secondary" type="button" @click="changeWeek(-7)">Previous</button>
              <button class="btn-secondary" type="button" @click="selectToday">Today</button>
              <button class="btn-secondary" type="button" @click="changeWeek(7)">Next</button>
            </div>
          </div>
          <div class="grid grid-cols-7 gap-1 sm:gap-2" aria-label="Days in selected week" role="group">
            <button v-for="day in weekDays" :key="day.date" type="button"
              class="schedule-day min-w-0 rounded-xl border px-0 py-2 text-sm sm:px-2"
              :class="{ 'schedule-day-selected': day.date === selectedDate }"
              :aria-pressed="day.date === selectedDate"
              :aria-label="formatCalendarDate(day.date, { weekday: true })" @click="selectedDate = day.date">
              <span class="block">{{ day.name.slice(0, 3) }}</span>
              <time :datetime="day.date" class="block font-semibold">{{ Number(day.date.slice(-2)) }}</time>
            </button>
          </div>
        </div>
        <h3 class="font-semibold">{{ formatCalendarDate(selectedDate, { weekday: true }) }}</h3>
        <p v-if="loadingWeek" role="status">Loading published dates…</p>
        <div v-else-if="weekError" class="flex flex-wrap items-center gap-3">
          <p role="alert">{{ weekError }}</p>
          <button class="btn-secondary" type="button" @click="loadWeek">Retry</button>
        </div>
        <div v-else-if="!visibleDates.length" class="flex flex-wrap items-center gap-3 border-t border-gray-200 pt-4 text-sm text-gray-500">
          <p>{{ selectedDayRows.length ? 'No classes match these filters.' : 'No published classes on this date.' }}</p>
          <button v-if="selectedDayRows.length" class="btn-secondary" type="button" @click="clearFilters">Clear Filters</button>
          <button v-else-if="selectedDate < term.start_date || selectedDate > term.end_date" class="btn-secondary" type="button" @click="selectedDate = term.start_date">Go to Term Start</button>
        </div>
        <div v-else class="responsive-data-scroll overflow-x-auto border-t border-gray-200 px-0">
          <table class="app-data-table responsive-data-table w-full text-left text-sm" aria-label="Published classes">
            <thead><tr><th scope="col">Time</th><th scope="col">Subject</th><th scope="col">Section</th><th scope="col">Room</th><th scope="col">Teacher</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
            <tbody>
              <tr v-for="row in visibleDates" :key="row.id">
                <td data-label="Time" data-primary>{{ formatScheduleTime(row.starts_at) }}–{{ formatScheduleTime(row.ends_at) }}</td>
                <td data-label="Subject">{{ row.subject.code }} · {{ row.subject.name }}</td>
                <td data-label="Section">{{ row.subject.section }}</td>
                <td data-label="Room">{{ row.subject.room }}</td>
                <td data-label="Teacher">{{ row.subject.teacher }}</td>
                <td data-label="Status">{{ row.cancelled ? 'Cancelled' : row.makeup ? 'Makeup' : 'Scheduled' }}</td>
                <td data-actions><div class="platform-row-actions"><button class="platform-action-button" type="button" :disabled="busy" @click="openDates(row.subject, row)">View Details</button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <template v-else-if="editingTimetable">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="text-sm text-gray-500">{{ formatCalendarRange(term.start_date, term.end_date) }} · {{ term.timezone }}<br>{{ schedule.draft_count }} draft {{ schedule.draft_count === 1 ? 'change' : 'changes' }}</p>
        <button v-if="!scheduleReadOnly" class="btn-primary" type="button" :disabled="busy || loading || !schedule.draft_count" @click="publishSchedule">Publish Schedule</button>
      </div>
      <p v-if="!visibleDays.length && !loading" class="border-t border-gray-200 pt-4 text-sm text-gray-500">{{ schedule.slots.length ? 'No classes match these filters.' : 'No weekly classes in this term yet.' }}</p>
      <div v-for="day in visibleDays" :key="day.name" class="border-t border-gray-200 pt-4">
        <h3 class="mb-3 font-semibold">{{ day.name }}</h3>
        <div class="responsive-data-scroll overflow-x-auto px-0">
        <table class="app-data-table responsive-data-table w-full text-left text-sm">
          <thead><tr><th scope="col">Time</th><th scope="col">Weekly dates</th><th scope="col">Subject</th><th scope="col">Section</th><th scope="col">Room</th><th scope="col">Teacher</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
          <tbody><tr v-for="row in day.rows" :key="row.id">
            <td data-label="Time" data-primary>{{ formatScheduleTime(row.start_time) }}–{{ formatScheduleTime(row.end_time) }}</td><td data-label="Weekly dates">{{ weeklyDateRange(row.effective_start, row.effective_end, row.weekday) }}</td><td data-label="Subject">{{ row.subject.code }} · {{ row.subject.name }}</td><td data-label="Section">{{ row.subject.section }}</td><td data-label="Room">{{ row.subject.room }}</td><td data-label="Teacher">{{ row.subject.teacher }}</td><td data-label="Status">{{ row.removed ? 'Removal pending' : row.dirty ? 'Draft changes' : 'Published' }}</td>
            <td data-actions><div class="platform-row-actions">
              <button class="platform-action-button" type="button" :disabled="busy" @click="openDates(row.subject)">View Dates</button>
              <button v-if="!scheduleReadOnly && row.subject.editable && !row.removed" class="platform-action-button" type="button" :disabled="busy" @click="editClass(null, row.subject)">Edit Class</button>
              <button v-if="!scheduleReadOnly && !row.removed" class="platform-action-button" type="button" :disabled="busy" @click="editClass(row)">Edit Slot</button>
              <button v-if="!scheduleReadOnly && !row.removed" class="platform-action-button is-alert" type="button" :disabled="busy" @click="removeSlot(row)">Remove</button>
            </div></td>
          </tr></tbody>
        </table>
        </div>
      </div>
      </template>
    </template>
  </section>

  <AppDialog
    :open="Boolean(modal)"
    labelledby="schedule-dialog-title"
    :size="modal === 'extend' ? 'md' : 'lg'"
    panel-class="classes-dialog-panel classes-dialog-panel-wide"
    :busy="busy"
    @close="modal = ''"
  >
    <form v-if="['term', 'copy', 'extend'].includes(modal)" class="app-dialog-form" @submit.prevent="saveTerm">
      <div class="app-dialog-header">
        <div class="app-dialog-heading">
          <h2 id="schedule-dialog-title" class="app-dialog-title">{{ dialogTitle }}</h2>
          <p v-if="modal === 'extend'" class="app-dialog-subtitle">Update the term end date, then publish weekly slots for the added dates.</p>
          <p v-else-if="modal === 'copy'" class="app-dialog-subtitle">Weekly slots are copied as drafts while preserving the source term history.</p>
        </div>
        <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close schedule dialog" :disabled="busy" @click="modal = ''">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
        </button>
      </div>

      <div class="app-dialog-body space-y-5">
        <p v-if="formError" role="alert" class="app-dialog-error">{{ formError }}</p>

        <template v-if="modal === 'extend'">
          <div class="app-dialog-field">
            <label for="term-extend-end">New End Date *</label>
            <DatePickerField id="term-extend-end" v-model="termForm.end_date" :min="term.end_date" required :disabled="busy" aria-label="New end date" />
          </div>
        </template>
        <template v-else>
          <div class="grid gap-4 sm:grid-cols-2">
            <label class="app-dialog-field">
              <span>Academic Year *</span>
              <input v-model.trim="termForm.academic_year" required maxlength="30" placeholder="2026-2027" class="app-dialog-input">
            </label>
            <label class="app-dialog-field">
              <span>Term Name *</span>
              <input v-model.trim="termForm.name" required maxlength="80" placeholder="Semester 1" class="app-dialog-input">
            </label>
            <div class="app-dialog-field">
              <label for="term-start-date">Start Date *</label>
              <DatePickerField id="term-start-date" v-model="termForm.start_date" required :disabled="busy" aria-label="Term start date" />
            </div>
            <div class="app-dialog-field">
              <label for="term-end-date">End Date *</label>
              <DatePickerField id="term-end-date" v-model="termForm.end_date" :min="termForm.start_date" required :disabled="busy" aria-label="Term end date" />
            </div>
            <div class="app-dialog-field sm:col-span-2">
              <label for="term-timezone">Time Zone *</label>
              <SearchableSelectField
                id="term-timezone"
                v-model="termForm.timezone"
                :options="timezoneOptions"
                required
                :disabled="busy"
                placeholder="Select time zone"
                search-placeholder="Search IANA time zone (e.g. Asia/Manila)…"
                aria-label="Time zone"
              />
            </div>
          </div>

          <div v-if="modal === 'copy'" class="app-dialog-section">
            <div class="app-dialog-section-header">
              <h3 class="app-dialog-section-title">Classes to copy</h3>
              <span class="app-dialog-hint">{{ copiedClasses.length }} of {{ schedule.classes.length }} selected</span>
            </div>
            <div class="max-h-48 divide-y divide-gray-100 overflow-y-auto">
              <label v-for="subject in schedule.classes" :key="subject.id" class="flex min-h-11 cursor-pointer items-center gap-3 py-2 text-sm text-gray-800">
                <input v-model="copiedClasses" type="checkbox" :value="subject.id" class="h-4 w-4 rounded border-gray-300">
                <span>{{ classLabel(subject) }}</span>
              </label>
            </div>
          </div>
        </template>
      </div>

      <div class="app-dialog-footer">
        <button type="button" class="btn-secondary" :disabled="busy" @click="modal = ''">Cancel</button>
        <button type="submit" class="btn-primary" :disabled="busy || (modal === 'copy' && !copiedClasses.length)">
          {{ busy ? 'Saving…' : (modal === 'copy' ? 'Create Draft Term' : modal === 'extend' ? 'Save Extension' : 'Save Term') }}
        </button>
      </div>
    </form>

    <form v-else-if="modal === 'class'" class="app-dialog-form" @submit.prevent="saveClass">
      <div class="app-dialog-header">
        <div class="app-dialog-heading">
          <h2 id="schedule-dialog-title" class="app-dialog-title">{{ dialogTitle }}</h2>
          <p class="app-dialog-subtitle">{{ term.name }} · {{ term.timezone }}</p>
        </div>
        <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close class schedule dialog" :disabled="busy" @click="modal = ''">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
        </button>
      </div>

      <div class="app-dialog-body space-y-5">
        <p v-if="formError" role="alert" class="app-dialog-error">{{ formError }}</p>

        <label v-if="!editingSlot && !editingClass && schedule.classes.length" class="app-dialog-field">
          <span>Class</span>
          <select v-model="existingClass" class="app-dialog-select">
            <option value="">Create a new class</option>
            <option v-for="item in schedule.classes" :key="item.id" :value="item.id">{{ classLabel(item) }}</option>
          </select>
        </label>

        <div v-if="!editingSlot && !existingClass" class="grid gap-4 sm:grid-cols-2">
          <label class="app-dialog-field">
            <span>Subject Code *</span>
            <input v-model.trim="classForm.subject_code" required maxlength="30" placeholder="e.g. IT-301" class="app-dialog-input">
          </label>
          <label class="app-dialog-field">
            <span>Section *</span>
            <input v-model.trim="classForm.section" required maxlength="80" placeholder="e.g. BSIT 3A" class="app-dialog-input">
          </label>
          <label class="app-dialog-field sm:col-span-2">
            <span>Subject Name *</span>
            <input v-model.trim="classForm.subject_name" required maxlength="150" placeholder="e.g. Data Structures" class="app-dialog-input">
          </label>
          <div class="app-dialog-field">
            <label>Classroom *</label>
            <SearchablePicker v-model="classForm.classroom" :loader="loadRooms" required select-label="Schedule classroom" search-label="Search schedule classrooms" />
          </div>
          <div class="app-dialog-field">
            <label>Teacher *</label>
            <SearchablePicker v-model="classForm.teacher" :loader="loadTeachers" required select-label="Schedule teacher" search-label="Search schedule teachers" />
          </div>
        </div>

        <div v-for="(slot, index) in slotForms" :key="index" class="app-dialog-section space-y-4">
          <div class="app-dialog-section-header">
            <h3 class="app-dialog-section-title">Weekly Slot {{ index + 1 }}</h3>
            <button v-if="slotForms.length > 1" class="btn-secondary min-h-9 px-3 py-1.5 text-xs" type="button" :disabled="busy" @click="slotForms.splice(index, 1)">
              Remove slot
            </button>
          </div>

          <label v-if="editingSlot" class="app-dialog-field">
            <span>Day *</span>
            <select v-model="slot.weekdays[0]" class="app-dialog-select">
              <option v-for="(day, value) in days" :key="day" :value="value">{{ day }}</option>
            </select>
          </label>
          <div v-else class="app-dialog-field">
            <span>Days *</span>
            <div class="flex flex-wrap gap-2">
              <label
                v-for="(day, value) in days"
                :key="day"
                class="app-weekday-chip"
                :class="{ 'is-selected': slot.weekdays.includes(value) }"
              >
                <input v-model="slot.weekdays" type="checkbox" :value="value" class="sr-only">
                <span>{{ day.slice(0, 3) }}</span>
              </label>
            </div>
          </div>

          <div class="grid gap-4 sm:grid-cols-2">
            <div class="app-dialog-field">
              <label :for="`slot-start-time-${index}`">Start Time *</label>
              <TimePickerField
                :id="`slot-start-time-${index}`"
                v-model="slot.start_time"
                required
                :disabled="busy"
                label-prefix="Start time"
                @change="handleStartTimeChange(slot)"
              />
            </div>
            <div class="app-dialog-field">
              <label :for="`slot-end-time-${index}`">End Time *</label>
              <TimePickerField
                :id="`slot-end-time-${index}`"
                v-model="slot.end_time"
                required
                :disabled="busy"
                label-prefix="End time"
              />
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Quick class duration">
            <span class="text-xs font-semibold text-gray-500">Duration:</span>
            <button
              v-for="preset in durationPresets"
              :key="`slot-${index}-${preset.minutes}`"
              type="button"
              class="schedule-duration-pill"
              :class="{ active: isDurationActive(slot, preset.minutes) }"
              :aria-pressed="isDurationActive(slot, preset.minutes)"
              :disabled="busy"
              @click="applyDuration(slot, preset.minutes)"
            >
              {{ preset.label }}
            </button>
            <span v-if="formatScheduleDuration(slot.start_time, slot.end_time)" class="text-xs text-gray-500">
              {{ formatScheduleTime(toTimeInputValue(slot.start_time)) }} – {{ formatScheduleTime(toTimeInputValue(slot.end_time)) }} ({{ formatScheduleDuration(slot.start_time, slot.end_time) }})
            </span>
          </div>

          <div class="grid gap-4 sm:grid-cols-2">
            <div class="app-dialog-field">
              <label :for="`slot-first-date-${index}`">First Date *</label>
              <DatePickerField
                :id="`slot-first-date-${index}`"
                v-model="slot.effective_start"
                :min="term.start_date"
                :max="term.end_date"
                required
                :disabled="busy"
                aria-label="Slot first date"
              />
            </div>
            <div class="app-dialog-field">
              <label :for="`slot-last-date-${index}`">Last Date *</label>
              <DatePickerField
                :id="`slot-last-date-${index}`"
                v-model="slot.effective_end"
                :min="slot.effective_start || term.start_date"
                :max="term.end_date"
                required
                :disabled="busy"
                aria-label="Slot last date"
              />
            </div>
          </div>
        </div>

        <button v-if="!editingSlot && !editingClass" type="button" class="btn-secondary" :disabled="busy" @click="slotForms.push(newSlot())">
          + Add Another Time Slot
        </button>
      </div>

      <div class="app-dialog-footer">
        <button type="button" class="btn-secondary" :disabled="busy" @click="modal = ''">Cancel</button>
        <button type="submit" class="btn-primary" :disabled="busy">{{ busy ? 'Saving…' : 'Save Draft' }}</button>
      </div>
    </form>

    <div v-else-if="modal === 'dates'" class="app-dialog-shell">
      <div class="app-dialog-header">
        <div class="app-dialog-heading">
          <h2 id="schedule-dialog-title" class="app-dialog-title">{{ dialogTitle }}</h2>
          <p class="app-dialog-subtitle">
            {{ classLabel(dateSubject) }}<template v-if="singleDate"> · Room {{ dateSubject.room }} · {{ dateSubject.teacher }}</template>
          </p>
        </div>
        <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close class dates dialog" :disabled="busy" @click="modal = ''">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
        </button>
      </div>

      <div class="app-dialog-body space-y-5">
        <p v-if="formError" role="alert" class="app-dialog-error">{{ formError }}</p>
        <p v-if="!dates.length && !busy" class="text-sm text-gray-500">There are no published dates for this class.</p>
        <ul v-if="dates.length" class="max-h-64 divide-y divide-gray-200 overflow-y-auto" aria-label="Published dates">
          <li v-for="row in dates" :key="row.id" class="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
            <span>
              <time :datetime="row.date">{{ formatCalendarDate(row.date, { weekday: true }) }}</time>
              · {{ formatScheduleTime(row.starts_at) }}–{{ formatScheduleTime(row.ends_at) }}{{ row.makeup ? ' · Makeup' : '' }}{{ row.cancelled ? ' · Cancelled' : '' }}
            </span>
            <button v-if="row.can_cancel && !scheduleReadOnly" type="button" class="btn-danger min-h-9 px-3 py-1.5 text-xs" :disabled="busy" @click="cancelDate(row)">
              Cancel This Date
            </button>
          </li>
        </ul>

        <form v-if="makeupOpen" class="app-dialog-section space-y-4" @submit.prevent="saveMakeup">
          <div class="app-dialog-section-header">
            <h3 class="app-dialog-section-title">Add Makeup Class</h3>
            <button type="button" class="text-xs font-semibold text-gray-500 hover:underline" :disabled="busy" @click="makeupOpen = false">Hide</button>
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div class="app-dialog-field sm:col-span-2">
              <label for="makeup-date">Makeup Date *</label>
              <DatePickerField id="makeup-date" v-model="makeup.date" :min="term.start_date" :max="term.end_date" required :disabled="busy" aria-label="Makeup date" />
            </div>
            <div class="app-dialog-field">
              <label for="makeup-start-time">Start Time *</label>
              <TimePickerField id="makeup-start-time" v-model="makeup.start_time" required :disabled="busy" label-prefix="Makeup start time" @change="handleStartTimeChange(makeup)" />
            </div>
            <div class="app-dialog-field">
              <label for="makeup-end-time">End Time *</label>
              <TimePickerField id="makeup-end-time" v-model="makeup.end_time" required :disabled="busy" label-prefix="Makeup end time" />
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Quick makeup class duration">
            <span class="text-xs font-semibold text-gray-500">Duration:</span>
            <button
              v-for="preset in durationPresets"
              :key="`makeup-${preset.minutes}`"
              type="button"
              class="schedule-duration-pill"
              :class="{ active: isDurationActive(makeup, preset.minutes) }"
              :aria-pressed="isDurationActive(makeup, preset.minutes)"
              :disabled="busy"
              @click="applyDuration(makeup, preset.minutes)"
            >
              {{ preset.label }}
            </button>
            <span v-if="formatScheduleDuration(makeup.start_time, makeup.end_time)" class="text-xs text-gray-500">
              {{ formatScheduleTime(toTimeInputValue(makeup.start_time)) }} – {{ formatScheduleTime(toTimeInputValue(makeup.end_time)) }} ({{ formatScheduleDuration(makeup.start_time, makeup.end_time) }})
            </span>
          </div>
          <div class="flex justify-end">
            <button type="submit" class="btn-primary" :disabled="busy">{{ busy ? 'Saving…' : 'Save Makeup Class' }}</button>
          </div>
        </form>
      </div>

      <div class="app-dialog-footer" :class="{ 'app-dialog-footer-split': !makeupOpen && dates.length && !scheduleReadOnly }">
        <button v-if="!makeupOpen && dates.length && !scheduleReadOnly" type="button" class="btn-secondary" :disabled="busy" @click="makeupOpen = true">
          + Add Makeup Class
        </button>
        <button type="button" class="btn-secondary" :disabled="busy" @click="modal = ''">Close</button>
      </div>
    </div>
  </AppDialog>
  <AppConfirmDialog v-if="confirmation" open v-bind="confirmation" @confirm="acceptConfirmation" @cancel="cancelConfirmation" />
</template>

<style scoped>
th, td { padding: .75rem; }
.schedule-day { border-color: var(--border); }
.schedule-day:hover { background: var(--primary-tint); }
.schedule-day-selected,
.schedule-day-selected:hover { background: var(--primary-action); border-color: var(--primary-action); color: white; }
.schedule-duration-pill {
  padding: .35rem .7rem;
  border: 1px solid var(--border);
  border-radius: 9999px;
  font-size: .75rem;
  font-weight: 600;
  color: var(--text);
  background: var(--card);
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}
.schedule-duration-pill:hover {
  background: var(--primary-tint);
  border-color: var(--primary);
  color: var(--primary-dark);
}
.schedule-duration-pill.active,
.schedule-duration-pill.active:hover {
  background: var(--primary-action);
  border-color: var(--primary-action);
  color: #ffffff;
}
</style>
