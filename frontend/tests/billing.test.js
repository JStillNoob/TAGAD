import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  formatPhp,
  paymentStatusMeta,
  subscriptionStatusMeta,
} from '../src/billing.js'

const routerSource = await readFile(new URL('../src/router/index.js', import.meta.url), 'utf8')
const layoutSource = await readFile(new URL('../src/layouts/AppLayout.vue', import.meta.url), 'utf8')
const orgBillingSource = await readFile(new URL('../src/views/OrgBillingView.vue', import.meta.url), 'utf8')
const platformBillingSource = await readFile(new URL('../src/views/PlatformBillingView.vue', import.meta.url), 'utf8')
const dashboardSource = await readFile(new URL('../src/views/DashboardView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('billing formatting helpers render PHP currency and status metadata cleanly', () => {
  assert.equal(formatPhp('2499.00'), '₱2,499.00')
  assert.equal(formatPhp(0), '₱0.00')
  assert.equal(subscriptionStatusMeta('active').label, 'Active')
  assert.equal(subscriptionStatusMeta('past_due').label, 'Past Due')
  assert.equal(subscriptionStatusMeta('suspended').label, 'Suspended')
  assert.equal(paymentStatusMeta('paid').label, 'Paid')
  assert.equal(paymentStatusMeta('pending').label, 'Pending')
})

test('billing routes and sidebar navigation enforce role separation', () => {
  assert.match(routerSource, /path: '\/plans'[\s\S]*roles: \['system_admin'\]/)
  assert.match(routerSource, /path: '\/billing'[\s\S]*roles: \['org_admin'\]/)
  assert.match(layoutSource, /v-if="isSystemAdmin"[\s\S]*to="\/plans"/)
  assert.match(layoutSource, /v-if="isOrgAdmin"[\s\S]*to="\/billing"/)
})

test('billing views follow the TAGAD UI style guide contract', () => {
  for (const source of [orgBillingSource, platformBillingSource]) {
    assert.match(source, /<h1/)
    assert.match(source, /app-page-hero/)
    assert.match(source, /app-data-table responsive-data-table/)
    assert.match(source, /data-label=/)
    assert.doesNotMatch(source, /linear-gradient|radial-gradient|bg-gradient-/)
  }
})

test('Super Admin Plans & Subscriptions and Dashboard expose clean contextual actions and billing visibility', () => {
  assert.match(platformBillingSource, /platform-hero-actions/)
  assert.match(platformBillingSource, /Review Pending Invoices/)
  assert.match(platformBillingSource, /Record Offline Payment/)
  assert.match(platformBillingSource, /classes-section-switcher/)
  assert.match(platformBillingSource, /Payment Details/)
  assert.match(platformBillingSource, /paymentMethod/)
  assert.match(dashboardSource, /Needs attention/)
  assert.match(dashboardSource, /Plans &amp; Subscriptions/)
  assert.match(dashboardSource, /Pending Invoices/)
  assert.match(dashboardSource, /Collected This Month/)
  assert.doesNotMatch(dashboardSource, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(mainCssSource, /\.platform-hero-actions\b/)
  assert.match(mainCssSource, /\.platform-attention-bar\b/)
})

test('OrgBillingView exposes customizable Enterprise tier and custom quote modal', () => {
  assert.match(orgBillingSource, /Enterprise/)
  assert.match(orgBillingSource, /Customizable/)
  assert.match(orgBillingSource, /Custom pricing/)
  assert.match(orgBillingSource, /Request Custom Quote/)
  assert.match(orgBillingSource, /Request Enterprise Custom Plan/)
  assert.match(orgBillingSource, /Copy Inquiry/)
  assert.match(orgBillingSource, /Email Sales/)
  assert.doesNotMatch(orgBillingSource, /Evaluation tier/)
})

test('router forces unpaid org admins to Billing & Plan while AppLayout notifies during grace period', () => {
  assert.match(routerSource, /function subscriptionLockRedirect/)
  assert.match(routerSource, /user\.subscription_locked/)
  assert.match(routerSource, /return \{ path: '\/billing' \}/)
  assert.match(layoutSource, /subscriptionLocked/)
  assert.match(layoutSource, /inGracePeriod/)
  assert.match(layoutSource, /Subscription payment required/)
  assert.match(layoutSource, /Subscription grace period active/)
  assert.match(layoutSource, /Renew in Billing &amp; Plan/)
  assert.match(orgBillingSource, /fetchCurrentUser\(\{ force: true \}\)/)
})

test('OrgBillingView requires reading and accepting Terms & Privacy Policy before Stripe checkout or invoice', () => {
  assert.match(orgBillingSource, /@click="openCheckoutTermsDialog\(plan\)"/)
  assert.match(orgBillingSource, /Review Terms of Service &amp; Privacy Policy/)
  assert.match(orgBillingSource, /Part 1 — Terms of Service &amp; Billing Policy/)
  assert.match(orgBillingSource, /Part 2 — Privacy Policy \(RA 10173\)/)
  assert.match(orgBillingSource, /@scroll="handleCheckoutTermsScroll"/)
  assert.match(orgBillingSource, /:disabled="!hasReadCheckoutPolicies \|\| busy"/)
  assert.match(orgBillingSource, /:disabled="busy \|\| !hasReadCheckoutPolicies \|\| !acceptedCheckoutTerms"/)
  assert.match(orgBillingSource, /Agree & Proceed to Stripe/)
  assert.match(orgBillingSource, /id="invoice-terms-consent"/)
  assert.match(orgBillingSource, /accepted_terms: true/)
})
