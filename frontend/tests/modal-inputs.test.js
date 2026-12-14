import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

import {
  COUNTRY_DIAL_CODES,
  buildCalendarMonthGrid,
  combinePhoneNumber,
  compareScheduleTimes,
  computePopoverPosition,
  formatNominatimSuggestion,
  formatReadableDate,
  formatTimeParts,
  getTimezoneOptions,
  parseTimeParts,
  splitPhoneNumber,
  validateEmailAddress,
  validatePhoneNumber,
} from '../src/formControls.js'

test('phone helpers parse, combine, and validate international and Philippine contact numbers', () => {
  assert.equal(COUNTRY_DIAL_CODES[0].dialCode, '+63')
  assert.deepEqual(splitPhoneNumber('+63 917 123 4567'), { dialCode: '+63', localNumber: '917 123 4567' })
  assert.deepEqual(splitPhoneNumber('+1 (555) 234-5678'), { dialCode: '+1', localNumber: '(555) 234-5678' })
  assert.deepEqual(splitPhoneNumber('09171234567'), { dialCode: '+63', localNumber: '09171234567' })

  assert.equal(combinePhoneNumber('+63', '09171234567'), '+63 9171234567')
  assert.equal(combinePhoneNumber('+63', '917 123 4567'), '+63 917 123 4567')
  assert.equal(combinePhoneNumber('+63', ''), '')

  assert.equal(validatePhoneNumber(''), '')
  assert.notEqual(validatePhoneNumber('', { required: true }), '')
  assert.equal(validatePhoneNumber('+63 917 123 4567'), '')
  assert.notEqual(validatePhoneNumber('123'), '')
  assert.notEqual(validatePhoneNumber('+63 917 abc 4567'), '')
})

test('email validation catches malformed addresses and permits valid ones', () => {
  assert.equal(validateEmailAddress(''), '')
  assert.notEqual(validateEmailAddress('', { required: true }), '')
  assert.equal(validateEmailAddress('teacher@tagad.edu.ph'), '')
  assert.notEqual(validateEmailAddress('invalid-email'), '')
  assert.notEqual(validateEmailAddress('name@domain'), '')
})

test('time picker helpers parse 12-hour and 24-hour times, format cleanly, and compare order', () => {
  assert.deepEqual(parseTimeParts('8:30 AM'), { hour: '8', minute: '30', period: 'AM' })
  assert.deepEqual(parseTimeParts('12:05 PM'), { hour: '12', minute: '05', period: 'PM' })
  assert.deepEqual(parseTimeParts('15:45'), { hour: '3', minute: '45', period: 'PM' })
  assert.deepEqual(parseTimeParts('00:15'), { hour: '12', minute: '15', period: 'AM' })
  assert.equal(formatTimeParts({ hour: '8', minute: '5', period: 'AM' }), '8:05 AM')
  assert.equal(formatTimeParts({ hour: '', minute: '00', period: 'AM' }), '')

  assert.equal(compareScheduleTimes('8:00 AM', '9:30 AM'), 90)
  assert.equal(compareScheduleTimes('9:30 AM', '8:00 AM'), -90)
  assert.equal(compareScheduleTimes('8:00 AM', '8:00 AM'), 0)
})

test('calendar grid, readable dates, timezones, Nominatim formatting, and popover clamping work reliably', () => {
  const cells = buildCalendarMonthGrid(2026, 11, '2026-12-15')
  assert.equal(cells.length, 42)
  assert.ok(cells.some((cell) => cell.iso === '2026-12-15' && cell.isToday && cell.inMonth))
  assert.match(formatReadableDate('2026-12-15'), /Dec 15, 2026/)
  assert.equal(formatReadableDate('not-a-date'), '')

  const zones = getTimezoneOptions('Asia/Manila')
  assert.equal(zones[0].value, 'Asia/Manila')
  assert.ok(zones.length >= 10)

  const suggestion = formatNominatimSuggestion({
    place_id: 99,
    display_name: 'University Avenue, Diliman, Quezon City, Metro Manila, Philippines',
  })
  assert.equal(suggestion.primary, 'University Avenue, Diliman')
  assert.equal(suggestion.secondary, 'Quezon City, Metro Manila, Philippines')

  const midPagePos = computePopoverPosition(
    { top: 410, bottom: 456, left: 260, width: 320 },
    { popoverHeight: 310, minWidth: 240, matchTriggerWidth: true, viewportWidth: 1280, viewportHeight: 720 },
  )
  assert.equal(midPagePos.top, '462px', 'Popover opens directly 6px below trigger when room below is adequate')
  assert.equal(midPagePos.bottom, 'auto')

  const bottomEdgePos = computePopoverPosition(
    { top: 720, bottom: 764, left: 260, width: 220 },
    { popoverHeight: 320, minWidth: 280, viewportWidth: 390, viewportHeight: 800 },
  )
  assert.equal(bottomEdgePos.top, 'auto', 'Upward popover anchors by bottom so short lists never leave a gap')
  assert.equal(bottomEdgePos.bottom, '86px', 'Upward popover sits 6px directly above trigger top (800 - 720 + 6)')
  assert.ok(
    Number.parseInt(bottomEdgePos.left, 10) + Number.parseInt(bottomEdgePos.width, 10) <= 378,
    'Popover clamps horizontally inside mobile viewport',
  )
})

test('all dialogs standardize on AppDialog and upgraded form controls without raw duplicate dialog elements', async () => {
  const sessionEnd = await readFile(new URL('../src/components/SessionEndDialog.vue', import.meta.url), 'utf8')
  const appConfirm = await readFile(new URL('../src/components/AppConfirmDialog.vue', import.meta.url), 'utf8')
  const schedulePanel = await readFile(new URL('../src/components/ClassSchedulePanel.vue', import.meta.url), 'utf8')
  const organizations = await readFile(new URL('../src/views/OrganizationsView.vue', import.meta.url), 'utf8')
  const users = await readFile(new URL('../src/views/UserManagementView.vue', import.meta.url), 'utf8')
  const platformBilling = await readFile(new URL('../src/views/PlatformBillingView.vue', import.meta.url), 'utf8')
  const orgBilling = await readFile(new URL('../src/views/OrgBillingView.vue', import.meta.url), 'utf8')
  const students = await readFile(new URL('../src/views/StudentsView.vue', import.meta.url), 'utf8')

  assert.match(sessionEnd, /<AppDialog/)
  assert.doesNotMatch(sessionEnd, /<dialog\b/)
  assert.match(appConfirm, /destructive/)
  assert.match(schedulePanel, /<TimePickerField/)
  assert.match(schedulePanel, /<DatePickerField/)
  assert.match(schedulePanel, /<SearchableSelectField/)
  assert.match(organizations, /<AddressAutocompleteField/)
  assert.match(organizations, /<PhoneInputField/)
  assert.match(users, /<PhoneInputField/)
  assert.match(platformBilling, /<SearchableSelectField/)
  assert.match(platformBilling, /<textarea[^>]*manageForm\.suspended_reason/)
  assert.doesNotMatch(students, /Optional—you/)
  assert.doesNotMatch(orgBilling, /TAGAD Enterprise Plan Inquiry —/)
})
