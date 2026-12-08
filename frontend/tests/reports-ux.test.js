import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  REPORT_DATE_PRESETS,
  REPORT_FORMAT_OPTIONS,
  reportDatePresetRange,
  reportPreviewUrl,
  resolveReportSummary,
} from '../src/reports.js'

const reportsViewSource = await readFile(new URL('../src/views/ReportsView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('reportDatePresetRange computes All time, Today, Last 7 days, and Last 30 days ranges', () => {
  const ref = new Date(2026, 11, 9)
  assert.deepEqual(reportDatePresetRange('all', ref), { date_from: '', date_to: '' })
  assert.deepEqual(reportDatePresetRange('today', ref), { date_from: '2026-12-09', date_to: '2026-12-09' })
  assert.deepEqual(reportDatePresetRange('7d', ref), { date_from: '2026-12-03', date_to: '2026-12-09' })
  assert.deepEqual(reportDatePresetRange('30d', ref), { date_from: '2026-11-10', date_to: '2026-12-09' })
  assert.deepEqual(REPORT_DATE_PRESETS.map((p) => p.id), ['all', 'today', '7d', '30d'])
  assert.deepEqual(REPORT_FORMAT_OPTIONS.map((o) => o.value), ['', 'pdf', 'csv'])
})

test('reportPreviewUrl returns inline URL only for PDF reports', () => {
  assert.equal(
    reportPreviewUrl({ report_type: 'pdf', download_url: '/api/auth/reports/5/download/' }),
    '/api/auth/reports/5/download/?inline=1',
  )
  assert.equal(
    reportPreviewUrl({ report_type: 'csv', download_url: '/api/auth/reports/6/download/' }),
    '',
  )
  assert.equal(reportPreviewUrl(null), '')
})

test('resolveReportSummary prefers backend totals and falls back cleanly for legacy payloads', () => {
  assert.deepEqual(
    resolveReportSummary({
      count: 1,
      results: [{ report_type: 'pdf', session_date: '2026-12-08' }],
      summary: { total: 25, pdf_count: 18, csv_count: 7, latest_session_date: '2026-12-09' },
    }),
    { total: 25, pdf_count: 18, csv_count: 7, latest_session_date: '2026-12-09' },
  )

  assert.deepEqual(
    resolveReportSummary({
      count: 2,
      results: [
        { report_type: 'pdf', session_date: '2026-12-08' },
        { report_type: 'csv', session_date: '2026-12-01' },
      ],
    }),
    { total: 2, pdf_count: 1, csv_count: 1, latest_session_date: '2026-12-08' },
  )
})

test('ReportsView exposes meeting search, instant download/preview actions, filters, Analytics links, and no gradients', () => {
  assert.match(reportsViewSource, /Teaching Recommendations/)
  assert.match(reportsViewSource, /Find closed class meeting/)
  assert.match(reportsViewSource, /REPORT_DATE_PRESETS/)
  assert.match(reportsViewSource, /REPORT_FORMAT_OPTIONS/)
  assert.match(reportsViewSource, /Download now/)
  assert.match(reportsViewSource, /Preview PDF/)
  assert.match(reportsViewSource, /reportPreviewUrl\(report\)/)
  assert.match(reportsViewSource, /path: '\/analytics', query: \{ session: report\.session \}/)
  assert.match(reportsViewSource, /Reset filters/)
  assert.doesNotMatch(reportsViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(mainCssSource, /\.reports-success-banner\b/)
  assert.match(mainCssSource, /\.reports-row-actions\b/)
  assert.match(mainCssSource, /\.reports-action-btn\b/)
})
