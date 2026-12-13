import { apiRequest } from './api.js'
import { paginationQuery } from './pagination.js'

export function fetchClassrooms(parameters = {}) {
  return apiRequest(`/api/auth/classrooms/${paginationQuery(parameters)}`)
}

export function createClassroom(classroom) {
  return apiRequest('/api/auth/classrooms/', {
    method: 'POST',
    body: JSON.stringify(classroom),
  })
}

export function updateClassroom(id, changes) {
  return apiRequest(`/api/auth/classrooms/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
  })
}

export function deleteClassroom(id) {
  return apiRequest(`/api/auth/classrooms/${id}/`, { method: 'DELETE' })
}

export function restoreClassroom(id) {
  return apiRequest(`/api/auth/classrooms/${id}/restore/`, { method: 'POST' })
}

export function fetchSubjects(parameters = {}) {
  return apiRequest(`/api/auth/subjects/${paginationQuery(parameters)}`)
}

export function createSubject(subject) {
  return apiRequest('/api/auth/subjects/', {
    method: 'POST',
    body: JSON.stringify(subject),
  })
}

export function updateSubject(id, changes) {
  return apiRequest(`/api/auth/subjects/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
  })
}

export function deleteSubject(id) {
  return apiRequest(`/api/auth/subjects/${id}/`, { method: 'DELETE' })
}

export function restoreSubject(id) {
  return apiRequest(`/api/auth/subjects/${id}/restore/`, { method: 'POST' })
}

export function fetchClassManagementOptions() {
  return apiRequest('/api/auth/class-management/options/')
}

export function createQuickSetup(setup) {
  return apiRequest('/api/auth/class-management/quick-setup/', {
    method: 'POST',
    body: JSON.stringify(setup),
  })
}

export function fetchCameras(parameters = {}) {
  return apiRequest(`/api/auth/cameras/${paginationQuery(parameters)}`)
}

export function createCamera(camera) {
  return apiRequest('/api/auth/cameras/', {
    method: 'POST',
    body: JSON.stringify(camera),
  })
}

export function updateCamera(id, changes) {
  return apiRequest(`/api/auth/cameras/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
  })
}

export function deleteCamera(id) {
  return apiRequest(`/api/auth/cameras/${id}/`, { method: 'DELETE' })
}

export function restoreCamera(id) {
  return apiRequest(`/api/auth/cameras/${id}/restore/`, { method: 'POST' })
}

export function classroomReadiness(classroom) {
  if (!classroom) return { key: 'setup', label: 'Needs setup', badgeClass: 'badge-disengaged' }
  if (classroom.is_archived) return { key: 'archived', label: 'Archived', badgeClass: 'classes-readiness-archived' }
  const hasCameras = Number(classroom.camera_count || 0) > 0
  const hasSubjects = Number(classroom.subject_count || 0) > 0
  if (hasCameras && hasSubjects) return { key: 'ready', label: 'Ready', badgeClass: 'badge-attentive' }
  if (!hasCameras && !hasSubjects) return { key: 'setup', label: 'Needs setup', badgeClass: 'badge-disengaged' }
  if (!hasCameras) return { key: 'camera', label: 'Needs camera', badgeClass: 'badge-confused' }
  return { key: 'subject', label: 'Needs subject', badgeClass: 'badge-bored' }
}

export function orderedClassSections({
  canManage = false,
  canSchedule = false,
  canManageSubjects = canManage,
  canManageStations = canSchedule,
  counts = {},
} = {}) {
  const classrooms = { id: 'classrooms', label: 'Classrooms', count: counts.classrooms }
  const cameras = { id: 'cameras', label: 'Cameras', count: counts.cameras }
  const subjects = { id: 'subjects', label: canManage ? 'Subjects' : 'My Subjects', count: counts.subjects }
  if (!canManage) {
    return [
      subjects,
      { id: 'my_schedule', label: 'My Schedule' },
    ]
  }
  return [
    classrooms,
    cameras,
    ...(canManageSubjects ? [subjects] : []),
    ...(canSchedule ? [{ id: 'schedule', label: 'Schedule' }] : []),
    ...(canManageStations ? [{ id: 'stations', label: 'Edge Stations' }] : []),
  ]
}

export function fetchTeacherTimetable(parameters = {}) {
  return apiRequest(`/api/auth/my-schedule/timetable/${paginationQuery(parameters)}`)
}

export function defaultClassSection({
  canManage = false,
  canSchedule = false,
  canManageSubjects = canManage,
  canManageStations = canSchedule,
  requestedSection = '',
} = {}) {
  const allowed = orderedClassSections({
    canManage,
    canSchedule,
    canManageSubjects,
    canManageStations,
  }).map((section) => section.id)
  if (requestedSection && allowed.includes(requestedSection)) return requestedSection
  return canManage ? 'classrooms' : 'subjects'
}

export function nextTableSort(currentOrdering = '', field = '') {
  if (!field) return ''
  if (currentOrdering === field) return `-${field}`
  if (currentOrdering === `-${field}`) return ''
  return field
}

export function sortDirection(currentOrdering = '', field = '') {
  if (!field) return 'none'
  if (currentOrdering === field) return 'ascending'
  if (currentOrdering === `-${field}`) return 'descending'
  return 'none'
}

export function sortArrow(currentOrdering = '', field = '') {
  const dir = sortDirection(currentOrdering, field)
  if (dir === 'ascending') return '↑'
  if (dir === 'descending') return '↓'
  return '↕'
}
