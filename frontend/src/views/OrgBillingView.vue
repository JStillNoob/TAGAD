<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppDialog from '../components/AppDialog.vue'
import PaginationControls from '../components/PaginationControls.vue'
import AppLayout from '../layouts/AppLayout.vue'
import {
  createStripeCheckout,
  fetchOrgBilling,
  formatBillingDate,
  formatPhp,
  paymentStatusMeta,
  requestInstitutionalInvoice,
  subscriptionStatusMeta,
  verifyStripeCheckout,
} from '../billing'

const route = useRoute()
const router = useRouter()

const loading = ref(true)
const busy = ref(false)
const pageError = ref('')
const notice = ref('')
const subscription = ref(null)
const plans = ref([])
const payments = ref([])
const stripe = ref({ configured: false, mode: 'unconfigured', methods: [] })

const paymentSearch = ref('')
const paymentStatusFilter = ref('all')
const paymentMethodFilter = ref('all')
const paymentPage = ref(1)
const paymentPageSize = 10

const selectedPayment = ref(null)
const invoiceModalOpen = ref(false)
const invoicePlan = ref(null)
const invoiceForm = reactive({
  reference_number: '',
  notes: '',
})
const invoiceError = ref('')

const statusBadge = computed(() => subscriptionStatusMeta(subscription.value?.status))
const usageItems = computed(() => {
  const usage = subscription.value?.usage
  if (!usage) return []
  return [
    { key: 'classrooms', label: 'Active Classrooms', ...usage.classrooms },
    { key: 'cameras', label: 'Active Cameras', ...usage.cameras },
    { key: 'teachers', label: 'Active Teachers', ...usage.teachers },
  ]
})

const paymentCounts = computed(() => ({
  total: payments.value.length,
  paid: payments.value.filter((item) => item.status === 'paid').length,
  pending: payments.value.filter((item) => item.status === 'pending').length,
}))

