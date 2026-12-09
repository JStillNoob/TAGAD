<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import AppConfirmDialog from '../components/AppConfirmDialog.vue'
import AppDialog from '../components/AppDialog.vue'
import AppLayout from '../layouts/AppLayout.vue'
import PaginationControls from '../components/PaginationControls.vue'
import { useConfirmation } from '../useConfirmation'
import {
  approveAdminPayment,
  createAdminPlan,
  fetchAdminPayments,
  fetchAdminPlans,
  fetchAdminSubscriptions,
  formatBillingDate,
  formatPhp,
  paymentStatusMeta,
  recordAdminPayment,
  rejectAdminPayment,
  subscriptionStatusMeta,
  updateAdminPlan,
  updateAdminSubscription,
} from '../billing'

const activeTab = ref('subscriptions')
const loading = ref(true)
const saving = ref(false)
const pageError = ref('')
const success = ref('')

const plans = ref([])
const subscriptions = ref([])
const subSummary = ref({ total: 0, active: 0, trial: 0, past_due: 0, suspended: 0 })
const subSearch = ref('')
const subStatus = ref('all')

const payments = ref([])
const paymentCount = ref(0)
const paymentPage = ref(1)
const paymentStatus = ref('all')
const paymentSearch = ref('')

const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

// Subscription manage modal
const manageModalOpen = ref(false)
const managingSub = ref(null)
const manageError = ref('')
const manageForm = reactive({
  plan_id: '',
  action: '',
  extend_days: 30,
  grace_period_days: 5,
  suspended_reason: '',
})

// Record direct payment modal
const recordModalOpen = ref(false)
const recordError = ref('')
const recordForm = reactive({
  organization_id: '',
  plan_id: '',
  reference_number: '',
  notes: '',
})

// Plan create/edit modal
const planModalOpen = ref(false)
const editingPlanId = ref(null)
const planError = ref('')
const planForm = reactive({
  code: '',
  name: '',
  description: '',
  duration_days: 30,
  price_php: '2499.00',
  max_classrooms: 3,
  max_cameras: 9,
  max_teachers: 15,
  is_active: true,
  is_public: true,
  sort_order: 10,
})

async function loadPlans() {
  const data = await fetchAdminPlans()
  plans.value = data.results || []
}

async function loadSubscriptions() {
  const data = await fetchAdminSubscriptions({
    search: subSearch.value.trim(),
    status: subStatus.value,
  })
  subscriptions.value = data.results || []
  subSummary.value = data.summary || { total: 0, active: 0, trial: 0, past_due: 0, suspended: 0 }
}

async function loadPayments(page = paymentPage.value) {
  const data = await fetchAdminPayments({
    page,
    search: paymentSearch.value.trim(),
    status: paymentStatus.value,
  })
  payments.value = data.results || []
  paymentCount.value = data.count || 0
  paymentPage.value = page
}

