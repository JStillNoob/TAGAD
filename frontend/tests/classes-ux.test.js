import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  classroomReadiness,
  defaultClassSection,
  orderedClassSections,
} from '../src/classManagement.js'
import { edgeStationLaunchCommand } from '../src/edgeStations.js'

const classesViewSource = await readFile(new URL('../src/views/StudentsView.vue', import.meta.url), 'utf8')
const schedulePanelSource = await readFile(new URL('../src/components/ClassSchedulePanel.vue', import.meta.url), 'utf8')
const teacherScheduleSource = await readFile(new URL('../src/components/TeacherSchedulePanel.vue', import.meta.url), 'utf8')
const stationsPanelSource = await readFile(new URL('../src/components/EdgeStationsPanel.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('classroomReadiness classifies ready, missing camera, missing subject, empty, and archived rooms', () => {
  assert.equal(classroomReadiness({ camera_count: 2, subject_count: 1, is_archived: false }).label, 'Ready')
  assert.equal(classroomReadiness({ camera_count: 0, subject_count: 1, is_archived: false }).label, 'Needs camera')
  assert.equal(classroomReadiness({ camera_count: 2, subject_count: 0, is_archived: false }).label, 'Needs subject')
  assert.equal(classroomReadiness({ camera_count: 0, subject_count: 0, is_archived: false }).label, 'Needs setup')
  assert.equal(classroomReadiness({ camera_count: 2, subject_count: 1, is_archived: true }).label, 'Archived')
})

test('orderedClassSections follows setup order for admins and keeps Subjects first for teachers', () => {
  const orgAdminTabs = orderedClassSections({
    canManage: true,
    canSchedule: true,
    counts: { classrooms: 3, cameras: 6, subjects: 4 },
  })
  assert.deepEqual(
    orgAdminTabs.map((tab) => [tab.id, tab.label]),
    [
      ['classrooms', 'Classrooms'],
      ['cameras', 'Cameras'],
      ['subjects', 'Subjects'],
      ['schedule', 'Schedule'],
      ['stations', 'Edge Stations'],
    ],
  )

  const teacherTabs = orderedClassSections({
    canManage: false,
    canSchedule: false,
    counts: { classrooms: 1, cameras: 2, subjects: 3 },
  })
  assert.deepEqual(
    teacherTabs.map((tab) => [tab.id, tab.label]),
    [
      ['subjects', 'My Subjects'],
      ['my_schedule', 'My Schedule'],
    ],
  )

  assert.equal(defaultClassSection({ canManage: true, canSchedule: true }), 'classrooms')
  assert.equal(defaultClassSection({ canManage: false, canSchedule: false }), 'subjects')
  assert.equal(defaultClassSection({ canManage: true, canSchedule: true, requestedSection: 'stations' }), 'stations')
  assert.equal(defaultClassSection({ canManage: false, canSchedule: false, requestedSection: 'stations' }), 'subjects')
  assert.equal(defaultClassSection({ canManage: false, canSchedule: false, requestedSection: 'cameras' }), 'subjects')
  assert.equal(defaultClassSection({ canManage: false, canSchedule: false, requestedSection: 'my_schedule' }), 'my_schedule')
})

test('edgeStationLaunchCommand produces a clean copyable PowerShell command', () => {
  assert.equal(
    edgeStationLaunchCommand('sk_station_abc', 'https://tagad.duckdns.org/'),
    '$env:TAGAD_STATION_KEY="sk_station_abc"; .\\scripts\\tagad.ps1 start -EdgeOnly -BackendUrl https://tagad.duckdns.org',
  )
})

test('StudentsView keeps hero consistent, renders setup guide + readiness shortcuts, and wires camera search', () => {
  assert.match(classesViewSource, /<section class="app-page-hero classes-hero page-card">/)
  assert.match(classesViewSource, /classes-setup-guide/)
  assert.match(classesViewSource, /classroomReadiness\(classroom\)/)
  assert.match(classesViewSource, /openCameraCreate\(classroom\)/)
  assert.match(classesViewSource, /openSubjectCreate\(classroom\)/)
  assert.match(classesViewSource, /fetchCameras\(\{ page: cameraPage\.value, search: search\.value\.trim\(\), lifecycle: lifecycleFilter\.value \}\)/)
  assert.match(classesViewSource, /fetchCameras\(\{ page, search: search\.value\.trim\(\), lifecycle: lifecycleFilter\.value \}\)/)
  assert.match(classesViewSource, /previous === 'schedule'/)
  assert.match(schedulePanelSource, /automatically use their classroom’s cameras/)
  assert.doesNotMatch(classesViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
})

test('EdgeStationsPanel loads active classrooms independently and exposes plain-English setup guidance', () => {
  assert.match(stationsPanelSource, /fetchConfigurationOptions\('classrooms', \{ page \}\)/)
  assert.match(stationsPanelSource, />Edge Stations</)
  assert.match(stationsPanelSource, /not required for single-laptop local testing/)
  assert.match(stationsPanelSource, /Copy command/)
  assert.match(stationsPanelSource, /edgeStationLaunchCommand/)
  assert.doesNotMatch(stationsPanelSource, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(mainCssSource, /\.classes-setup-guide\b/)
  assert.match(mainCssSource, /\.classes-readiness-archived\b/)
})

test('Teachers see My Subjects and read-only My Schedule without admin Camera Setup or IP addresses', () => {
  assert.match(classesViewSource, /v-if="activeSection === 'cameras' && canManage"/)
  assert.match(classesViewSource, /v-if="activeSection === 'classrooms' && canManage"/)
  assert.match(classesViewSource, /<TeacherSchedulePanel v-if="activeSection === 'my_schedule' && isTeacher"/)
  assert.match(teacherScheduleSource, /My Teaching Schedule/)
  assert.match(teacherScheduleSource, /Weekly Timetable/)
  assert.match(teacherScheduleSource, /Open Live Session/)
  assert.match(teacherScheduleSource, /fetchTeacherTimetable/)
  assert.doesNotMatch(teacherScheduleSource, /linear-gradient|radial-gradient|bg-gradient-/)
})
