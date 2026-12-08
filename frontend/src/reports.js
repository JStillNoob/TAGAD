import { apiRequest } from './api.js'
import { paginationQuery } from './pagination.js'

export const REPORT_FORMAT_OPTIONS = [
  { value: '', label: 'All formats' },
  { value: 'pdf', label: 'Polished PDF' },
  { value: 'csv', label: 'Raw CSV' },
]

export const REPORT_DATE_PRESETS = [
  { id: 'all', label: 'All time' },
  { id: 'today', label: 'Today' },
  { id: '7d', label: 'Last 7 days' },
  { id: '30d', label: 'Last 30 days' },
]

function formatLocalDate(date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-')
}

export function reportDatePresetRange(preset, referenceDate = new Date()) {
  if (!preset || preset === 'all') {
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

export function reportPreviewUrl(report) {
  if (!report || report.report_type !== 'pdf' || !report.download_url) return ''
  return `${report.download_url}?inline=1`
}

export function resolveReportSummary(response = {}) {
  const source = response?.summary || (response && 'pdf_count' in response ? response : null)
  if (source) {
    return {
      total: Number(source.total || 0),
      pdf_count: Number(source.pdf_count || 0),
      csv_count: Number(source.csv_count || 0),
      latest_session_date: source.latest_session_date || null,
    }
  }
  const rows = Array.isArray(response?.results) ? response.results : []
  return {
    total: Number(response?.count ?? rows.length),
    pdf_count: rows.filter((item) => item.report_type === 'pdf').length,
    csv_count: rows.filter((item) => item.report_type === 'csv').length,
    latest_session_date: rows[0]?.session_date || null,
  }
}

export function fetchReportSummary() {
  return apiRequest('/api/auth/reports/summary/')
}

export function fetchReports(parameters = {}) {
  return apiRequest(`/api/auth/reports/${paginationQuery(parameters)}`)
}

export function fetchReportOptions(parameters = {}) {
  return apiRequest(`/api/auth/reports/options/${paginationQuery(parameters)}`)
}

export function generateReport(session, reportType) {
  return apiRequest('/api/auth/reports/', {
    method: 'POST',
    body: JSON.stringify({ session, report_type: reportType }),
  })
}

export function deleteReport(id) {
  return apiRequest(`/api/auth/reports/${id}/`, { method: 'DELETE' })
}