async function loadAll() {
  loading.value = true
  pageError.value = ''
  try {
    await Promise.all([loadPlans(), loadSubscriptions(), loadPayments(1)])
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

function openManageSub(sub) {
  managingSub.value = sub
  manageForm.plan_id = sub.plan.id
  manageForm.action = ''
  manageForm.extend_days = sub.plan.duration_days || 30
  manageForm.grace_period_days = sub.grace_period_days
  manageForm.suspended_reason = sub.suspended_reason || ''
  manageError.value = ''
  manageModalOpen.value = true
}

function closeManageSub() {
  if (saving.value) return
  manageModalOpen.value = false
  managingSub.value = null
}

async function saveManageSub() {
  if (!managingSub.value || saving.value) return
  saving.value = true
  manageError.value = ''
  success.value = ''
  try {
    const payload = {
      plan_id: Number(manageForm.plan_id),
      grace_period_days: Number(manageForm.grace_period_days),
    }
    if (manageForm.action) {
      payload.action = manageForm.action
      if (manageForm.action === 'extend' || manageForm.action === 'activate') {
        payload.extend_days = Number(manageForm.extend_days) || 30
      }
      if (manageForm.action === 'suspend') {
        payload.suspended_reason = manageForm.suspended_reason.trim()
      }
    }
    await updateAdminSubscription(managingSub.value.organization_id, payload)
    success.value = `Updated subscription for ${managingSub.value.organization_name}.`
    manageModalOpen.value = false
    managingSub.value = null
    await loadSubscriptions()
  } catch (error) {
    manageError.value = error.message
  } finally {
    saving.value = false
  }
}

function openRecordPayment(sub) {
  recordForm.organization_id = sub ? sub.organization_id : (subscriptions.value[0]?.organization_id || '')
  recordForm.plan_id = sub ? sub.plan.id : (plans.value.find((p) => Number(p.price_php) > 0)?.id || '')
  recordForm.reference_number = ''
  recordForm.notes = ''
  recordError.value = ''
  recordModalOpen.value = true
}

function closeRecordPayment() {
  if (saving.value) return
  recordModalOpen.value = false
}

async function submitRecordPayment() {
  if (saving.value) return
  saving.value = true
  recordError.value = ''
  success.value = ''
  try {
    const data = await recordAdminPayment({
      organization_id: Number(recordForm.organization_id),
      plan_id: Number(recordForm.plan_id),
      reference_number: recordForm.reference_number.trim(),
      notes: recordForm.notes.trim(),
    })
    success.value = `Recorded payment ${data.payment.invoice_number} and updated subscription.`
    recordModalOpen.value = false
    await Promise.all([loadSubscriptions(), loadPayments(1)])
  } catch (error) {
    recordError.value = error.message
  } finally {
    saving.value = false
  }
}

async function handleApprovePayment(record) {
  const confirmed = await requestConfirmation({
    title: 'Approve payment and activate subscription?',
    description: `Approve ${record.invoice_number} (${formatPhp(record.amount_php)}) for ${record.organization_name} on the ${record.plan_name} monthly plan?`,
    confirmLabel: 'Approve payment',
  })
  if (!confirmed) return
  pageError.value = ''
  success.value = ''
  try {
    await approveAdminPayment(record.id)
    success.value = `Approved ${record.invoice_number} for ${record.organization_name}.`
    await Promise.all([loadSubscriptions(), loadPayments(paymentPage.value)])
  } catch (error) {
    pageError.value = error.message
  }
}

async function handleRejectPayment(record) {
  const confirmed = await requestConfirmation({
    title: 'Void pending invoice?',
    description: `${record.invoice_number} for ${record.organization_name} will be marked as Void and will not extend the subscription.`,
    confirmLabel: 'Void invoice',
    destructive: true,
  })
  if (!confirmed) return
  pageError.value = ''
  success.value = ''
  try {
    await rejectAdminPayment(record.id)
    success.value = `Voided invoice ${record.invoice_number}.`
    await loadPayments(paymentPage.value)
  } catch (error) {
    pageError.value = error.message
  }
}

function openCreatePlan() {
  editingPlanId.value = null
  Object.assign(planForm, {
    code: '',
    name: '',
    description: '',
    duration_days: 30,
    price_php: '2499.00',
    max_classrooms: 3,
    max_cameras: 9,
    max_teachers: 15,
    is_active: true,
    is_public: true,
    sort_order: plans.value.length + 1,
  })
  planError.value = ''
  planModalOpen.value = true
}

function openEditPlan(plan) {
  editingPlanId.value = plan.id
  Object.assign(planForm, {
    code: plan.code,
    name: plan.name,
    description: plan.description,
    duration_days: plan.duration_days,
    price_php: plan.price_php,
    max_classrooms: plan.max_classrooms,
    max_cameras: plan.max_cameras,
    max_teachers: plan.max_teachers,
    is_active: plan.is_active,
    is_public: plan.is_public,
    sort_order: plan.sort_order,
  })
  planError.value = ''
  planModalOpen.value = true
}

function closePlanModal() {
  if (saving.value) return
  planModalOpen.value = false
  editingPlanId.value = null
}

async function savePlan() {
  if (saving.value) return
  saving.value = true
  planError.value = ''
  success.value = ''
  try {
    const payload = {
      code: planForm.code.trim().toLowerCase(),
      name: planForm.name.trim(),
      description: planForm.description.trim(),
      billing_interval: 'monthly',
      duration_days: Number(planForm.duration_days),
      price_php: String(planForm.price_php),
      max_classrooms: Number(planForm.max_classrooms),
      max_cameras: Number(planForm.max_cameras),
      max_teachers: Number(planForm.max_teachers),
      is_active: Boolean(planForm.is_active),
      is_public: Boolean(planForm.is_public),
      sort_order: Number(planForm.sort_order),
    }
    if (editingPlanId.value) {
      await updateAdminPlan(editingPlanId.value, payload)
      success.value = `Updated plan ${payload.name}.`
    } else {
      await createAdminPlan(payload)
      success.value = `Created plan ${payload.name}.`
    }
    planModalOpen.value = false
    editingPlanId.value = null
    await Promise.all([loadPlans(), loadSubscriptions()])
  } catch (error) {
    planError.value = error.message
  } finally {
    saving.value = false
  }
}

let subTimer = null
watch([subSearch, subStatus], () => {
  clearTimeout(subTimer)
  subTimer = setTimeout(() => {
    loadSubscriptions().catch((err) => { pageError.value = err.message })
  }, 250)
})

let payTimer = null
watch([paymentSearch, paymentStatus], () => {
  clearTimeout(payTimer)
  payTimer = setTimeout(() => {
    loadPayments(1).catch((err) => { pageError.value = err.message })
  }, 250)
})

onMounted(loadAll)
</script>

<template>
  <AppLayout page-title="Plans & Billing">
    <div class="platform-management-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Plans &amp; Subscriptions</h1>
          <p>Configure monthly school tiers, monitor tenant usage, and approve institutional invoices.</p>
          <div class="platform-management-hero-actions">
            <button type="button" class="btn-primary" @click="openRecordPayment(null)">Record Payment</button>
            <button type="button" class="btn-secondary" @click="openCreatePlan">Add Plan</button>
          </div>
        </div>
        <img src="/illustrations/platform-hero.png" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <div v-if="pageError" class="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
        <span>{{ pageError }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageError = ''">Dismiss</button>
      </div>
      <div v-if="success" class="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status" aria-live="polite">
        <span>{{ success }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="success = ''">Dismiss</button>
      </div>

      <section class="classes-stats grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Subscription status summary">
        <div class="stat-card classes-stat-card">
          <span class="classes-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg>
          </span>
          <div>
            <p>Active</p>
            <strong class="text-right tabular-nums">{{ subSummary.active }}</strong>
            <small>Current paid plans</small>
          </div>
        </div>
        <div class="stat-card classes-stat-card">
          <span class="classes-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
          </span>
          <div>
            <p>Trial</p>
            <strong class="text-right tabular-nums">{{ subSummary.trial }}</strong>
            <small>Evaluation period</small>
          </div>
        </div>
        <div class="stat-card classes-stat-card" :class="{ 'kpi-is-warning': subSummary.past_due > 0 }">
          <span class="classes-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 9v4m0 4h.01M10.3 3.9 2.6 17a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" /></svg>
          </span>
          <div>
            <p>Past Due</p>
            <strong class="text-right tabular-nums">{{ subSummary.past_due }}</strong>
            <small>In renewal grace</small>
          </div>
        </div>
        <div class="stat-card classes-stat-card" :class="{ 'kpi-is-alert': subSummary.suspended > 0 }">
          <span class="classes-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="m8 8 8 8" /></svg>
          </span>
          <div>
            <p>Suspended</p>
            <strong class="text-right tabular-nums">{{ subSummary.suspended }}</strong>
            <small>Sessions paused</small>
          </div>
        </div>
      </section>

      <section class="platform-data-panel page-card" aria-label="Platform billing records">
        <div class="classes-section-switcher border-b border-gray-200 px-4 py-3">
          <div class="classes-section-tabs" role="tablist" aria-label="Platform billing sections">
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'subscriptions'"
              :class="{ active: activeTab === 'subscriptions' }"
              @click="activeTab = 'subscriptions'"
            >
              Organization Subscriptions
              <span>{{ subscriptions.length }}</span>
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'payments'"
              :class="{ active: activeTab === 'payments' }"
              @click="activeTab = 'payments'"
            >
              Invoices &amp; Payments
              <span>{{ paymentCount }}</span>
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'plans'"
              :class="{ active: activeTab === 'plans' }"
              @click="activeTab = 'plans'"
            >
              Monthly Plans
              <span>{{ plans.length }}</span>
            </button>
          </div>
        </div>

        <div v-if="loading" class="p-10 text-center text-sm text-gray-500">Loading platform billing…</div>

        <!-- Subscriptions Tab -->
        <div v-else-if="activeTab === 'subscriptions'" role="tabpanel" aria-label="Organization subscriptions">
        <div class="platform-filter-panel platform-organization-filters" role="group" aria-label="Subscription filters">
          <label class="platform-filter-field">
            <span>Search</span>
            <span class="platform-search-field">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></svg>
              <input v-model="subSearch" type="search" placeholder="School name, code, or plan…" />
            </span>
          </label>
          <label class="platform-filter-field">
            <span>Status</span>
            <select v-model="subStatus">
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="trial">Trial</option>
              <option value="past_due">Past Due</option>
              <option value="suspended">Suspended</option>
            </select>
          </label>
        </div>

        <div v-if="!subscriptions.length" class="p-10 text-center text-sm text-gray-500">No organization subscriptions match these filters.</div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-3">Organization</th>
                <th class="px-5 py-3">Plan</th>
                <th class="px-5 py-3">Usage (Rooms / Cams / Teachers)</th>
                <th class="px-5 py-3">Renewal</th>
                <th class="px-5 py-3">Status</th>
                <th class="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="sub in subscriptions" :key="sub.id">
                <td data-label="Organization" data-primary class="px-5 py-4 font-semibold text-gray-900">
                  {{ sub.organization_name }}
                  <div class="text-xs font-normal text-gray-500">{{ sub.organization_code }}</div>
                </td>
                <td data-label="Plan" class="px-5 py-4 text-gray-800">
                  <div class="font-semibold">{{ sub.plan.name }}</div>
                  <div class="text-xs text-gray-500">{{ formatPhp(sub.plan.price_php) }} / mo</div>
                </td>
                <td data-label="Usage" class="px-5 py-4 text-xs text-gray-700">
                  {{ sub.usage.classrooms.used }}/{{ sub.usage.classrooms.limit }} rooms ·
                  {{ sub.usage.cameras.used }}/{{ sub.usage.cameras.limit }} cams ·
                  {{ sub.usage.teachers.used }}/{{ sub.usage.teachers.limit }} teachers
                </td>
                <td data-label="Renewal" class="px-5 py-4 text-xs text-gray-600">
                  {{ formatBillingDate(sub.current_period_end) }}
                  <div v-if="sub.days_remaining >= 0">{{ sub.days_remaining }} day(s) left</div>
                  <div v-else class="text-amber-700">{{ Math.abs(sub.days_remaining) }} day(s) overdue</div>
                </td>
                <td data-label="Status" class="px-5 py-4">
                  <span :class="subscriptionStatusMeta(sub.status).badgeClass" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">
                    {{ sub.status_label }}
                  </span>
                </td>
                <td data-label="Actions" data-actions class="px-5 py-4">
                  <div class="platform-row-actions">
                    <button type="button" class="platform-action-button" @click="openManageSub(sub)">Manage</button>
                    <button type="button" class="platform-action-button" @click="openRecordPayment(sub)">Record Payment</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        </div>

        <!-- Payments Tab -->
        <div v-else-if="activeTab === 'payments'" role="tabpanel" aria-label="Invoices and payments">
        <div class="platform-filter-panel platform-organization-filters" role="group" aria-label="Payment filters">
          <label class="platform-filter-field">
            <span>Search</span>
            <span class="platform-search-field">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></svg>
              <input v-model="paymentSearch" type="search" placeholder="Invoice #, reference, or school…" />
            </span>
          </label>
          <label class="platform-filter-field">
            <span>Status</span>
            <select v-model="paymentStatus">
              <option value="all">All</option>
              <option value="pending">Pending approval</option>
              <option value="paid">Paid</option>
              <option value="void">Void</option>
              <option value="failed">Failed</option>
            </select>
          </label>
        </div>

        <div v-if="!payments.length" class="p-10 text-center text-sm text-gray-500">No payment records match these filters.</div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-3">Invoice</th>
                <th class="px-5 py-3">Organization</th>
                <th class="px-5 py-3">Plan</th>
                <th class="px-5 py-3">Amount</th>
                <th class="px-5 py-3">Method</th>
                <th class="px-5 py-3">Status</th>
                <th class="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="record in payments" :key="record.id">
                <td data-label="Invoice" data-primary class="px-5 py-4 font-mono text-xs font-semibold text-gray-900">
                  {{ record.invoice_number }}
                  <div v-if="record.reference_number && record.reference_number !== record.invoice_number" class="mt-0.5 font-sans font-normal text-gray-500">
                    Ref: {{ record.reference_number }}
                  </div>
                </td>
                <td data-label="Organization" class="px-5 py-4 text-gray-800">{{ record.organization_name }}</td>
                <td data-label="Plan" class="px-5 py-4 text-gray-800">{{ record.plan_name }}</td>
                <td data-label="Amount" class="px-5 py-4 font-semibold text-gray-900">{{ formatPhp(record.amount_php) }}</td>
                <td data-label="Method" class="px-5 py-4 text-gray-600">{{ record.method_label }}</td>
                <td data-label="Status" class="px-5 py-4">
                  <span :class="paymentStatusMeta(record.status).badgeClass" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">
                    {{ record.status_label }}
                  </span>
                </td>
                <td data-label="Actions" data-actions class="px-5 py-4">
                  <div v-if="record.status === 'pending'" class="platform-row-actions">
                    <button type="button" class="btn-primary min-h-11 px-3 py-1.5 text-xs" @click="handleApprovePayment(record)">Approve</button>
                    <button type="button" class="platform-action-button is-alert" @click="handleRejectPayment(record)">Void</button>
                  </div>
                  <span v-else class="block text-right text-xs text-gray-500">{{ formatBillingDate(record.paid_at || record.created_at) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls class="platform-pagination" :page="paymentPage" :count="paymentCount" :page-size="20" :disabled="loading" @change="loadPayments" />
        </div>

        <!-- Plans Tab -->
        <div v-else role="tabpanel" aria-label="Monthly plans">
        <div class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-5 py-3">Plan</th>
                <th class="px-5 py-3">Monthly Price</th>
                <th class="px-5 py-3">Cycle</th>
                <th class="px-5 py-3">Quotas (Rooms / Cams / Teachers)</th>
                <th class="px-5 py-3">Visibility</th>
                <th class="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="plan in plans" :key="plan.id">
                <td data-label="Plan" data-primary class="px-5 py-4 font-semibold text-gray-900">
                  {{ plan.name }}
                  <div class="text-xs font-normal text-gray-500">{{ plan.code }}</div>
                </td>
                <td data-label="Monthly Price" class="px-5 py-4 font-semibold text-gray-900">{{ formatPhp(plan.price_php) }}</td>
                <td data-label="Cycle" class="px-5 py-4 text-gray-600">{{ plan.duration_days }} days</td>
                <td data-label="Quotas" class="px-5 py-4 text-gray-700">
                  {{ plan.max_classrooms }} / {{ plan.max_cameras }} / {{ plan.max_teachers }}
                </td>
                <td data-label="Visibility" class="px-5 py-4">
                  <span
                    class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold"
                    :class="plan.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'"
                  >
                    {{ plan.is_active ? (plan.is_public ? 'Active · Public' : 'Active · Private') : 'Inactive' }}
                  </span>
                </td>
                <td data-label="Actions" data-actions class="px-5 py-4">
                  <div class="platform-row-actions">
                    <button type="button" class="platform-action-button" @click="openEditPlan(plan)">Edit Plan</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        </div>
      </section>
    </div>

    <!-- Manage Subscription Modal -->
    <AppDialog
      :open="manageModalOpen"
      labelledby="manage-sub-title"
      panel-class="max-w-lg"
      :busy="saving"
      @close="closeManageSub"
    >
      <form @submit.prevent="saveManageSub">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <h2 id="manage-sub-title" class="text-lg font-semibold text-gray-900">
            Manage Subscription — {{ managingSub?.organization_name }}
          </h2>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closeManageSub">✕</button>
        </div>
        <div class="space-y-4 p-6">
          <div v-if="manageError" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ manageError }}</div>
          <label class="block text-sm font-semibold text-gray-700">
            Monthly Plan
            <select v-model="manageForm.plan_id" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal">
              <option v-for="plan in plans" :key="plan.id" :value="plan.id">
                {{ plan.name }} — {{ formatPhp(plan.price_php) }}/mo ({{ plan.max_classrooms }} rooms / {{ plan.max_cameras }} cams / {{ plan.max_teachers }} teachers)
              </option>
            </select>
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Subscription Action
            <select v-model="manageForm.action" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal">
              <option value="">Keep current status &amp; cycle</option>
              <option value="extend">Extend current cycle (+days)</option>
              <option value="activate">Activate fresh cycle from today</option>
              <option value="reactivate">Reactivate suspended subscription</option>
              <option value="suspend">Suspend subscription</option>
            </select>
          </label>
          <label v-if="manageForm.action === 'extend' || manageForm.action === 'activate'" class="block text-sm font-semibold text-gray-700">
            Days to add
            <input v-model.number="manageForm.extend_days" type="number" min="1" max="365" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label v-if="manageForm.action === 'suspend'" class="block text-sm font-semibold text-gray-700">
            Suspension reason
            <input v-model.trim="manageForm.suspended_reason" maxlength="255" placeholder="e.g. Overdue monthly invoice" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Grace period (days)
            <input v-model.number="manageForm.grace_period_days" type="number" min="0" max="30" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
        </div>
        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeManageSub">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Changes' }}</button>
        </div>
      </form>
    </AppDialog>

    <!-- Record Direct Payment Modal -->
    <AppDialog
      :open="recordModalOpen"
      labelledby="record-payment-title"
      panel-class="max-w-lg"
      :busy="saving"
      @close="closeRecordPayment"
    >
      <form @submit.prevent="submitRecordPayment">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <h2 id="record-payment-title" class="text-lg font-semibold text-gray-900">Record Institutional Payment</h2>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closeRecordPayment">✕</button>
        </div>
        <div class="space-y-4 p-6">
          <div v-if="recordError" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ recordError }}</div>
          <label class="block text-sm font-semibold text-gray-700">
            Organization *
            <select v-model="recordForm.organization_id" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal">
              <option v-for="sub in subscriptions" :key="sub.organization_id" :value="sub.organization_id">
                {{ sub.organization_name }} ({{ sub.organization_code }})
              </option>
            </select>
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Monthly Plan *
            <select v-model="recordForm.plan_id" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal">
              <option v-for="plan in plans" :key="plan.id" :value="plan.id">
                {{ plan.name }} — {{ formatPhp(plan.price_php) }} / mo
              </option>
            </select>
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Reference / OR number
            <input v-model.trim="recordForm.reference_number" maxlength="100" placeholder="e.g. OR-2026-0091" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Notes
            <textarea v-model.trim="recordForm.notes" rows="2" maxlength="500" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal"></textarea>
          </label>
        </div>
        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeRecordPayment">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Recording…' : 'Record &amp; Activate' }}</button>
        </div>
      </form>
    </AppDialog>

    <!-- Create/Edit Plan Modal -->
    <AppDialog
      :open="planModalOpen"
      labelledby="plan-form-title"
      panel-class="max-w-xl"
      :busy="saving"
      @close="closePlanModal"
    >
      <form @submit.prevent="savePlan">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <h2 id="plan-form-title" class="text-lg font-semibold text-gray-900">{{ editingPlanId ? 'Edit Monthly Plan' : 'Create Monthly Plan' }}</h2>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closePlanModal">✕</button>
        </div>
        <div class="grid gap-4 p-6 sm:grid-cols-2">
          <div v-if="planError" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 sm:col-span-2" role="alert">{{ planError }}</div>
          <label class="text-sm font-semibold text-gray-700">
            Plan code *
            <input v-model.trim="planForm.code" required maxlength="30" placeholder="e.g. starter" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Plan name *
            <input v-model.trim="planForm.name" required maxlength="80" placeholder="e.g. Starter" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Monthly price (PHP) *
            <input v-model="planForm.price_php" type="number" step="0.01" min="0" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Cycle length (days) *
            <input v-model.number="planForm.duration_days" type="number" min="1" max="365" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Max classrooms *
            <input v-model.number="planForm.max_classrooms" type="number" min="1" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Max cameras *
            <input v-model.number="planForm.max_cameras" type="number" min="1" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Max active teachers *
            <input v-model.number="planForm.max_teachers" type="number" min="1" required class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700">
            Display order
            <input v-model.number="planForm.sort_order" type="number" min="0" max="999" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal" />
          </label>
          <label class="text-sm font-semibold text-gray-700 sm:col-span-2">
            Description
            <textarea v-model.trim="planForm.description" rows="2" class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal"></textarea>
          </label>
          <label class="flex items-center gap-2 text-sm text-gray-700">
            <input v-model="planForm.is_active" type="checkbox" class="h-4 w-4 rounded border-gray-300" />
            Active plan
          </label>
          <label class="flex items-center gap-2 text-sm text-gray-700">
            <input v-model="planForm.is_public" type="checkbox" class="h-4 w-4 rounded border-gray-300" />
            Visible to Organization Admins
          </label>
        </div>
        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closePlanModal">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Plan' }}</button>
        </div>
      </form>
    </AppDialog>

    <AppConfirmDialog
      :open="Boolean(confirmation)"
      v-bind="confirmation || {}"
      @confirm="acceptConfirmation"
      @cancel="cancelConfirmation"
    />
  </AppLayout>
</template>
