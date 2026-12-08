import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  LOG_CATEGORY_OPTIONS,
  LOG_DATE_PRESETS,
  datePresetRange,
  logCategoryMeta,
  systemLogsCsvUrl,
} from '../src/systemLogs.js'

const logsViewSource = await readFile(new URL('../src/views/SystemLogsView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('datePresetRange computes Today, Last 7 days, Last 30 days, and All time ranges', () => {
  const ref = new Date(2026, 11, 9) // Dec 9, 2026
  assert.deepEqual(datePresetRange('today', ref), { date_from: '2026-12-09', date_to: '2026-12-09' })
  assert.deepEqual(datePresetRange('7d', ref), { date_from: '2026-12-03', date_to: '2026-12-09' })
  assert.deepEqual(datePresetRange('30d', ref), { date_from: '2026-11-10', date_to: '2026-12-09' })
  assert.deepEqual(datePresetRange('all', ref), { date_from: '', date_to: '' })
})

test('logCategoryMeta maps known categories and falls back cleanly', () => {
  assert.equal(logCategoryMeta('auth').label, 'Auth')
  assert.equal(logCategoryMeta('sessions').label, 'Sessions')
  assert.equal(logCategoryMeta('classes').label, 'Classes')
  assert.equal(logCategoryMeta('reports').label, 'Reports')
  assert.equal(logCategoryMeta('billing').label, 'Billing')
  assert.equal(logCategoryMeta('accounts').label, 'Accounts')
  assert.equal(logCategoryMeta('general').label, 'General')
  assert.equal(logCategoryMeta('unknown').label, 'General')
  assert.equal(LOG_CATEGORY_OPTIONS[0].value, '')
  assert.deepEqual(LOG_DATE_PRESETS.map((p) => p.id), ['today', '7d', '30d', 'all'])
})

test('systemLogsCsvUrl encodes active filters and omits pagination parameters', () => {
  const url = systemLogsCsvUrl({
    search: 'session',
    category: 'sessions',
    date_from: '2026-12-03',
    date_to: '2026-12-09',
    page: 3,
  })
  assert.equal(
    url,
    '/api/auth/logs/csv/?search=session&category=sessions&date_from=2026-12-03&date_to=2026-12-09',
  )
  assert.equal(systemLogsCsvUrl({}), '/api/auth/logs/csv/')
})

test('SystemLogsView exposes presets, category filter, Refresh, Export CSV, PaginationControls, and no gradients', () => {
  assert.match(logsViewSource, /datePresetRange\('7d'\)/)
  assert.match(logsViewSource, /LOG_DATE_PRESETS/)
  assert.match(logsViewSource, /LOG_CATEGORY_OPTIONS/)
  assert.match(logsViewSource, /logCategoryMeta\(log\.category\)/)
  assert.match(logsViewSource, /PaginationControls/)
  assert.match(logsViewSource, /Export CSV/)
  assert.match(logsViewSource, /Refresh/)
  assert.match(logsViewSource, /Show all time/)
  assert.match(logsViewSource, /Organization activity/)
  assert.match(logsViewSource, /Your activity/)
  assert.doesNotMatch(logsViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(mainCssSource, /\.logs-presets\b/)
  assert.match(mainCssSource, /\.logs-filters\b/)
  assert.match(mainCssSource, /\.logs-badge-general\b/)
})