const filteredPayments = computed(() => {
  const query = paymentSearch.value.trim().toLowerCase()
  return payments.value.filter((record) => {
    if (paymentStatusFilter.value !== 'all') {
      if (paymentStatusFilter.value === 'void_cancelled') {
        if (!['void', 'cancelled'].includes(record.status)) return false
      } else if (record.status !== paymentStatusFilter.value) {
        return false
      }
    }
    if (paymentMethodFilter.value === 'stripe') {
      if (!String(record.method || '').startsWith('stripe')) return false
    } else if (paymentMethodFilter.value === 'institutional') {
      if (!['institutional_invoice', 'admin_grant'].includes(record.method)) return false
    }
    if (query) {
      const haystack = [
        record.invoice_number,
        record.reference_number,
        record.plan_name,
        record.method_label,
        record.status_label,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
      if (!haystack.includes(query)) return false
    }
    return true
  })
})

const pagedPayments = computed(() => {
  const start = (paymentPage.value - 1) * paymentPageSize
  return filteredPayments.value.slice(start, start + paymentPageSize)
})

const hasActivePaymentFilters = computed(() =>
  Boolean(
    paymentSearch.value.trim()
    || paymentStatusFilter.value !== 'all'
    || paymentMethodFilter.value !== 'all',
  ),
)

watch([paymentSearch, paymentStatusFilter, paymentMethodFilter], () => {
  paymentPage.value = 1
})

function resetPaymentFilters() {
  paymentSearch.value = ''
  paymentStatusFilter.value = 'all'
  paymentMethodFilter.value = 'all'
  paymentPage.value = 1
}

function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('en-PH', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function openPaymentDetails(record) {
  selectedPayment.value = record
}

function closePaymentDetails() {
  selectedPayment.value = null
}

function printReceipt() {
  window.print()
}

async function loadBilling() {
  loading.value = true
  pageError.value = ''
  try {
    const data = await fetchOrgBilling()
    subscription.value = data.subscription
    plans.value = data.plans || []
    payments.value = data.payments || []
    stripe.value = data.stripe || { configured: false, mode: 'unconfigured', methods: [] }
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

async function handleCheckoutReturn() {
  const checkoutState = route.query.checkout
  const invoiceNumber = typeof route.query.invoice === 'string' ? route.query.invoice.trim() : ''
  if (!checkoutState) return
  if (checkoutState === 'cancelled') {
    notice.value = invoiceNumber
      ? `Online checkout for ${invoiceNumber} was cancelled. You can retry anytime or submit an institutional invoice.`
      : 'Online checkout was cancelled.'
    await router.replace({ path: '/billing', query: {} })
    return
  }
  if (checkoutState === 'success' && invoiceNumber) {
    busy.value = true
    pageError.value = ''
    try {
      const result = await verifyStripeCheckout(invoiceNumber)
      if (result.paid) {
        notice.value = `Payment ${invoiceNumber} confirmed. Your monthly subscription is now active.`
      } else {
        notice.value = `Payment ${invoiceNumber} is still being confirmed by Stripe. Refresh shortly or verify again below.`
      }
      await loadBilling()
    } catch (error) {
      pageError.value = error.message
    } finally {
      busy.value = false
      await router.replace({ path: '/billing', query: {} })
    }
  }
}

async function startOnlineCheckout(plan) {
  if (busy.value) return
  busy.value = true
  pageError.value = ''
  notice.value = ''
  try {
    const data = await createStripeCheckout(plan.id)
    if (data.checkout_url) {
      window.location.assign(data.checkout_url)
      return
    }
    await loadBilling()
  } catch (error) {
    pageError.value = error.message
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } finally {
    busy.value = false
  }
}

async function verifyInvoice(record) {
  if (busy.value) return
  busy.value = true
  pageError.value = ''
  notice.value = ''
  try {
    const result = await verifyStripeCheckout(record.invoice_number)
    notice.value = result.paid
      ? `Payment ${record.invoice_number} confirmed and applied.`
      : `Payment ${record.invoice_number} has not settled yet.`
    await loadBilling()
  } catch (error) {
    pageError.value = error.message
  } finally {
    busy.value = false
  }
}

function openInvoiceDialog(plan) {
  invoicePlan.value = plan
  invoiceForm.reference_number = ''
  invoiceForm.notes = ''
  invoiceError.value = ''
  invoiceModalOpen.value = true
}

function closeInvoiceDialog() {
  if (busy.value) return
  invoiceModalOpen.value = false
  invoicePlan.value = null
}

async function submitInvoice() {
  if (!invoicePlan.value || busy.value) return
  busy.value = true
  invoiceError.value = ''
  pageError.value = ''
  notice.value = ''
  try {
    const data = await requestInstitutionalInvoice({
      plan_id: invoicePlan.value.id,
      reference_number: invoiceForm.reference_number.trim(),
      notes: invoiceForm.notes.trim(),
    })
    notice.value = `Invoice ${data.payment.invoice_number} submitted for System Administrator approval.`
    invoiceModalOpen.value = false
    invoicePlan.value = null
    await loadBilling()
  } catch (error) {
    invoiceError.value = error.message
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await loadBilling()
  await handleCheckoutReturn()
})
</script>

<template>
  <AppLayout page-title="Billing & Plan">
    <div class="platform-management-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Billing &amp; Plan</h1>
          <p>Manage your school’s monthly subscription, usage limits, and payment records.</p>
        </div>
        <img src="/illustrations/organizations.webp" width="960" height="640" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <p v-if="pageError" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ pageError }}</p>
      <p v-if="notice" class="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700" role="status">{{ notice }}</p>

      <div
        v-if="subscription && subscription.status === 'suspended'"
        class="rounded-xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800"
        role="alert"
      >
        <p class="font-semibold">Subscription suspended</p>
        <p class="mt-1">
          New live monitoring sessions and resource additions are paused. Historical analytics and PDF/CSV reports remain accessible.
          <span v-if="subscription.suspended_reason"> Reason: {{ subscription.suspended_reason }}</span>
        </p>
      </div>

      <div
        v-else-if="subscription && subscription.status === 'past_due'"
        class="rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900"
        role="status"
      >
        <p class="font-semibold">Monthly renewal past due ({{ subscription.grace_days_remaining }} grace day(s) left)</p>
        <p class="mt-1">
          Renew your monthly plan before the grace period ends to avoid pausing new classroom sessions.
        </p>
      </div>

      <div v-if="loading" class="page-card p-10 text-center text-sm text-gray-500">Loading billing details…</div>

      <template v-else-if="subscription">
        <section class="space-y-4" aria-label="Current subscription overview">
          <div class="page-card p-6">
            <div class="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
              <div class="space-y-1.5">
                <div class="flex flex-wrap items-center gap-2.5">
                  <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">Current Monthly Plan</p>
                  <span :class="statusBadge.badgeClass" class="inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold">
                    {{ subscription.status_label }}
                  </span>
                </div>
                <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <h2 class="text-2xl font-semibold text-gray-900">{{ subscription.plan.name }}</h2>
                  <p class="text-sm font-semibold text-gray-700">
                    {{ formatPhp(subscription.plan.price_php) }}
                    <span class="font-normal text-gray-500">/ {{ subscription.plan.duration_days }} days</span>
                  </p>
                </div>
                <p class="text-sm text-gray-600">
                  {{ subscription.organization_name }} ({{ subscription.organization_code }})
                </p>
              </div>

              <div class="grid gap-3 sm:grid-cols-2 lg:min-w-[360px]">
                <div class="rounded-xl border border-[var(--border)] bg-[var(--bg)]/60 px-4 py-3">
                  <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">Current Cycle</p>
                  <p class="mt-1 text-sm font-semibold text-gray-900">
                    {{ formatBillingDate(subscription.current_period_start) }} – {{ formatBillingDate(subscription.current_period_end) }}
                  </p>
                </div>
                <div class="rounded-xl border border-[var(--border)] bg-[var(--bg)]/60 px-4 py-3">
                  <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">Renewal Status</p>
                  <p class="mt-1 text-sm font-semibold text-gray-900">
                    <template v-if="subscription.days_remaining >= 0">
                      {{ subscription.days_remaining }} day(s) remaining
                    </template>
                    <template v-else>
                      {{ Math.abs(subscription.days_remaining) }} day(s) overdue
                    </template>
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div class="grid gap-4 md:grid-cols-3">
            <div
              v-for="item in usageItems"
              :key="item.key"
              class="stat-card page-card p-5"
            >
              <div class="flex items-center justify-between gap-2">
                <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">{{ item.label }}</p>
                <span class="text-xs font-semibold text-gray-500">{{ item.percent }}%</span>
              </div>
              <p class="mt-2 text-2xl font-semibold text-gray-900">{{ item.used }} / {{ item.limit }}</p>
              <div class="mt-3 h-2 w-full overflow-hidden rounded-full bg-gray-200" aria-hidden="true">
                <div
                  class="h-full rounded-full transition-all"
                  :class="item.at_limit ? 'bg-red-500' : 'bg-[var(--primary)]'"
                  :style="{ width: `${item.percent}%` }"
                ></div>
              </div>
              <p class="mt-2 text-xs" :class="item.at_limit ? 'text-red-700 font-semibold' : 'text-gray-500'">
                {{ item.at_limit ? 'Plan limit reached' : `${item.limit - item.used} remaining` }}
              </p>
            </div>
          </div>
        </section>

        <section class="page-card p-6 space-y-4" aria-label="Monthly subscription plans">
          <div class="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 class="text-lg font-semibold text-gray-900">Monthly Plans</h2>
              <p class="text-sm text-gray-600">
                Renew early to add 30 days to your current cycle, or upgrade anytime for higher classroom, camera, and teacher limits.
              </p>
            </div>
            <span
              class="inline-flex self-start rounded-full px-3 py-1 text-xs font-semibold"
              :class="stripe.configured ? 'bg-indigo-50 text-indigo-700' : 'bg-gray-100 text-gray-600'"
            >
              {{ stripe.configured ? `Stripe ${stripe.mode === 'live' ? 'Live' : 'Sandbox'} ready` : 'Institutional Invoice mode' }}
            </span>
          </div>

          <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <article
              v-for="plan in plans"
              :key="plan.id"
              class="flex flex-col justify-between rounded-2xl border p-5"
              :class="plan.id === subscription.plan.id ? 'border-[var(--primary)] bg-[var(--primary-tint)]/35' : 'border-[var(--border)] bg-[var(--card)]'"
            >
              <div>
                <div class="flex items-center justify-between gap-2">
                  <h3 class="text-base font-semibold text-gray-900">{{ plan.name }}</h3>
                  <span
                    v-if="plan.id === subscription.plan.id"
                    class="rounded-full bg-[var(--primary-tint)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--primary-dark)]"
                  >
                    Current
                  </span>
                </div>
                <p class="mt-2 text-2xl font-semibold text-gray-900">
                  {{ formatPhp(plan.price_php) }}
                  <span class="text-xs font-normal text-gray-500">/ mo</span>
                </p>
                <p class="mt-2 text-xs text-gray-600">{{ plan.description }}</p>
                <ul class="mt-4 space-y-1.5 text-xs text-gray-700">
                  <li>Up to <strong>{{ plan.max_classrooms }}</strong> classrooms</li>
                  <li>Up to <strong>{{ plan.max_cameras }}</strong> cameras</li>
                  <li>Up to <strong>{{ plan.max_teachers }}</strong> active teachers</li>
                </ul>
              </div>

              <div v-if="Number(plan.price_php) > 0" class="mt-5 space-y-2">
                <button
                  type="button"
                  class="btn-primary w-full justify-center"
                  :disabled="busy || !stripe.configured"
                  @click="startOnlineCheckout(plan)"
                >
                  {{ stripe.configured ? 'Pay Online (Card · Stripe)' : 'Online Checkout (Setup Pending)' }}
                </button>
                <button
                  type="button"
                  class="btn-secondary w-full justify-center"
                  :disabled="busy"
                  @click="openInvoiceDialog(plan)"
                >
                  Request Institutional Invoice
                </button>
              </div>
              <p v-else class="mt-5 text-xs text-gray-500">
                Default onboarding tier for initial classroom evaluation.
              </p>
            </article>
          </div>
          <p class="pt-1 text-xs text-gray-500">
            Monthly plans run on 30-day prepaid cycles with a 5-day grace period and read-only report retention.
            Review the <RouterLink to="/terms" class="font-semibold text-[var(--primary-dark)] hover:underline">Terms of Service &amp; Refund Policy</RouterLink>
            and <RouterLink to="/privacy" class="font-semibold text-[var(--primary-dark)] hover:underline">Privacy Policy</RouterLink> before checkout.
          </p>
        </section>

        <section class="platform-data-panel page-card overflow-hidden" aria-label="Invoices and payment history">
          <div class="flex flex-col gap-3 border-b border-[var(--border)] p-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 class="text-lg font-semibold text-gray-900">Invoices &amp; Payment History</h2>
              <p class="mt-1 text-xs text-gray-500">Every online checkout and institutional invoice request for your organization.</p>
            </div>
            <div class="flex flex-wrap items-center gap-2 text-xs">
              <span class="rounded-full bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-700">
                {{ paymentCounts.paid }} Paid
              </span>
              <span v-if="paymentCounts.pending" class="rounded-full bg-amber-50 px-2.5 py-1 font-semibold text-amber-700">
                {{ paymentCounts.pending }} Pending
              </span>
              <span class="rounded-full bg-gray-100 px-2.5 py-1 font-semibold text-gray-700">
                {{ paymentCounts.total }} Total
              </span>
              <button
                v-if="hasActivePaymentFilters"
                type="button"
                class="btn-secondary min-h-9 px-3 py-1 text-xs"
                @click="resetPaymentFilters"
              >
                Clear filters
              </button>
            </div>
          </div>

          <div class="platform-filter-panel platform-admin-filters" role="group" aria-label="Invoice filters">
            <label class="platform-filter-field">
              <span>Search</span>
              <span class="platform-search-field">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
                  <circle cx="11" cy="11" r="7" />
                  <path d="m16 16 4 4" />
                </svg>
                <input
                  v-model="paymentSearch"
                  type="search"
                  placeholder="Invoice #, reference, or plan…"
                />
              </span>
            </label>
            <label class="platform-filter-field">
              <span>Status</span>
              <select v-model="paymentStatusFilter">
                <option value="all">All statuses</option>
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
                <option value="failed">Failed</option>
                <option value="void_cancelled">Void / Cancelled</option>
              </select>
            </label>
            <label class="platform-filter-field">
              <span>Method</span>
              <select v-model="paymentMethodFilter">
                <option value="all">All methods</option>
                <option value="stripe">Stripe Online / Card</option>
                <option value="institutional">Institutional Invoice / Grant</option>
              </select>
            </label>
          </div>

          <div v-if="!payments.length" class="p-10 text-center text-sm text-gray-500">
            No invoices or payments recorded yet.
          </div>
          <div v-else-if="!filteredPayments.length" class="p-10 text-center text-sm text-gray-500">
            No invoices match your current filters.
          </div>
          <template v-else>
            <div class="responsive-data-scroll overflow-x-auto">
              <table class="app-data-table responsive-data-table w-full text-left text-sm">
                <thead>
                  <tr>
                    <th class="px-5 py-3">Invoice</th>
                    <th class="px-5 py-3">Plan</th>
                    <th class="px-5 py-3">Amount</th>
                    <th class="px-5 py-3">Method</th>
                    <th class="px-5 py-3">Status</th>
                    <th class="px-5 py-3">Period / Created</th>
                    <th class="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="record in pagedPayments" :key="record.id">
                    <td data-label="Invoice" data-primary class="px-5 py-4 font-mono text-xs font-semibold text-gray-900">
                      {{ record.invoice_number }}
                      <div v-if="record.reference_number && record.reference_number !== record.invoice_number" class="mt-0.5 font-sans font-normal text-gray-500">
                        Ref: {{ record.reference_number }}
                      </div>
                    </td>
                    <td data-label="Plan" class="px-5 py-4 text-gray-800">{{ record.plan_name }}</td>
                    <td data-label="Amount" class="px-5 py-4 font-semibold text-gray-900">{{ formatPhp(record.amount_php) }}</td>
                    <td data-label="Method" class="px-5 py-4 text-gray-600">{{ record.method_label }}</td>
                    <td data-label="Status" class="px-5 py-4">
                      <span :class="paymentStatusMeta(record.status).badgeClass" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">
                        {{ record.status_label }}
                      </span>
                    </td>
                    <td data-label="Period / Created" class="px-5 py-4 text-xs text-gray-600">
                      <span v-if="record.period_start && record.period_end">
                        {{ formatBillingDate(record.period_start) }} – {{ formatBillingDate(record.period_end) }}
                      </span>
                      <span v-else>Created {{ formatBillingDate(record.created_at) }}</span>
                    </td>
                    <td data-label="Actions" data-actions class="px-5 py-4">
                      <div class="flex flex-wrap justify-end gap-2">
                        <template v-if="record.status === 'pending' && record.provider_session_id">
                          <a
                            v-if="record.checkout_url"
                            :href="record.checkout_url"
                            class="btn-secondary min-h-11 px-3 py-1.5 text-xs"
                          >
                            Resume
                          </a>
                          <button
                            type="button"
                            class="btn-secondary min-h-11 px-3 py-1.5 text-xs"
                            :disabled="busy"
                            @click="verifyInvoice(record)"
                          >
                            Verify
                          </button>
                        </template>
                        <button
                          type="button"
                          class="btn-secondary min-h-11 px-3 py-1.5 text-xs"
                          @click="openPaymentDetails(record)"
                        >
                          {{ record.status === 'paid' ? 'View Receipt' : 'Details' }}
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <PaginationControls
              class="platform-pagination"
              :page="paymentPage"
              :count="filteredPayments.length"
              :page-size="paymentPageSize"
              :disabled="loading"
              @change="(nextPage) => { paymentPage = nextPage }"
            />
          </template>
        </section>
      </template>
    </div>

    <AppDialog
      :open="Boolean(selectedPayment)"
      labelledby="payment-detail-title"
      panel-class="max-w-lg"
      @close="closePaymentDetails"
    >
      <div v-if="selectedPayment">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <div>
            <h2 id="payment-detail-title" class="text-lg font-semibold text-gray-900">
              {{ selectedPayment.status === 'paid' ? 'Payment Receipt' : 'Invoice Details' }}
            </h2>
            <p class="mt-0.5 font-mono text-xs text-gray-500">{{ selectedPayment.invoice_number }}</p>
          </div>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closePaymentDetails">✕</button>
        </div>

        <dl class="grid gap-3 p-6 text-sm sm:grid-cols-2">
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Status</dt>
            <dd class="mt-1">
              <span :class="paymentStatusMeta(selectedPayment.status).badgeClass" class="inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold">
                {{ selectedPayment.status_label }}
              </span>
            </dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Amount</dt>
            <dd class="mt-1 font-semibold text-gray-900">{{ formatPhp(selectedPayment.amount_php) }} {{ selectedPayment.currency }}</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Organization</dt>
            <dd class="mt-1 text-gray-800">{{ selectedPayment.organization_name }} ({{ selectedPayment.organization_code }})</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Plan</dt>
            <dd class="mt-1 text-gray-800">{{ selectedPayment.plan_name }} (Monthly)</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Payment Method</dt>
            <dd class="mt-1 text-gray-800">{{ selectedPayment.method_label }}</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Reference</dt>
            <dd class="mt-1 font-mono text-xs text-gray-700">{{ selectedPayment.reference_number || '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Created</dt>
            <dd class="mt-1 text-gray-700">{{ formatDateTime(selectedPayment.created_at) }}</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">{{ selectedPayment.paid_at ? 'Paid At' : 'Approved By' }}</dt>
            <dd class="mt-1 text-gray-700">{{ selectedPayment.paid_at ? formatDateTime(selectedPayment.paid_at) : (selectedPayment.approved_by_name || '—') }}</dd>
          </div>
          <div v-if="selectedPayment.period_start && selectedPayment.period_end" class="sm:col-span-2">
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Covered Billing Cycle</dt>
            <dd class="mt-1 text-gray-800">
              {{ formatBillingDate(selectedPayment.period_start) }} – {{ formatBillingDate(selectedPayment.period_end) }}
            </dd>
          </div>
          <div v-if="selectedPayment.notes" class="sm:col-span-2">
            <dt class="text-xs font-semibold uppercase tracking-wider text-gray-500">Notes</dt>
            <dd class="mt-1 rounded-xl border border-gray-200 bg-gray-50 p-3 text-xs text-gray-700">{{ selectedPayment.notes }}</dd>
          </div>
        </dl>

        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button
            v-if="selectedPayment.status === 'paid'"
            type="button"
            class="btn-secondary"
            @click="printReceipt"
          >
            Print Receipt
          </button>
          <button type="button" class="btn-primary" @click="closePaymentDetails">Close</button>
        </div>
      </div>
    </AppDialog>

    <AppDialog
      :open="invoiceModalOpen"
      labelledby="org-invoice-title"
      panel-class="max-w-lg"
      :busy="busy"
      @close="closeInvoiceDialog"
    >
      <form @submit.prevent="submitInvoice">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <h2 id="org-invoice-title" class="text-lg font-semibold text-gray-900">
            Request Institutional Invoice
          </h2>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closeInvoiceDialog">✕</button>
        </div>
        <div class="space-y-4 p-6">
          <div v-if="invoiceError" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ invoiceError }}</div>
          <div v-if="invoicePlan" class="rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm">
            <p class="font-semibold text-gray-900">{{ invoicePlan.name }} — {{ formatPhp(invoicePlan.price_php) }} / month</p>
            <p class="mt-1 text-xs text-gray-600">
              Up to {{ invoicePlan.max_classrooms }} classrooms, {{ invoicePlan.max_cameras }} cameras, and {{ invoicePlan.max_teachers }} active teachers.
            </p>
          </div>
          <label class="block text-sm font-semibold text-gray-700">
            Bank transfer / PO reference (optional)
            <input
              v-model.trim="invoiceForm.reference_number"
              maxlength="100"
              placeholder="e.g. PO-2026-0412 or bank reference"
              class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal outline-none focus:border-indigo-500"
            />
          </label>
          <label class="block text-sm font-semibold text-gray-700">
            Notes for System Administrator (optional)
            <textarea
              v-model.trim="invoiceForm.notes"
              rows="3"
              maxlength="500"
              placeholder="Include payment date, school finance contact, or billing instructions."
              class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm font-normal outline-none focus:border-indigo-500"
            ></textarea>
          </label>
        </div>
        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="busy" @click="closeInvoiceDialog">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="busy">{{ busy ? 'Submitting…' : 'Submit Invoice Request' }}</button>
        </div>
      </form>
    </AppDialog>
  </AppLayout>
</template>
