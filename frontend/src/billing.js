import { apiRequest } from './api.js'

export function formatPhp(amount) {
  const numeric = Number(amount)
  if (!Number.isFinite(numeric)) return 'PHP 0.00'
  return `₱${numeric.toLocaleString('en-PH', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export function formatBillingDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('en-PH', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export function subscriptionStatusMeta(status) {
  const map = {
    active: { label: 'Active', badgeClass: 'bg-emerald-50 text-emerald-700' },
    trial: { label: 'Trial', badgeClass: 'bg-indigo-50 text-indigo-700' },
    past_due: { label: 'Past Due', badgeClass: 'bg-amber-50 text-amber-700' },
    suspended: { label: 'Suspended', badgeClass: 'bg-red-50 text-red-700' },
  }
  return map[status] || { label: status || 'Unknown', badgeClass: 'bg-gray-100 text-gray-700' }
}

export function paymentStatusMeta(status) {
  const map = {
    paid: { label: 'Paid', badgeClass: 'bg-emerald-50 text-emerald-700' },
    pending: { label: 'Pending', badgeClass: 'bg-amber-50 text-amber-700' },
    failed: { label: 'Failed', badgeClass: 'bg-red-50 text-red-700' },
    cancelled: { label: 'Cancelled', badgeClass: 'bg-gray-100 text-gray-600' },
    void: { label: 'Void', badgeClass: 'bg-gray-100 text-gray-600' },
  }
  return map[status] || { label: status || 'Unknown', badgeClass: 'bg-gray-100 text-gray-700' }
}

export function fetchOrgBilling() {
  return apiRequest('/api/auth/billing/')
}

export function requestInstitutionalInvoice(payload) {
  return apiRequest('/api/auth/billing/invoice/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function createStripeCheckout(planId, { acceptedTerms = true } = {}) {
  return apiRequest('/api/auth/billing/checkout/', {
    method: 'POST',
    body: JSON.stringify({ plan_id: planId, accepted_terms: Boolean(acceptedTerms) }),
  })
}

export function verifyStripeCheckout(invoiceNumber) {
  return apiRequest('/api/auth/billing/checkout/verify/', {
    method: 'POST',
    body: JSON.stringify({ invoice_number: invoiceNumber }),
  })
}

export function fetchAdminPlans() {
  return apiRequest('/api/auth/admin/billing/plans/')
}

export function createAdminPlan(payload) {
  return apiRequest('/api/auth/admin/billing/plans/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateAdminPlan(planId, payload) {
  return apiRequest(`/api/auth/admin/billing/plans/${planId}/`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function fetchAdminSubscriptions({ search = '', status = 'all' } = {}) {
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (status && status !== 'all') params.set('status', status)
  const query = params.toString()
  return apiRequest(`/api/auth/admin/billing/subscriptions/${query ? `?${query}` : ''}`)
}

export function updateAdminSubscription(organizationId, payload) {
  return apiRequest(`/api/auth/admin/billing/subscriptions/${organizationId}/`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function fetchAdminPayments({ page = 1, search = '', status = 'all', method = 'all' } = {}) {
  const params = new URLSearchParams({ page: String(page) })
  if (search) params.set('search', search)
  if (status && status !== 'all') params.set('status', status)
  if (method && method !== 'all') params.set('method', method)
  return apiRequest(`/api/auth/admin/billing/payments/?${params.toString()}`)
}

export function recordAdminPayment(payload) {
  return apiRequest('/api/auth/admin/billing/payments/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function approveAdminPayment(paymentId, notes = '') {
  return apiRequest(`/api/auth/admin/billing/payments/${paymentId}/approve/`, {
    method: 'POST',
    body: JSON.stringify(notes ? { notes } : {}),
  })
}

export function rejectAdminPayment(paymentId, notes = '') {
  return apiRequest(`/api/auth/admin/billing/payments/${paymentId}/reject/`, {
    method: 'POST',
    body: JSON.stringify(notes ? { notes } : {}),
  })
}
