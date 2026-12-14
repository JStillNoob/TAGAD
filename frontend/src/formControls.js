import { parseScheduleTime } from './calendarDates.js'

export const COUNTRY_DIAL_CODES = [
  { iso: 'PH', name: 'Philippines', dialCode: '+63', sample: '917 123 4567' },
  { iso: 'US', name: 'United States', dialCode: '+1', sample: '555 234 5678' },
  { iso: 'SG', name: 'Singapore', dialCode: '+65', sample: '8123 4567' },
  { iso: 'MY', name: 'Malaysia', dialCode: '+60', sample: '12 345 6789' },
  { iso: 'ID', name: 'Indonesia', dialCode: '+62', sample: '812 3456 7890' },
  { iso: 'TH', name: 'Thailand', dialCode: '+66', sample: '81 234 5678' },
  { iso: 'VN', name: 'Vietnam', dialCode: '+84', sample: '91 234 5678' },
  { iso: 'JP', name: 'Japan', dialCode: '+81', sample: '90 1234 5678' },
  { iso: 'KR', name: 'South Korea', dialCode: '+82', sample: '10 1234 5678' },
  { iso: 'HK', name: 'Hong Kong', dialCode: '+852', sample: '9123 4567' },
  { iso: 'TW', name: 'Taiwan', dialCode: '+886', sample: '912 345 678' },
  { iso: 'CN', name: 'China', dialCode: '+86', sample: '138 0013 8000' },
  { iso: 'IN', name: 'India', dialCode: '+91', sample: '98765 43210' },
  { iso: 'AU', name: 'Australia', dialCode: '+61', sample: '412 345 678' },
  { iso: 'NZ', name: 'New Zealand', dialCode: '+64', sample: '21 123 4567' },
  { iso: 'GB', name: 'United Kingdom', dialCode: '+44', sample: '7700 900123' },
  { iso: 'AE', name: 'United Arab Emirates', dialCode: '+971', sample: '50 123 4567' },
  { iso: 'SA', name: 'Saudi Arabia', dialCode: '+966', sample: '50 123 4567' },
  { iso: 'DE', name: 'Germany', dialCode: '+49', sample: '151 23456789' },
  { iso: 'FR', name: 'France', dialCode: '+33', sample: '6 12 34 56 78' },
]

const DIAL_CODES_LONGEST_FIRST = [...COUNTRY_DIAL_CODES]
  .sort((a, b) => b.dialCode.length - a.dialCode.length)

const CONTACT_NUMBER_PATTERN = /^\+?[0-9 ()-]+$/
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export function splitPhoneNumber(value, defaultDialCode = '+63') {
  const raw = String(value || '').trim()
  if (!raw) return { dialCode: defaultDialCode, localNumber: '' }

  if (raw.startsWith('+')) {
    for (const country of DIAL_CODES_LONGEST_FIRST) {
      if (raw.startsWith(country.dialCode)) {
        const rest = raw.slice(country.dialCode.length).trim()
        return { dialCode: country.dialCode, localNumber: rest }
      }
    }
    const generic = /^(\+\d{1,3})[\s-]*(.*)$/.exec(raw)
    if (generic) return { dialCode: generic[1], localNumber: generic[2].trim() }
  }

  return { dialCode: defaultDialCode, localNumber: raw }
}

export function combinePhoneNumber(dialCode, localNumber, maxLength = 20) {
  const cleanedLocal = String(localNumber || '').trim()
  if (!cleanedLocal) return ''
  if (cleanedLocal.startsWith('+')) return cleanedLocal.slice(0, maxLength)

  const prefix = String(dialCode || '+63').trim()
  const normalizedLocal = prefix === '+63' && /^0\d{9,10}$/.test(cleanedLocal.replace(/[\s()-]/g, ''))
    ? cleanedLocal.replace(/^0/, '')
    : cleanedLocal
  const combined = `${prefix} ${normalizedLocal}`.trim()
  return combined.length <= maxLength ? combined : `${prefix}${normalizedLocal.replace(/\s+/g, '')}`.slice(0, maxLength)
}

export function validatePhoneNumber(value, { required = false } = {}) {
  const raw = String(value || '').trim()
  if (!raw) return required ? 'Contact number is required.' : ''
  if (raw.length > 20) return 'Contact number must be 20 characters or fewer.'
  const digits = (raw.match(/\d/g) || []).length
  if (!CONTACT_NUMBER_PATTERN.test(raw) || digits < 5 || digits > 15) {
    return 'Enter 5 to 15 digits using numbers, spaces, parentheses, hyphens, or a leading +.'
  }
  return ''
}

export function validateEmailAddress(value, { required = false } = {}) {
  const raw = String(value || '').trim()
  if (!raw) return required ? 'Email address is required.' : ''
  if (raw.length > 254 || !EMAIL_PATTERN.test(raw)) {
    return 'Enter a valid email address (for example, name@school.edu.ph).'
  }
  return ''
}

