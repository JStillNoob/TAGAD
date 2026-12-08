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
