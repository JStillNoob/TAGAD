import { apiRequest } from './api.js'
import { formatScheduleTime } from './calendarDates.js'

export function fetchDashboardSummary() {
  return apiRequest('/api/auth/dashboard/')
}

export function fetchTeacherTimetable({ start = '', term = '' } = {}) {
  const params = new URLSearchParams()
  if (start) params.set('start', start)
  if (term) params.set('term', String(term))
  const query = params.toString()
  return apiRequest(`/api/auth/my-schedule/timetable/${query ? `?${query}` : ''}`)
}

export function buildDashboardStatCards({ role = '', dashboard = {} } = {}) {
  const counts = dashboard.counts || { classrooms: 0, subjects: 0, cameras: 0, sessions_today: 0 }
  if (role === 'teacher') {
    const teacher = dashboard.teacher_summary || {
      classes_today: 0,
      next_class: null,
      saved_lessons: 0,
    }
    const engagement = dashboard.engagement || { has_data: false, average_score: null }
    const alertsToday = Number(dashboard.alerts_today || 0)
    const sessionsToday = Number(counts.sessions_today || 0)
    const classesToday = Number(teacher.classes_today || 0)
    const savedLessons = Number(teacher.saved_lessons || 0)

    let classesHint = 'No classes scheduled today'
    if (teacher.next_class) {
      const timeLabel = teacher.next_class.starts_at ? formatScheduleTime(teacher.next_class.starts_at) : ''
      classesHint = timeLabel
        ? `Next: ${teacher.next_class.subject_code} · ${timeLabel}`
        : `Next: ${teacher.next_class.subject_code}`
    } else if (classesToday > 0) {
      classesHint = 'All scheduled classes done'
    }

    const engagementValue = engagement.has_data && engagement.average_score !== null
      ? `${engagement.average_score}%`
      : '—'
    const sessionWord = sessionsToday === 1 ? 'session' : 'sessions'
    const alertWord = alertsToday === 1 ? 'alert' : 'alerts'

    return [
      {
        icon: 'calendar',
        label: 'Classes Today',
        value: classesToday,
        hint: classesHint,
        to: '/session',
      },
      {
        icon: 'book',
        label: 'My Subjects',
        value: Number(counts.subjects || 0),
        hint: 'Assigned to you',
        to: '/classes',
      },
      {
        icon: 'bookmark',
        label: 'Saved Lessons',
        value: savedLessons,
        hint: savedLessons > 0 ? 'Ready to resume' : 'No unfinished lessons',
        to: '/session',
      },
      {
        icon: 'spark',
        label: 'Today’s Engagement',
        value: engagementValue,
        hint: `${sessionsToday} ${sessionWord} · ${alertsToday} ${alertWord} today`,
        to: '/analytics',
      },
    ]
  }

  return [
    {
      icon: 'classroom',
      label: 'Classrooms',
      value: counts.classrooms,
      hint: 'Available to your account',
      to: { path: '/classes', query: { section: 'classrooms' } },
    },
    {
      icon: 'book',
      label: 'Subjects',
      value: counts.subjects,
      hint: 'Available to your account',
      to: { path: '/classes', query: { section: 'subjects' } },
    },
    {
      icon: 'camera',
      label: 'Cameras',
      value: counts.cameras,
      hint: 'Configured classroom cameras',
      to: { path: '/classes', query: { section: 'cameras' } },
    },
    {
      icon: 'calendar',
      label: 'Sessions Today',
      value: counts.sessions_today,
      hint: 'Recorded today',
      to: '/session',
    },
  ]
}