export function parseTimeParts(value) {
  const raw = String(value || '').trim()
  if (!raw) return { hour: '', minute: '', period: 'AM' }

  const twelveHour = /^(0?[1-9]|1[0-2]):([0-5][0-9])\s*([AaPp][Mm])$/.exec(raw)
  if (twelveHour) {
    return {
      hour: String(Number(twelveHour[1])),
      minute: twelveHour[2],
      period: twelveHour[3].toUpperCase(),
    }
  }

  const twentyFourHour = /^([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$/.exec(raw)
  if (twentyFourHour) {
    const h24 = Number(twentyFourHour[1])
    return {
      hour: String(h24 % 12 || 12),
      minute: twentyFourHour[2],
      period: h24 < 12 ? 'AM' : 'PM',
    }
  }

  return { hour: '', minute: '', period: 'AM' }
}

export function formatTimeParts({ hour, minute, period }) {
  const h = Number(hour)
  if (!Number.isInteger(h) || h < 1 || h > 12) return ''
  const m = String(minute ?? '').padStart(2, '0')
  if (!/^[0-5]\d$/.test(m)) return ''
  const p = String(period || 'AM').toUpperCase() === 'PM' ? 'PM' : 'AM'
  return `${h}:${m} ${p}`
}

export function compareScheduleTimes(startValue, endValue) {
  if (!startValue || !endValue) return null
  try {
    const start24 = parseScheduleTime(startValue)
    const end24 = parseScheduleTime(endValue)
    const [sh, sm] = start24.split(':').map(Number)
    const [eh, em] = end24.split(':').map(Number)
    return (eh * 60 + em) - (sh * 60 + sm)
  } catch {
    return null
  }
}

export function buildCalendarMonthGrid(year, monthIndex, todayIso = '') {
  const firstOfMonth = new Date(Date.UTC(year, monthIndex, 1))
  const startWeekday = firstOfMonth.getUTCDay()
  const gridStart = new Date(Date.UTC(year, monthIndex, 1 - startWeekday))
  const cells = []

  for (let i = 0; i < 42; i += 1) {
    const date = new Date(gridStart.getTime())
    date.setUTCDate(gridStart.getUTCDate() + i)
    const iso = date.toISOString().slice(0, 10)
    cells.push({
      iso,
      day: date.getUTCDate(),
      inMonth: date.getUTCMonth() === monthIndex,
      isToday: Boolean(todayIso && iso === todayIso),
    })
  }
  return cells
}

export function formatReadableDate(isoValue) {
  if (!isoValue || !/^\d{4}-\d{2}-\d{2}$/.test(isoValue)) return ''
  const date = new Date(`${isoValue}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('en-PH', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date)
}

const PRIORITY_TIMEZONES = [
  'Asia/Manila',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Asia/Seoul',
  'Asia/Hong_Kong',
  'Asia/Taipei',
  'Asia/Jakarta',
  'Asia/Bangkok',
  'Asia/Kuala_Lumpur',
  'Australia/Sydney',
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Paris',
]

export function getTimezoneOptions(extraValue = '') {
  const seen = new Set()
  const list = []
  const push = (zone) => {
    const trimmed = String(zone || '').trim()
    if (!trimmed || seen.has(trimmed)) return
    seen.add(trimmed)
    list.push({ value: trimmed, label: trimmed.replaceAll('_', ' ') })
  }

  if (extraValue) push(extraValue)
  for (const zone of PRIORITY_TIMEZONES) push(zone)
  if (typeof Intl !== 'undefined' && typeof Intl.supportedValuesOf === 'function') {
    try {
      for (const zone of Intl.supportedValuesOf('timeZone')) push(zone)
    } catch {
      // Fall back to curated priority time zones when Intl.supportedValuesOf is unavailable.
    }
  }
  return list
}

export function formatNominatimSuggestion(item, maxLength = 255) {
  const display = String(item?.display_name || '').trim()
  const parts = display.split(',').map((part) => part.trim()).filter(Boolean)
  const primary = parts.slice(0, 2).join(', ') || display
  const secondary = parts.slice(2, 5).join(', ')
  return {
    id: String(item?.place_id || display),
    primary,
    secondary,
    full: display.slice(0, maxLength),
  }
}

export function computePopoverPosition(triggerRect, {
  popoverHeight = 320,
  minWidth = 240,
  maxWidth = 380,
  matchTriggerWidth = false,
  gap = 6,
  viewportWidth = typeof window !== 'undefined' ? window.innerWidth : 1280,
  viewportHeight = typeof window !== 'undefined' ? window.innerHeight : 800,
} = {}) {
  const margin = 12
  const width = matchTriggerWidth
    ? Math.min(Math.max(triggerRect.width, minWidth), viewportWidth - margin * 2)
    : Math.min(Math.max(triggerRect.width, minWidth), maxWidth, viewportWidth - margin * 2)

  const spaceBelow = Math.max(0, viewportHeight - triggerRect.bottom - margin)
  const spaceAbove = Math.max(0, triggerRect.top - margin)
  const preferredThreshold = Math.min(popoverHeight, 180)
  const openUpward = spaceBelow < preferredThreshold && spaceAbove > spaceBelow
  const availableHeight = Math.max(
    120,
    Math.min(popoverHeight, (openUpward ? spaceAbove : spaceBelow) - gap),
  )

  let left = triggerRect.left
  if (left + width > viewportWidth - margin) {
    left = Math.max(margin, viewportWidth - margin - width)
  }
  left = Math.max(margin, left)

  if (openUpward) {
    return {
      top: 'auto',
      bottom: `${Math.round(Math.max(margin, viewportHeight - triggerRect.top + gap))}px`,
      left: `${Math.round(left)}px`,
      width: `${Math.round(width)}px`,
      maxHeight: `${Math.round(availableHeight)}px`,
    }
  }

  return {
    top: `${Math.round(Math.max(margin, triggerRect.bottom + gap))}px`,
    bottom: 'auto',
    left: `${Math.round(left)}px`,
    width: `${Math.round(width)}px`,
    maxHeight: `${Math.round(availableHeight)}px`,
  }
}
