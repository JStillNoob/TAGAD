import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  buildSessionSetupGuide,
  engagementBadgeMeta,
  formatSessionCameras,
  formatSessionDuration,
  formatTodayClassTiming,
  GUIDE_SCROLL_DURATION_MS,
} from '../src/sessionSetupGuide.js'

const sessionViewSource = await readFile(new URL('../src/views/SessionView.vue', import.meta.url), 'utf8')
const reportsViewSource = await readFile(new URL('../src/views/ReportsView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('buildSessionSetupGuide identifies the next missing step and exact unlock reason', () => {
  const noSubject = buildSessionSetupGuide({
    hasSubject: false,
    scheduleEnabled: false,
    readyPresentationCount: 2,
  })
  assert.equal(noSubject.readyCount, 0)
  assert.equal(noSubject.nextTarget, 'subject')
  assert.match(noSubject.blockerMessage, /Select a subject/)

  const missingDeckWithReady = buildSessionSetupGuide({
    hasSubject: true,
    subjectLabel: 'IT21 · Room PS 303',
    hasReadyPresentation: false,
    readyPresentationCount: 2,
    availableCameraCount: 2,
    selectedCameraCount: 2,
    selectedCamerasAvailable: true,
  })
  assert.equal(missingDeckWithReady.steps[0].done, true)
  assert.equal(missingDeckWithReady.steps[1].done, false)
  assert.equal(missingDeckWithReady.nextTarget, 'presentation')
  assert.match(missingDeckWithReady.blockerMessage, /Select a ready presentation/)

  const missingDeckNeedsUpload = buildSessionSetupGuide({
    hasSubject: true,
    hasReadyPresentation: false,
    readyPresentationCount: 0,
    availableCameraCount: 1,
    selectedCameraCount: 0,
  })
  assert.equal(missingDeckNeedsUpload.nextTarget, 'upload')
  assert.match(missingDeckNeedsUpload.blockerMessage, /Upload a PDF or PPTX/)

  const waitingCameras = buildSessionSetupGuide({
    hasSubject: true,
    hasReadyPresentation: true,
    presentationTitle: 'Lecture 1',
    readyPresentationCount: 1,
    availableCameraCount: 2,
    selectedCameraCount: 2,
    selectedCamerasAvailable: false,
  })
  assert.equal(waitingCameras.steps[2].done, false)
  assert.equal(waitingCameras.nextTarget, 'cameras')
  assert.match(waitingCameras.blockerMessage, /Available/)

  const allReady = buildSessionSetupGuide({
    hasSubject: true,
    subjectLabel: 'IT21 · Room PS 303',
    hasReadyPresentation: true,
    presentationTitle: 'Lecture 1',
    readyPresentationCount: 1,
    availableCameraCount: 2,
    selectedCameraCount: 2,
    selectedCamerasAvailable: true,
    canPrepare: true,
  })
  assert.equal(allReady.allStepsReady, true)
  assert.equal(allReady.readyCount, 3)
  assert.equal(allReady.nextTarget, 'prepare')
  assert.match(allReady.blockerMessage, /Prepare Session/)
})

test('formatTodayClassTiming renders clear upcoming, in-progress, and live timing labels', () => {
  const base = Date.parse('2026-12-09T07:30:00+08:00')
  const row = {
    starts_at: '2026-12-09T07:30:00+08:00',
    ends_at: '2026-12-09T09:30:00+08:00',
    cancelled: false,
    meeting_status: null,
  }
  assert.equal(formatTodayClassTiming(row, base - 15 * 60000), 'Starts in 15 min')
  assert.equal(formatTodayClassTiming(row, base - 90 * 60000), 'Starts in 1h 30m')
  assert.equal(formatTodayClassTiming(row, base + 30 * 60000), 'In progress · 1h 30m left')
  assert.equal(formatTodayClassTiming(row, base + 100 * 60000), 'In progress · 20 min left')
  assert.equal(formatTodayClassTiming(row, base + 130 * 60000), 'Class time ended')
  assert.equal(formatTodayClassTiming({ ...row, meeting_status: 'live' }, base), 'Session live now')
  assert.equal(formatTodayClassTiming({ ...row, cancelled: true }, base), '')
})

