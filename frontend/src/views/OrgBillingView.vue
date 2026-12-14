<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppDialog from '../components/AppDialog.vue'
import PaginationControls from '../components/PaginationControls.vue'
import AppLayout from '../layouts/AppLayout.vue'
import { currentUser, fetchCurrentUser } from '../auth'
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
const activeTab = ref('plans')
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
const checkoutTermsOpen = ref(false)
const checkoutPlan = ref(null)
const checkoutTermsError = ref('')
const hasReadCheckoutPolicies = ref(false)
const acceptedCheckoutTerms = ref(false)
const checkoutTermsScrollRef = ref(null)
const invoiceModalOpen = ref(false)
const invoicePlan = ref(null)
const invoiceForm = reactive({
  reference_number: '',
  notes: '',
  accepted_terms: false,
})
const invoiceError = ref('')
const enterpriseModalOpen = ref(false)
const enterpriseCopied = ref(false)
const enterpriseForm = reactive({
  classrooms: 40,
  cameras: 120,
  teachers: 200,
  notes: '',
})

const enterpriseInquiryText = computed(() => {
  const orgName = subscription.value?.organization_name || 'Our Institution'
  const orgCode = subscription.value?.organization_code ? ` (${subscription.value.organization_code})` : ''
  const notesLine = enterpriseForm.notes.trim() ? `\nAdditional requirements: ${enterpriseForm.notes.trim()}` : ''
  return (
    `Hello TAGAD Team,\n\n`
    + `We would like to request a custom Enterprise subscription quote for ${orgName}${orgCode}.\n\n`
    + `Estimated requirements:\n`
    + `- Classrooms: ${enterpriseForm.classrooms || 'Custom'}\n`
    + `- Cameras: ${enterpriseForm.cameras || 'Custom'}\n`
    + `- Active Teachers: ${enterpriseForm.teachers || 'Custom'}`
    + `${notesLine}\n\n`
    + `Please share custom monthly pricing and onboarding details.`
  )
})

const enterpriseMailtoHref = computed(() => {
  const orgName = subscription.value?.organization_name || 'Institution'
  const subject = encodeURIComponent(`TAGAD Enterprise Plan Inquiry — ${orgName}`)
  const body = encodeURIComponent(enterpriseInquiryText.value)
  return `mailto:sales@tagad.edu.ph?subject=${subject}&body=${body}`
})

function openEnterpriseDialog() {
  enterpriseCopied.value = false
  enterpriseModalOpen.value = true
}

function closeEnterpriseDialog() {
  enterpriseModalOpen.value = false
}

async function copyEnterpriseInquiry() {
  if (!navigator?.clipboard) return
  try {
    await navigator.clipboard.writeText(enterpriseInquiryText.value)
    enterpriseCopied.value = true
  } catch {
    enterpriseCopied.value = false
  }
}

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
    if (
      (currentUser.value?.subscription_locked || currentUser.value?.in_grace_period)
      && data.subscription?.status
      && !['suspended', 'past_due'].includes(data.subscription.status)
    ) {
      await fetchCurrentUser({ force: true })
    }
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

function handleCheckoutTermsScroll() {
  const el = checkoutTermsScrollRef.value
  if (!el) return
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 16) {
    hasReadCheckoutPolicies.value = true
  }
}

async function openCheckoutTermsDialog(plan) {
  if (busy.value) return
  checkoutPlan.value = plan
  checkoutTermsError.value = ''
  hasReadCheckoutPolicies.value = false
  acceptedCheckoutTerms.value = false
  checkoutTermsOpen.value = true
  await nextTick()
  const el = checkoutTermsScrollRef.value
  if (el) {
    el.scrollTop = 0
    if (el.scrollHeight <= el.clientHeight + 16) {
      hasReadCheckoutPolicies.value = true
    }
  }
}

function closeCheckoutTermsDialog() {
  if (busy.value) return
  checkoutTermsOpen.value = false
  checkoutPlan.value = null
  checkoutTermsError.value = ''
}

