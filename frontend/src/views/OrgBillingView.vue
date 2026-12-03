<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppDialog from '../components/AppDialog.vue'
import AppLayout from '../layouts/AppLayout.vue'
import {
  createPayMongoCheckout,
  fetchOrgBilling,
  formatBillingDate,
  formatPhp,
  paymentStatusMeta,
  requestInstitutionalInvoice,
  subscriptionStatusMeta,
  verifyPayMongoCheckout,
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
const paymongo = ref({ configured: false, mode: 'unconfigured', methods: [] })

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

async function loadBilling() {
  loading.value = true
  pageError.value = ''
  try {
    const data = await fetchOrgBilling()
    subscription.value = data.subscription
    plans.value = data.plans || []
    payments.value = data.payments || []
    paymongo.value = data.paymongo || { configured: false, mode: 'unconfigured', methods: [] }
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
      const result = await verifyPayMongoCheckout(invoiceNumber)
      if (result.paid) {
        notice.value = `Payment ${invoiceNumber} confirmed. Your monthly subscription is now active.`
      } else {
        notice.value = `Payment ${invoiceNumber} is still being confirmed by PayMongo. Refresh shortly or verify again below.`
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
    const data = await createPayMongoCheckout(plan.id)
    if (data.checkout_url) {
      window.location.assign(data.checkout_url)
      return
    }
    await loadBilling()
  } catch (error) {
    pageError.value = error.message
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
    const result = await verifyPayMongoCheckout(record.invoice_number)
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
        <img src="/illustrations/organizations.png" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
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
        <section class="grid gap-4 md:grid-cols-4" aria-label="Current subscription overview">
          <div class="stat-card page-card p-5 md:col-span-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">Current Monthly Plan</p>
              <span :class="statusBadge.badgeClass" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">
                {{ subscription.status_label }}
              </span>
            </div>
            <p class="mt-2 text-2xl font-semibold text-gray-900">{{ subscription.plan.name }}</p>
            <p class="mt-1 text-sm text-gray-600">
              {{ formatPhp(subscription.plan.price_php) }} / {{ subscription.plan.duration_days }} days
              · {{ subscription.organization_name }} ({{ subscription.organization_code }})
            </p>
            <p class="mt-3 text-xs text-gray-500">
              Current cycle: {{ formatBillingDate(subscription.current_period_start) }} – {{ formatBillingDate(subscription.current_period_end) }}
              <span v-if="subscription.days_remaining >= 0"> · {{ subscription.days_remaining }} day(s) remaining</span>
            </p>
          </div>

          <div
            v-for="item in usageItems"
            :key="item.key"
            class="stat-card page-card p-5"
          >
            <p class="text-xs font-semibold uppercase tracking-wider text-gray-500">{{ item.label }}</p>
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
              :class="paymongo.configured ? 'bg-indigo-50 text-indigo-700' : 'bg-gray-100 text-gray-600'"
            >
              {{ paymongo.configured ? `PayMongo ${paymongo.mode === 'live' ? 'Live' : 'Sandbox'} ready` : 'Institutional Invoice mode' }}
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
                  :disabled="busy || !paymongo.configured"
                  @click="startOnlineCheckout(plan)"
                >
                  {{ paymongo.configured ? 'Pay Online (GCash / Card)' : 'Online Checkout (Setup Pending)' }}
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
        </section>

        <section class="page-card overflow-hidden" aria-label="Invoices and payment history">
          <div class="border-b border-gray-200 p-5">
            <h2 class="text-lg font-semibold text-gray-900">Invoices &amp; Payment History</h2>
            <p class="mt-1 text-xs text-gray-500">Every online checkout and institutional invoice request for your organization.</p>
          </div>

          <div v-if="!payments.length" class="p-10 text-center text-sm text-gray-500">
            No invoices or payments recorded yet.
          </div>
          <div v-else class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table w-full text-left text-sm">
              <thead>
                <tr>
                  <th class="px-5 py-3">Invoice</th>
                  <th class="px-5 py-3">Plan</th>
                  <th class="px-5 py-3">Amount</th>
                  <th class="px-5 py-3">Method</th>
                  <th class="px-5 py-3">Status</th>
                  <th class="px-5 py-3">Period / Paid</th>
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
                  <td data-label="Plan" class="px-5 py-4 text-gray-800">{{ record.plan_name }}</td>
                  <td data-label="Amount" class="px-5 py-4 font-semibold text-gray-900">{{ formatPhp(record.amount_php) }}</td>
                  <td data-label="Method" class="px-5 py-4 text-gray-600">{{ record.method_label }}</td>
                  <td data-label="Status" class="px-5 py-4">
                    <span :class="paymentStatusMeta(record.status).badgeClass" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">
                      {{ record.status_label }}
                    </span>
                  </td>
                  <td data-label="Period / Paid" class="px-5 py-4 text-xs text-gray-600">
                    <span v-if="record.period_start && record.period_end">
                      {{ formatBillingDate(record.period_start) }} – {{ formatBillingDate(record.period_end) }}
                    </span>
                    <span v-else>Created {{ formatBillingDate(record.created_at) }}</span>
                  </td>
                  <td data-label="Actions" data-actions class="px-5 py-4 text-right">
                    <div v-if="record.status === 'pending' && record.provider_session_id" class="flex flex-wrap justify-end gap-2">
                      <a
                        v-if="record.checkout_url"
                        :href="record.checkout_url"
                        class="btn-secondary min-h-11 px-3 py-1.5 text-xs"
                      >
                        Resume Checkout
                      </a>
                      <button
                        type="button"
                        class="btn-secondary min-h-11 px-3 py-1.5 text-xs"
                        :disabled="busy"
                        @click="verifyInvoice(record)"
                      >
                        Verify Status
                      </button>
                    </div>
                    <span v-else class="text-xs text-gray-400">—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
    </div>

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