test('SessionView wires guided class selection, readiness strip, compact saved lessons, and library quick-use', () => {
  assert.equal(GUIDE_SCROLL_DURATION_MS, 400)
  assert.match(sessionViewSource, /buildSessionSetupGuide/)
  assert.match(sessionViewSource, /formatTodayClassTiming/)
  assert.match(sessionViewSource, /smoothScrollToElement\(targetElement, \{ durationMs: GUIDE_SCROLL_DURATION_MS \}\)/)
  assert.match(sessionViewSource, /guideToNextMissingStep\(\)/)
  assert.match(sessionViewSource, /focusSetupTarget\(step\.target\)/)
  assert.match(sessionViewSource, /session-today-card-selected/)
  assert.match(sessionViewSource, /session-saved-compact/)
  assert.match(sessionViewSource, /session-guide-strip/)
  assert.match(sessionViewSource, /session-required-pill/)
  assert.match(sessionViewSource, /usePresentationInSession\(presentation\)/)
  assert.match(sessionViewSource, /Use in session/)
  assert.match(sessionViewSource, /setupGuide\.blockerMessage/)
  assert.doesNotMatch(sessionViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(mainCssSource, /\.session-guide-strip\b/)
  assert.match(mainCssSource, /\.session-guided-field\.is-highlighted\b/)
  assert.match(mainCssSource, /html\.dark \.session-required-pill\b/)
})

test('class history helpers format duration, cameras, and engagement badges cleanly', () => {
  assert.equal(formatSessionDuration(null), '')
  assert.equal(formatSessionDuration(0), '< 1 min')
  assert.equal(formatSessionDuration(45), '45 min')
  assert.equal(formatSessionDuration(90), '1h 30m')
  assert.equal(formatSessionCameras([]), 'Camera-free')
  assert.equal(formatSessionCameras([{ id: 1 }]), '1 camera')
  assert.equal(formatSessionCameras([{ id: 1 }, { id: 2 }]), '2 cameras')
  assert.deepEqual(engagementBadgeMeta(72.5, 'completed'), { label: '72.5% engaged', tone: 'high' })
  assert.deepEqual(engagementBadgeMeta(42, 'completed'), { label: '42% engaged', tone: 'mid' })
  assert.deepEqual(engagementBadgeMeta(20, 'completed'), { label: '20% engaged', tone: 'low' })
  assert.deepEqual(engagementBadgeMeta(null, 'completed'), { label: 'No data', tone: 'muted' })
  assert.equal(engagementBadgeMeta(null, 'ongoing'), null)
})

test('SessionView Class History exposes search, status filter, engagement badge, reuse setup, and Reports deep-link', () => {
  assert.match(sessionViewSource, /session-history-filters/)
  assert.match(sessionViewSource, /sessionStatusFilter/)
  assert.match(sessionViewSource, /sessionSearch/)
  assert.match(sessionViewSource, /engagementBadgeMeta\(session\.average_engagement, session\.status\)/)
  assert.match(sessionViewSource, /reuseSessionSetup\(session\)/)
  assert.match(sessionViewSource, /path: '\/reports', query: \{ session: session\.id \}/)
  assert.match(reportsViewSource, /route\.query\.session/)
  assert.match(sessionViewSource, /window\.addEventListener\('beforeunload', handleBeforeUnload\)/)
  assert.match(sessionViewSource, /window\.removeEventListener\('beforeunload', handleBeforeUnload\)/)
  assert.match(sessionViewSource, /onBeforeRouteLeave\(/)
  assert.match(sessionViewSource, /hasGuardedSession/)
  assert.match(sessionViewSource, /initial-focus="\[data-countdown-start\]"/)
  assert.match(sessionViewSource, /startPreparedSessionNow/)
  assert.match(sessionViewSource, /requestCountdownCancel/)
  assert.doesNotMatch(sessionViewSource, /initial-focus="\[data-countdown-cancel\]"/)
  assert.match(mainCssSource, /\.session-history-card\b/)
  assert.match(mainCssSource, /\.session-history-engagement\.is-high\b/)
})
