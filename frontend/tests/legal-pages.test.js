import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const routerSource = await readFile(new URL('../src/router/index.js', import.meta.url), 'utf8')
const shellSource = await readFile(new URL('../src/components/LegalPageShell.vue', import.meta.url), 'utf8')
const privacySource = await readFile(new URL('../src/views/PrivacyPolicyView.vue', import.meta.url), 'utf8')
const termsSource = await readFile(new URL('../src/views/TermsView.vue', import.meta.url), 'utf8')
const registerSource = await readFile(new URL('../src/views/RegisterView.vue', import.meta.url), 'utf8')
const loginSource = await readFile(new URL('../src/views/LoginView.vue', import.meta.url), 'utf8')
const billingSource = await readFile(new URL('../src/views/OrgBillingView.vue', import.meta.url), 'utf8')
const settingsSource = await readFile(new URL('../src/views/SettingsView.vue', import.meta.url), 'utf8')
const indexHtml = await readFile(new URL('../index.html', import.meta.url), 'utf8')
const robotsTxt = await readFile(new URL('../public/robots.txt', import.meta.url), 'utf8')

test('legal pages are registered as public routes accessible while signed out or signed in', () => {
  assert.match(routerSource, /path: '\/privacy'[\s\S]*public: true[\s\S]*allowAuthenticated: true/)
  assert.match(routerSource, /path: '\/terms'[\s\S]*public: true[\s\S]*allowAuthenticated: true/)
})

test('legal shell exposes semantic heading, theme toggle, and clean return navigation', () => {
  assert.match(shellSource, /<h1/)
  assert.match(shellSource, /ThemeToggle/)
  assert.match(shellSource, /to="\/privacy"/)
  assert.match(shellSource, /to="\/terms"/)
  assert.match(shellSource, /currentUser\.value \? '\/dashboard' : '\/'/)
  assert.doesNotMatch(shellSource, /linear-gradient|radial-gradient|bg-gradient-/)
})

test('privacy policy covers RA 10173, edge RAM video privacy, minor consent, cookies, and retention', () => {
  assert.match(privacySource, /Republic Act No\. 10173/)
  assert.match(privacySource, /volatile memory \(RAM\)/)
  assert.match(privacySource, /Student &amp; Minor Classroom Consent/)
  assert.match(privacySource, /Strictly Necessary Cookies/)
  assert.match(privacySource, /sessionid/)
  assert.match(privacySource, /csrftoken/)
  assert.match(privacySource, /30 days/)
  assert.match(privacySource, /180 days/)
  assert.match(privacySource, /365 days/)
  assert.match(privacySource, /app-data-table responsive-data-table/)
  assert.match(privacySource, /data-label=/)
  assert.doesNotMatch(privacySource, /linear-gradient|radial-gradient|bg-gradient-/)
})

test('terms of service covers monthly subscriptions, 5-day grace period, refunds, and contact', () => {
  assert.match(termsSource, /Monthly Subscriptions &amp; Quotas/)
  assert.match(termsSource, /5-day grace period/)
  assert.match(termsSource, /Cancellation &amp; Refund Policy/)
  assert.match(termsSource, /14 calendar days/)
  assert.match(termsSource, /read-only access to completed historical analytics/)
  assert.match(termsSource, /support@tagad\.edu\.ph/)
  assert.match(termsSource, /to="\/privacy"/)
  assert.doesNotMatch(termsSource, /linear-gradient|radial-gradient|bg-gradient-/)
})

test('registration enforces explicit terms and privacy consent before submitting', () => {
  assert.match(registerSource, /id="register-consent"/)
  assert.match(registerSource, /v-model="acceptedTerms"/)
  assert.match(registerSource, /if \(!acceptedTerms\.value\)/)
  assert.match(registerSource, /to="\/terms"/)
  assert.match(registerSource, /to="\/privacy"/)
  assert.match(registerSource, /register-consent-error/)
})

test('login, billing, and settings expose legal links and RA 10173 data deletion guidance', () => {
  for (const source of [loginSource, billingSource, settingsSource]) {
    assert.match(source, /to="\/privacy"/)
    assert.match(source, /to="\/terms"/)
  }
  assert.match(settingsSource, /Data Privacy &amp; Deletion \(RA 10173\)/)
  assert.match(settingsSource, /support@tagad\.edu\.ph/)
})

test('index.html exposes favicon, meta description, and Open Graph tags', () => {
  assert.match(indexHtml, /<link rel="icon" type="image\/png" href="\/tagad-favicon\.png" \/>/)
  assert.match(indexHtml, /name="description"/)
  assert.match(indexHtml, /property="og:title"/)
  assert.match(indexHtml, /property="og:description"/)
  assert.match(indexHtml, /property="og:image"/)
})

test('robots.txt allows public legal routes and disallows private app and API paths', () => {
  assert.match(robotsTxt, /Allow: \/privacy/)
  assert.match(robotsTxt, /Allow: \/terms/)
  assert.match(robotsTxt, /Disallow: \/api\//)
  assert.match(robotsTxt, /Disallow: \/dashboard/)
  assert.match(robotsTxt, /Disallow: \/billing/)
  assert.match(robotsTxt, /Disallow: \/plans/)
})
