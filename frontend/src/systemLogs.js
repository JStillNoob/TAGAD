import { apiRequest } from './api.js'

export const LOG_CATEGORY_OPTIONS = [
  { value: '', label: 'All categories' },
  { value: 'auth', label: 'Auth' },
  { value: 'sessions', label: 'Sessions' },
  { value: 'classes', label: 'Classes' },
  { value: 'reports', label: 'Reports' },
  { value: 'billing', label: 'Billing' },
  { value: 'accounts', label: 'Accounts' },
  { value: 'general', label: 'General' },
]

export const LOG_DATE_PRESETS = [
  { id: 'today', label: 'Today' },
  { id: '7d', label: 'Last 7 days' },
  { id: '30d', label: 'Last 30 days' },
  { id: 'all', label: 'All time' },
]

function formatLocalDate(date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-')
}

export function datePresetRange(preset, referenceDate = new Date()) {
  if (preset === 'all') {
    return { date_from: '', date_to: '' }
  }
  const end = new Date(referenceDate.getFullYear(), referenceDate.getMonth(), referenceDate.getDate())
  const start = new Date(end)
  if (preset === '7d') {
    start.setDate(start.getDate() - 6)
  } else if (preset === '30d') {
    start.setDate(start.getDate() - 29)
  }
  return {
    date_from: formatLocalDate(start),
    date_to: formatLocalDate(end),
  }
}

export function logCategoryMeta(category) {
  return {
    auth: { label: 'Auth', badgeClass: 'badge-confused' },
    sessions: { label: 'Sessions', badgeClass: 'badge-engaged' },
    classes: { label: 'Classes', badgeClass: 'badge-attentive' },
    reports: { label: 'Reports', badgeClass: 'badge-engaged' },
    billing: { label: 'Billing', badgeClass: 'badge-bored' },
    accounts: { label: 'Accounts', badgeClass: 'badge-disengaged' },
    general: { label: 'General', badgeClass: 'logs-badge-general' },
  }[category] || { label: 'General', badgeClass: 'logs-badge-general' }
}

function buildFilterParams(filters = {}, { includePage = true } = {}) {
  const parameters = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (!includePage && key === 'page') continue
    if (value !== '' && value !== null && value !== undefined) {
      parameters.set(key, String(value))
    }
  }
  return parameters.toString()
}

export function fetchSystemLogs(filters = {}) {
  const query = buildFilterParams(filters, { includePage: true })
  return apiRequest(`/api/auth/logs/${query ? `?${query}` : ''}`)
}

export function systemLogsCsvUrl(filters = {}) {
  const query = buildFilterParams(filters, { includePage: false })
  return `/api/auth/logs/csv/${query ? `?${query}` : ''}`
}
