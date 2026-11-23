const shortDate = new Intl.DateTimeFormat('en-PH', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})
const weekdayDate = new Intl.DateTimeFormat('en-PH', {
  weekday: 'long', month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})

const calendarDay = value => new Date(`${value}T00:00:00Z`)

export const scheduleTimePattern = '(0?[1-9]|1[0-2]):([0-5][0-9]) +([Aa][Mm]|[Pp][Mm])'
const scheduleTimeInput = new RegExp(`^${scheduleTimePattern}$`)

export function formatScheduleTime(value) {
  if (!value) return ''
  const clock = value.includes('T') ? value.slice(11) : value
  const hour = Number(clock.slice(0, 2))
  return `${hour % 12 || 12}:${clock.slice(3, 5)} ${hour < 12 ? 'AM' : 'PM'}`
}

export function parseScheduleTime(value) {
  const time = scheduleTimeInput.exec(value)
  if (!time) throw new Error('Enter a time with AM or PM, such as 8:30 AM.')
  const [, hours, minutes, period] = time
  const hour = Number(hours) % 12 + (period.toUpperCase() === 'PM' ? 12 : 0)
  return `${String(hour).padStart(2, '0')}:${minutes}`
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
