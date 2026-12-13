import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { buildDashboardStatCards } from '../src/dashboard.js'

const dashboardViewSource = await readFile(new URL('../src/views/DashboardView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('buildDashboardStatCards shows teaching-only cards for teachers without classrooms or cameras', () => {
  const teacherCards = buildDashboardStatCards({
    role: 'teacher',
    dashboard: {
      counts: { classrooms: 2, subjects: 3, cameras: 6, sessions_today: 1 },
      teacher_summary: {
        classes_today: 2,
        next_class: {
          subject_code: 'IT21',
          room_code: 'PS 303',
          starts_at: '2026-12-09T07:30:00+08:00',
        },
        saved_lessons: 1,
      },
      engagement: { has_data: true, average_score: 78 },
      alerts_today: 0,
    },
  })

  assert.deepEqual(
    teacherCards.map((card) => card.label),
    ['Classes Today', 'My Subjects', 'Saved Lessons', 'Today’s Engagement'],
  )
  assert.equal(teacherCards[0].value, 2)
  assert.match(teacherCards[0].hint, /Next: IT21/)
  assert.equal(teacherCards[1].value, 3)
  assert.equal(teacherCards[2].value, 1)
  assert.equal(teacherCards[2].hint, 'Ready to resume')
  assert.equal(teacherCards[3].value, '78%')
  assert.equal(teacherCards[3].hint, '1 session · 0 alerts today')
})

test('buildDashboardStatCards keeps infrastructure cards for organization admins', () => {
  const adminCards = buildDashboardStatCards({
    role: 'org_admin',
    dashboard: {
      counts: { classrooms: 5, subjects: 8, cameras: 15, sessions_today: 2 },
    },
  })

  assert.deepEqual(
    adminCards.map((card) => card.label),
    ['Classrooms', 'Subjects', 'Cameras', 'Sessions Today'],
  )
  assert.equal(adminCards[2].value, 15)
})

test('buildDashboardStatCards shows infrastructure-only cards for IT administrators', () => {
  const itCards = buildDashboardStatCards({
    role: 'it_admin',
    dashboard: {
      it_summary: {
        classrooms: 4,
        rooms_with_cameras: 3,
        cameras: 9,
        cameras_with_ip: 8,
        edge_stations: 2,
        edge_stations_online: 1,
      },
    },
  })

  assert.deepEqual(
    itCards.map((card) => card.label),
    ['Classrooms', 'Cameras', 'Edge Stations', 'Rooms Needing Cameras'],
  )
  assert.equal(itCards[0].value, 4)
  assert.equal(itCards[0].hint, '3 with cameras configured')
  assert.equal(itCards[1].value, 9)
  assert.equal(itCards[1].hint, '8 with IP configured')
  assert.equal(itCards[2].value, 2)
  assert.equal(itCards[2].hint, '1 online now')
  assert.equal(itCards[3].value, 1)
  assert.equal(itCards[3].hint, 'Assign cameras in Infrastructure')
})

test('DashboardView renders clickable stat cards and teacher My Schedule quick action', () => {
  assert.match(dashboardViewSource, /buildDashboardStatCards/)
  assert.match(dashboardViewSource, /teacher-stat-link/)
  assert.match(dashboardViewSource, /My Schedule/)
  assert.match(mainCssSource, /\.teacher-stat-link\b/)
  assert.doesNotMatch(dashboardViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
})
