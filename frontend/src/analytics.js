import { apiRequest } from './api.js'
import { paginationQuery } from './pagination.js'

export function fetchAnalyticsSessions(parameters = {}) {
  return apiRequest(`/api/auth/analytics/sessions/${paginationQuery(parameters)}`)
}

export function fetchSessionAnalytics(sessionId) {
  return apiRequest(`/api/auth/analytics/sessions/${sessionId}/`)
}

export function analyticsCsvUrl(sessionId) {
  return `/api/auth/analytics/sessions/${sessionId}/csv/`
}

export function fetchPresentationInsights({ groupBy = 'presentation', search = '', subject = '' } = {}) {
  const params = new URLSearchParams()
  if (groupBy) params.set('group_by', groupBy)
  if (search) params.set('search', search)
  if (subject) params.set('subject', String(subject))
  const query = params.toString()
  return apiRequest(`/api/auth/analytics/presentations/${query ? `?${query}` : ''}`)
}

export function fetchPresentationDetail({ groupBy = 'presentation', key = '' } = {}) {
  const params = new URLSearchParams()
  if (groupBy) params.set('group_by', groupBy)
  if (key) params.set('key', String(key))
  return apiRequest(`/api/auth/analytics/presentations/detail/?${params.toString()}`)
}

export function fetchTeacherRanking({ search = '', subject = '', presentation = '' } = {}) {
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (subject) params.set('subject', String(subject))
  if (presentation) params.set('presentation', String(presentation))
  const query = params.toString()
  return apiRequest(`/api/auth/analytics/teachers/${query ? `?${query}` : ''}`)
}

export function fetchTeacherRankingDetail(teacherId, { subject = '', presentation = '' } = {}) {
  const params = new URLSearchParams()
  if (subject) params.set('subject', String(subject))
  if (presentation) params.set('presentation', String(presentation))
  const query = params.toString()
  return apiRequest(`/api/auth/analytics/teachers/${teacherId}/${query ? `?${query}` : ''}`)
}

export function presentationEngagementBadgeClass(value) {
  if (value === null || value === undefined) return 'bg-gray-100 text-gray-600'
  if (value >= 60) return 'badge-engaged'
  if (value >= 40) return 'badge-attentive'
  if (value >= 25) return 'badge-confused'
  return 'badge-disengaged'
}

export function normalizeRecommendations(insights) {
  if (!insights) return []
  if (Array.isArray(insights.recommendations) && insights.recommendations.length) {
    return insights.recommendations
  }
  if (insights.recommendation) {
    return [
      {
        category: 'general',
        severity: 'neutral',
        focus_label: 'Recommendation',
        slide_number: null,
        slide_title: null,
        metric_label: '',
        summary: insights.recommendation,
        action: '',
      },
    ]
  }
  return []
}

export function recommendationBadgeClass(item) {
  if (!item) return 'badge-engaged'
  if (item.category === 'trend') {
    if (item.severity === 'positive') return 'badge-attentive'
    if (item.severity === 'medium') return 'badge-confused'
    return 'badge-engaged'
  }
  return {
    confusion: 'badge-confused',
    boredom: 'badge-bored',
    disengagement: 'badge-disengaged',
    pacing: 'badge-confused',
    strength: 'badge-engaged',
    steady: 'badge-attentive',
  }[item.category] || 'badge-engaged'
}