async function confirmOnlineCheckout() {
  if (!checkoutPlan.value || busy.value) return
  if (!hasReadCheckoutPolicies.value) {
    checkoutTermsError.value = 'Please scroll to the bottom to read both the Terms of Service and Privacy Policy first.'
    return
  }
  if (!acceptedCheckoutTerms.value) {
    checkoutTermsError.value = 'Please check the box confirming you agree to the Terms of Service and Privacy Policy.'
    return
  }
  busy.value = true
  checkoutTermsError.value = ''
  pageError.value = ''
  notice.value = ''
  try {
    const data = await createStripeCheckout(checkoutPlan.value.id, { acceptedTerms: true })
    if (data.checkout_url) {
      window.location.assign(data.checkout_url)
      return
    }
    checkoutTermsOpen.value = false
    checkoutPlan.value = null
    await loadBilling()
  } catch (error) {
    checkoutTermsError.value = error.message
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
  invoiceForm.accepted_terms = false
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
  if (!invoiceForm.accepted_terms) {
    invoiceError.value = 'Please agree to the Terms of Service and Privacy Policy before submitting an invoice request.'
    return
  }
  busy.value = true
  invoiceError.value = ''
  pageError.value = ''
  notice.value = ''
  try {
    const data = await requestInstitutionalInvoice({
      plan_id: invoicePlan.value.id,
      reference_number: invoiceForm.reference_number.trim(),
      notes: invoiceForm.notes.trim(),
      accepted_terms: true,
    })
    notice.value = `Invoice ${data.payment.invoice_number} submitted for ${invoicePlan.value.name}. Your plan updates automatically once a System Administrator approves payment.`
    invoiceModalOpen.value = false
    invoicePlan.value = null
    activeTab.value = 'invoices'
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

      <div v-if="pageError" class="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
        <span>{{ pageError }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageError = ''">Dismiss</button>
      </div>
      <div v-if="notice" class="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status" aria-live="polite">
        <span>{{ notice }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="notice = ''">Dismiss</button>
      </div>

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
        <section class="page-card grid gap-6 p-6 lg:grid-cols-5" aria-label="Current subscription overview">
          <div class="lg:col-span-2 flex flex-col justify-between">
            <div>
              <div class="flex flex-wrap items-center justify-between gap-2">
                <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">Current Monthly Plan</p>
                <span :class="statusBadge.badgeClass" class="inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold">
                  {{ subscription.status_label }}
                </span>
              </div>
              <h2 class="mt-2 text-2xl font-semibold text-gray-900">{{ subscription.plan.name }}</h2>
              <p class="mt-1 text-sm text-gray-600">
                {{ formatPhp(subscription.plan.price_php) }} / {{ subscription.plan.duration_days }} days
                · {{ subscription.organization_name }} ({{ subscription.organization_code }})
              </p>
            </div>
            <p class="mt-4 text-xs text-gray-500">
              Current cycle: {{ formatBillingDate(subscription.current_period_start) }} – {{ formatBillingDate(subscription.current_period_end) }}
              <template v-if="subscription.days_remaining >= 0"> · {{ subscription.days_remaining }} day(s) remaining</template>
              <template v-else> · {{ Math.abs(subscription.days_remaining) }} day(s) overdue</template>
            </p>
          </div>

          <div class="lg:col-span-3 grid gap-5 border-t border-gray-200 pt-5 sm:grid-cols-3 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
            <div
              v-for="item in usageItems"
              :key="item.key"
              class="flex flex-col justify-between"
            >
              <div class="flex items-center justify-between gap-2">
                <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">{{ item.label }}</p>
                <span class="text-xs font-semibold tabular-nums text-gray-500">{{ item.percent }}%</span>
              </div>
              <p class="mt-2 text-2xl font-semibold tabular-nums text-gray-900">
                {{ item.used }} <span class="text-sm font-normal text-gray-400">/ {{ item.limit }}</span>
              </p>
              <div
                class="mt-3 h-2 w-full overflow-hidden rounded-full bg-gray-200"
                role="progressbar"
                :aria-valuenow="item.percent"
                aria-valuemin="0"
                aria-valuemax="100"
                :aria-label="`${item.label}: ${item.used} of ${item.limit} used`"
              >
                <div
                  class="h-full rounded-full transition-all"
                  :class="item.at_limit ? 'bg-red-500' : item.percent >= 80 ? 'bg-[var(--warning-border)]' : 'bg-[var(--primary)]'"
                  :style="{ width: `${item.percent}%` }"
                ></div>
              </div>
              <p class="mt-2 text-xs" :class="item.at_limit ? 'text-red-700 font-semibold' : item.percent >= 80 ? 'text-amber-700 font-semibold' : 'text-gray-500'">
                {{ item.at_limit ? 'Plan limit reached' : `${item.limit - item.used} remaining` }}
              </p>
            </div>
          </div>
        </section>

        <section class="platform-data-panel page-card overflow-hidden" aria-label="Monthly plans and payment history">
          <div class="classes-section-switcher border-b border-gray-200 px-4 py-3">
            <div class="classes-section-tabs" role="tablist" aria-label="Billing sections">
              <button
                type="button"
                role="tab"
                :aria-selected="activeTab === 'plans'"
                :class="{ active: activeTab === 'plans' }"
                @click="activeTab = 'plans'"
              >
                Monthly Plans
                <span>{{ plans.length + 1 }}</span>
              </button>
              <button
                type="button"
                role="tab"
                :aria-selected="activeTab === 'invoices'"
                :class="{ active: activeTab === 'invoices' }"
                @click="activeTab = 'invoices'"
              >
                Invoices &amp; Payments
                <span>{{ paymentCounts.total }}</span>
              </button>
            </div>
            <span
              class="inline-flex items-center self-center rounded-full px-3 py-1 text-xs font-semibold"
              :class="stripe.configured ? 'bg-indigo-50 text-indigo-700' : 'bg-[var(--primary-tint)] text-[var(--primary-dark)]'"
            >
              {{ stripe.configured ? `Stripe ${stripe.mode === 'live' ? 'Live' : 'Sandbox'} ready` : 'Institutional Invoice mode' }}
            </span>
          </div>

          <div v-if="activeTab === 'plans'" role="tabpanel" aria-label="Monthly subscription plans">
            <div class="border-b border-gray-200 px-6 py-4 space-y-1.5">
              <p class="text-xs font-semibold text-gray-800">
                Software-only subscription — monthly prices cover TAGAD platform access, analytics, and reports only. Physical hardware (edge server, classroom cameras, mounts, and cabling) is provided separately by your institution.
              </p>
              <p class="text-xs text-gray-500">
                Renew early to add 30 days to your current cycle, or upgrade anytime for higher classroom, camera, and teacher limits.
              </p>
            </div>

            <div class="responsive-data-scroll overflow-x-auto">
              <table class="app-data-table responsive-data-table w-full text-left text-sm">
                <thead>
                  <tr>
                    <th class="px-5 py-3">Plan</th>
                    <th class="px-5 py-3">Price</th>
                    <th class="px-5 py-3">Classrooms</th>
                    <th class="px-5 py-3">Cameras</th>
                    <th class="px-5 py-3">Teachers</th>
                    <th class="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="plan in plans" :key="plan.id">
                    <td data-label="Plan" data-primary class="px-5 py-4">
                      <div class="flex flex-wrap items-center gap-2">
                        <span class="font-semibold text-gray-900">{{ plan.name }}</span>
                        <span
                          v-if="plan.id === subscription.plan.id"
                          class="rounded-full bg-[var(--primary-tint)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--primary-dark)]"
                        >
                          Current
                        </span>
                      </div>
                      <p class="mt-0.5 text-xs text-gray-500">{{ plan.description }}</p>
                    </td>
                    <td data-label="Price" class="px-5 py-4 whitespace-nowrap font-semibold tabular-nums text-gray-900">
                      {{ formatPhp(plan.price_php) }}
                      <span class="text-xs font-normal text-gray-400">/ mo</span>
                    </td>
                    <td data-label="Classrooms" class="px-5 py-4 whitespace-nowrap tabular-nums text-gray-700">
                      Up to {{ plan.max_classrooms }}
                    </td>
                    <td data-label="Cameras" class="px-5 py-4 whitespace-nowrap tabular-nums text-gray-700">
                      Up to {{ plan.max_cameras }}
                    </td>
                    <td data-label="Teachers" class="px-5 py-4 whitespace-nowrap tabular-nums text-gray-700">
                      Up to {{ plan.max_teachers }}
                    </td>
                    <td data-label="Action" data-actions class="px-5 py-4 text-right">
                      <div v-if="Number(plan.price_php) > 0" class="platform-row-actions">
                        <button
                          v-if="stripe.configured"
                          type="button"
                          class="btn-primary min-h-10 px-4 py-2 text-xs"
                          :disabled="busy"
                          @click="openCheckoutTermsDialog(plan)"
                        >
                          Pay Online
                        </button>
                        <button
                          type="button"
                          :class="stripe.configured ? 'platform-action-button' : 'btn-primary min-h-10 px-4 py-2 text-xs'"
                          :disabled="busy"
                          @click="openInvoiceDialog(plan)"
                        >
                          Request Invoice
                        </button>
                      </div>
                      <span v-else class="text-xs text-gray-400">Custom agreement</span>
                    </td>
                  </tr>
                  <tr>
                    <td data-label="Plan" data-primary class="px-5 py-4">
                      <div class="flex flex-wrap items-center gap-2">
                        <span class="font-semibold text-gray-900">Enterprise</span>
                        <span class="rounded-full bg-[var(--primary-tint)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--primary-dark)]">
                          Customizable
                        </span>
                      </div>
                      <p class="mt-0.5 text-xs text-gray-500">
                        Tailored deployment for large schools and multi-campus universities with custom classroom, camera, and teacher limits.
                      </p>
                    </td>
                    <td data-label="Price" class="px-5 py-4 whitespace-nowrap font-semibold text-gray-900">
                      Custom pricing
                    </td>
                    <td data-label="Classrooms" class="px-5 py-4 whitespace-nowrap text-gray-700">
                      Custom
                    </td>
                    <td data-label="Cameras" class="px-5 py-4 whitespace-nowrap text-gray-700">
                      Custom
                    </td>
                    <td data-label="Teachers" class="px-5 py-4 whitespace-nowrap text-gray-700">
                      Custom
                    </td>
                    <td data-label="Action" data-actions class="px-5 py-4 text-right">
                      <div class="platform-row-actions">
                        <button
                          type="button"
                          class="platform-action-button"
                          @click="openEnterpriseDialog"
                        >
                          Request Custom Quote
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="border-t border-gray-200 px-6 py-5 space-y-4">
              <div class="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <h3 class="text-sm font-semibold text-gray-900">Recommended Classroom Hardware (Not Included in Monthly Plan)</h3>
                  <p class="mt-0.5 text-xs text-gray-500">
                    One-time estimated school hardware cost from the Edge AI server to classroom cameras. Teacher laptops are excluded (teachers only need any browser-capable laptop).
                  </p>
                </div>
                <span class="rounded-full bg-[var(--primary-tint)] px-3 py-1 text-xs font-semibold tabular-nums text-[var(--primary-dark)]">
                  Est. Total: ₱41,100 – ₱63,500 (one-time)
                </span>
              </div>

              <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div class="rounded-xl border border-gray-200 p-3.5">
                  <p class="text-xs font-semibold text-gray-900">Edge AI Server (1 unit)</p>
                  <p class="mt-1 text-sm font-semibold tabular-nums text-[var(--primary-dark)]">₱35,000 – ₱50,000</p>
                  <p class="mt-1 text-xs text-gray-500">Desktop/Mini-PC with Intel i5 or Ryzen 5, 16 GB RAM, 512 GB SSD, and NVIDIA CUDA GPU (RTX 3050 / 4060).</p>
                </div>
                <div class="rounded-xl border border-gray-200 p-3.5">
                  <p class="text-xs font-semibold text-gray-900">3× RTSP IP Cameras</p>
                  <p class="mt-1 text-sm font-semibold tabular-nums text-[var(--primary-dark)]">₱3,600 – ₱7,500</p>
                  <p class="mt-1 text-xs text-gray-500">1080p Front, Left, and Right classroom cameras (e.g., Tapo / Hikvision / Dahua, ~₱1,200–₱2,500 each).</p>
                </div>
                <div class="rounded-xl border border-gray-200 p-3.5">
                  <p class="text-xs font-semibold text-gray-900">Mounts &amp; Cabling</p>
                  <p class="mt-1 text-sm font-semibold tabular-nums text-[var(--primary-dark)]">₱1,000 – ₱2,500</p>
                  <p class="mt-1 text-xs text-gray-500">Wall/ceiling brackets (6–7 ft recommended height), power adapters, and Cat6 UTP cables per room.</p>
                </div>
                <div class="rounded-xl border border-gray-200 p-3.5">
                  <p class="text-xs font-semibold text-gray-900">Router / PoE Switch</p>
                  <p class="mt-1 text-sm font-semibold tabular-nums text-[var(--primary-dark)]">₱1,500 – ₱3,500</p>
                  <p class="mt-1 text-xs text-gray-500">Dedicated local gigabit router or PoE switch connecting classroom cameras to the Edge AI server.</p>
                </div>
              </div>

              <p class="text-xs text-[var(--text-subtle)]">
                Note: Estimates reflect typical Philippine market pricing for 1 classroom + 1 dedicated Edge AI server (no teacher laptop included). Adding another classroom to the same server only requires an extra 3-camera &amp; cabling kit (~₱6,100 – ₱13,500).
              </p>
            </div>

            <p class="border-t border-gray-200 px-6 py-4 text-xs text-gray-500">
              Monthly plans run on 30-day prepaid cycles with a 5-day grace period and read-only report retention.
              Review the <RouterLink to="/terms" class="font-semibold text-[var(--primary-dark)] hover:underline">Terms of Service &amp; Refund Policy</RouterLink>
              and <RouterLink to="/privacy" class="font-semibold text-[var(--primary-dark)] hover:underline">Privacy Policy</RouterLink> before checkout.
            </p>
          </div>

          <div v-else role="tabpanel" aria-label="Invoices and payment history">
            <div class="flex flex-col gap-3 border-b border-[var(--border)] px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
              <p class="text-xs text-gray-500">Every online checkout and institutional invoice request for your organization.</p>
              <div class="flex flex-wrap items-center gap-2 text-xs">
                <span class="rounded-full bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-700">
                  {{ paymentCounts.paid }} Paid
                </span>
                <span v-if="paymentCounts.pending" class="rounded-full bg-amber-50 px-2.5 py-1 font-semibold text-amber-700">
                  {{ paymentCounts.pending }} Pending
                </span>
                <button
                  v-if="hasActivePaymentFilters"
                  type="button"
                  class="platform-action-button"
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
                      <td data-label="Amount" class="px-5 py-4 font-semibold tabular-nums text-gray-900">{{ formatPhp(record.amount_php) }}</td>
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
                      <td data-label="Actions" data-actions class="px-5 py-4 text-right">
                        <div class="platform-row-actions">
                          <template v-if="record.status === 'pending' && record.provider_session_id">
                            <a
                              v-if="record.checkout_url"
                              :href="record.checkout_url"
                              class="platform-action-button"
                            >
                              Resume
                            </a>
                            <button
                              type="button"
                              class="platform-action-button"
                              :disabled="busy"
                              @click="verifyInvoice(record)"
                            >
                              Verify
                            </button>
                          </template>
                          <button
                            type="button"
                            class="platform-action-button"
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
          </div>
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
          <label for="invoice-terms-consent" class="flex items-start gap-2.5 text-xs text-gray-600 cursor-pointer">
            <input
              id="invoice-terms-consent"
              v-model="invoiceForm.accepted_terms"
              type="checkbox"
              class="mt-0.5 h-4 w-4 rounded border-gray-300 flex-shrink-0"
              @change="invoiceError = ''"
            />
            <span>
              I have read and agree to TAGAD’s
              <RouterLink to="/terms" target="_blank" rel="noopener noreferrer" class="font-semibold text-[var(--primary-dark)] hover:underline">Terms of Service &amp; Billing Policy</RouterLink>
              and
              <RouterLink to="/privacy" target="_blank" rel="noopener noreferrer" class="font-semibold text-[var(--primary-dark)] hover:underline">Privacy Policy (RA 10173)</RouterLink>.
            </span>
          </label>
        </div>
        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="busy" @click="closeInvoiceDialog">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="busy || !invoiceForm.accepted_terms">{{ busy ? 'Submitting…' : 'Submit Invoice Request' }}</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="checkoutTermsOpen"
      labelledby="org-checkout-terms-title"
      panel-class="max-w-2xl"
      :busy="busy"
      @close="closeCheckoutTermsDialog"
    >
      <form @submit.prevent="confirmOnlineCheckout">
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <div>
            <h2 id="org-checkout-terms-title" class="text-lg font-semibold text-gray-900">
              Review Terms of Service &amp; Privacy Policy
            </h2>
            <p class="mt-0.5 text-xs text-gray-500">
              Please read and accept both policies before proceeding to Stripe Checkout.
            </p>
          </div>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closeCheckoutTermsDialog">✕</button>
        </div>

        <div class="space-y-4 p-6">
          <div v-if="checkoutTermsError" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
            {{ checkoutTermsError }}
          </div>

          <div v-if="checkoutPlan" class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--primary-tint)]/40 px-4 py-3 text-xs">
            <div>
              <p class="font-semibold text-gray-900">
                Selected Plan: {{ checkoutPlan.name }} — {{ formatPhp(checkoutPlan.price_php) }} / month
              </p>
              <p class="mt-0.5 text-gray-600">
                Software-only subscription (up to {{ checkoutPlan.max_classrooms }} classrooms, {{ checkoutPlan.max_cameras }} cameras, {{ checkoutPlan.max_teachers }} active teachers). Physical hardware is excluded.
              </p>
            </div>
          </div>

          <div
            ref="checkoutTermsScrollRef"
            class="max-h-72 overflow-y-auto rounded-xl border border-gray-200 p-4 space-y-5 text-xs leading-relaxed text-gray-700"
            tabindex="0"
            aria-label="Terms of Service and Privacy Policy summary"
            @scroll="handleCheckoutTermsScroll"
          >
            <section class="space-y-2">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-sm font-semibold text-gray-900">Part 1 — Terms of Service &amp; Billing Policy</h3>
                <RouterLink
                  to="/terms"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="font-semibold text-[var(--primary-dark)] hover:underline"
                >
                  Open full Terms ↗
                </RouterLink>
              </div>
              <ul class="list-disc pl-5 space-y-1.5">
                <li><strong>Institutional authorization:</strong> By subscribing, you confirm you are authorized to represent your school or educational institution under the laws of the Republic of the Philippines.</li>
                <li><strong>Software-only pricing:</strong> Monthly fees cover TAGAD platform access, AI engagement analytics, and PDF/CSV reports only. Classroom IP cameras, PoE switches, cabling, and local Edge AI workstations are procured and maintained separately by your institution.</li>
                <li><strong>30-day prepaid billing &amp; quotas:</strong> Plans run on 30-day prepaid cycles with clear limits on active classrooms, cameras, and teachers. Renewing early adds 30 days to your current cycle end date; upgrading applies new quotas immediately.</li>
                <li><strong>5-day grace period &amp; suspension:</strong> Unpaid renewals enter a 5-day grace period with reminders before pausing new live sessions. Organizations retain read-only access to completed historical analytics and reports while suspended.</li>
                <li><strong>Cancellation &amp; refunds:</strong> No lock-in contracts. Completed monthly payments are non-refundable once active except for duplicate charges, verified billing errors, or confirmed platform outage (eligible claims within 14 calendar days).</li>
                <li><strong>Instructional support only:</strong> Engagement metrics are class-level teaching indicators—never student grades, attendance records, or disciplinary evidence.</li>
              </ul>
            </section>

            <hr class="border-gray-200" />

            <section class="space-y-2">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-sm font-semibold text-gray-900">Part 2 — Privacy Policy (RA 10173)</h3>
                <RouterLink
                  to="/privacy"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="font-semibold text-[var(--primary-dark)] hover:underline"
                >
                  Open full Privacy Policy ↗
                </RouterLink>
              </div>
              <ul class="list-disc pl-5 space-y-1.5">
                <li><strong>Hybrid Edge-Cloud RAM-only guarantee:</strong> Classroom RTSP video streams are processed strictly in volatile memory (RAM) on your school’s local Edge AI station. Raw video, classroom audio, face crops, and facial landmarks are never saved to disk or uploaded to the cloud.</li>
                <li><strong>No student identities or facial recognition:</strong> Students do not register accounts, and TAGAD never stores student names, IDs, or biometric templates. Only anonymized 3-second slide-level counts (Engaged, Attentive, Confused, Bored, Disengaged, and Unclassified) are sent to PostgreSQL.</li>
                <li><strong>RA 10173 PIC / PIP responsibilities:</strong> Your school acts as the Personal Information Controller (PIC) responsible for visible classroom privacy notices and institutional/guardian consent for minors; TAGAD operates as the Personal Information Processor (PIP).</li>
                <li><strong>Secure payment &amp; data retention:</strong> Online card details are entered directly on Stripe Checkout and never touch TAGAD servers. Default retention windows: 30 days for failed uploads, 180 days for anonymized engagement summaries and audit logs, and 365 days for generated reports.</li>
              </ul>
            </section>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span
              class="inline-flex items-center rounded-full px-3 py-1 font-semibold"
              :class="hasReadCheckoutPolicies ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'"
              role="status"
            >
              {{ hasReadCheckoutPolicies
                ? 'Policies reviewed — you may now check the box and continue'
                : 'Scroll to the bottom of the box above to finish reading both policies' }}
            </span>
          </div>

          <label
            for="checkout-terms-consent"
            class="flex items-start gap-2.5 text-xs"
            :class="hasReadCheckoutPolicies ? 'text-gray-700 cursor-pointer' : 'text-gray-400 cursor-not-allowed'"
          >
            <input
              id="checkout-terms-consent"
              v-model="acceptedCheckoutTerms"
              type="checkbox"
              :disabled="!hasReadCheckoutPolicies || busy"
              class="mt-0.5 h-4 w-4 rounded border-gray-300 flex-shrink-0"
              @change="checkoutTermsError = ''"
            />
            <span>
              I have read and agree to TAGAD’s <strong>Terms of Service &amp; Billing Policy</strong> and
              <strong>Privacy Policy (RA 10173)</strong>, and confirm I am authorized to subscribe on behalf of my organization.
            </span>
          </label>
        </div>

        <div class="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" :disabled="busy" @click="closeCheckoutTermsDialog">Cancel</button>
          <button
            type="submit"
            class="btn-primary"
            :disabled="busy || !hasReadCheckoutPolicies || !acceptedCheckoutTerms"
          >
            {{ busy ? 'Redirecting to Stripe…' : 'Agree & Proceed to Stripe' }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="enterpriseModalOpen"
      labelledby="org-enterprise-title"
      panel-class="max-w-lg"
      @close="closeEnterpriseDialog"
    >
      <div>
        <div class="flex items-center justify-between border-b border-gray-200 px-6 py-4">
          <h2 id="org-enterprise-title" class="text-lg font-semibold text-gray-900">
            Request Enterprise Custom Plan
          </h2>
          <button type="button" class="rounded-lg p-2 text-gray-400 hover:bg-gray-100" aria-label="Close" @click="closeEnterpriseDialog">✕</button>
        </div>
        <div class="space-y-4 p-6">
          <p class="text-xs text-gray-600">
            Tell us your school’s required capacity. Once approved, a TAGAD System Administrator will provision a custom Enterprise plan tailored to your exact quotas and billing terms.
          </p>
          <div class="grid gap-3 sm:grid-cols-3">
            <label class="block text-xs font-semibold text-gray-700">
              Classrooms
              <input
                v-model.number="enterpriseForm.classrooms"
                type="number"
                min="1"
                max="1000"
                class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2 text-sm font-normal outline-none focus:border-indigo-500"
              />
            </label>
            <label class="block text-xs font-semibold text-gray-700">
              Cameras
              <input
                v-model.number="enterpriseForm.cameras"
                type="number"
                min="1"
                max="3000"
                class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2 text-sm font-normal outline-none focus:border-indigo-500"
              />
            </label>
            <label class="block text-xs font-semibold text-gray-700">
              Active Teachers
              <input
                v-model.number="enterpriseForm.teachers"
                type="number"
                min="1"
                max="5000"
                class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2 text-sm font-normal outline-none focus:border-indigo-500"
              />
            </label>
          </div>
          <label class="block text-xs font-semibold text-gray-700">
            Additional deployment notes (optional)
            <textarea
              v-model.trim="enterpriseForm.notes"
              rows="3"
              maxlength="500"
              placeholder="e.g. Multi-building campus, dedicated edge servers, annual PO billing."
              class="mt-1.5 w-full rounded-xl border border-gray-300 px-3 py-2 text-sm font-normal outline-none focus:border-indigo-500"
            ></textarea>
          </label>
          <div class="rounded-xl border border-gray-200 bg-gray-50 p-3.5 text-xs text-gray-600">
            <p class="font-semibold text-gray-800">Direct contact: sales@tagad.edu.ph</p>
            <p class="mt-1">Software-only subscription; classroom cameras and edge hardware are provisioned separately.</p>
          </div>
        </div>
        <div class="flex flex-wrap justify-end gap-2.5 border-t border-gray-200 px-6 py-4">
          <button type="button" class="btn-secondary" @click="closeEnterpriseDialog">Close</button>
          <button type="button" class="btn-secondary" @click="copyEnterpriseInquiry">
            {{ enterpriseCopied ? 'Inquiry Copied' : 'Copy Inquiry' }}
          </button>
          <a :href="enterpriseMailtoHref" class="btn-primary">
            Email Sales
          </a>
        </div>
      </div>
    </AppDialog>
  </AppLayout>
</template>
