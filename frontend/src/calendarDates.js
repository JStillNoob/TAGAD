const shortDate = new Intl.DateTimeFormat('en-PH', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})
const weekdayDate = new Intl.DateTimeFormat('en-PH', {
  weekday: 'long', month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})

const calendarDay = value => new Date(`${value}T00:00:00Z`)

export const scheduleTimePattern = '(0?[1-9]|1[0-2]):([0-5][0-9]) +([Aa][Mm]|[Pp][Mm])'
const scheduleTimeInput = new RegExp(`^${scheduleTimePattern}$`)
const clock24Pattern = /^([01]\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$/

export function formatScheduleTime(value) {
  if (!value) return ''
  const clock = value.includes('T') ? value.slice(11) : value
  const hour = Number(clock.slice(0, 2))
  return `${hour % 12 || 12}:${clock.slice(3, 5)} ${hour < 12 ? 'AM' : 'PM'}`
}

export function parseScheduleTime(value) {
  const cleaned = String(value || '').trim()
  const clock24 = clock24Pattern.exec(cleaned)
  if (clock24) {
    return `${clock24[1]}:${clock24[2]}`
  }
  const time = scheduleTimeInput.exec(cleaned)
  if (!time) throw new Error('Enter a valid time, such as 8:30 AM or 13:30.')
  const [, hours, minutes, period] = time
  const hour = Number(hours) % 12 + (period.toUpperCase() === 'PM' ? 12 : 0)
  return `${String(hour).padStart(2, '0')}:${minutes}`
}

export function toTimeInputValue(value) {
  if (!value) return ''
  const cleaned = String(value).trim()
  const clock = cleaned.includes('T') ? cleaned.slice(11, 16) : cleaned
  if (clock24Pattern.test(clock)) return clock.slice(0, 5)
  try {
    return parseScheduleTime(clock)
  } catch {
    return ''
  }
}

export function addMinutesToTime(value, minutesToAdd) {
  const normalized = toTimeInputValue(value)
  if (!normalized) return ''
  const [hours, minutes] = normalized.split(':').map(Number)
  const total = Math.min(23 * 60 + 59, Math.max(0, hours * 60 + minutes + Number(minutesToAdd || 0)))
  const nextHours = Math.floor(total / 60)
  const nextMinutes = total % 60
  return `${String(nextHours).padStart(2, '0')}:${String(nextMinutes).padStart(2, '0')}`
}

export function scheduleDurationMinutes(start, end) {
  const startNorm = toTimeInputValue(start)
  const endNorm = toTimeInputValue(end)
  if (!startNorm || !endNorm) return null
  const [sh, sm] = startNorm.split(':').map(Number)
  const [eh, em] = endNorm.split(':').map(Number)
  const diff = (eh * 60 + em) - (sh * 60 + sm)
  return diff > 0 ? diff : null
}

export function formatScheduleDuration(start, end) {
  const mins = scheduleDurationMinutes(start, end)
  if (!mins) return ''
  const hours = Math.floor(mins / 60)
  const rem = mins % 60
  if (hours && rem) return `${hours} ${hours === 1 ? 'hr' : 'hrs'} ${rem} mins`
  if (hours) return `${hours} ${hours === 1 ? 'hr' : 'hrs'}`
  return `${rem} mins`
}

export function calendarDateKey(date, timeZone) {
  const parts = new Intl.DateTimeFormat('en', {
    year: 'numeric', month: '2-digit', day: '2-digit', timeZone,
  }).formatToParts(date)
  return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type).value).join('-')
}

export function addCalendarDays(value, days) {
  const date = calendarDay(value)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function calendarWeekStart(value) {
  return addCalendarDays(value, -((calendarDay(value).getUTCDay() + 6) % 7))
}

export function formatCalendarRange(start, end) {
  return shortDate.formatRange(calendarDay(start), calendarDay(end))
}

export function formatCalendarDate(value, { weekday = false } = {}) {
  return (weekday ? weekdayDate : shortDate).format(calendarDay(value))
}

export function weeklyDateRange(start, end, weekday) {
  const first = calendarDay(start)
  const last = calendarDay(end)
  const day = (weekday + 1) % 7 // The schedule starts its week on Monday. Date starts on Sunday.
  first.setUTCDate(first.getUTCDate() + (day - first.getUTCDay() + 7) % 7)
  last.setUTCDate(last.getUTCDate() - (last.getUTCDay() - day + 7) % 7)
  if (first > last) return 'No matching dates'
  return shortDate.formatRange(first, last)
}
