import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { splitDisplayWords } from '../src/composables/useLandingMotion.js'

const routerSource = await readFile(new URL('../src/router/index.js', import.meta.url), 'utf8')
const landingView = await readFile(new URL('../src/views/LandingView.vue', import.meta.url), 'utf8')
const navbar = await readFile(new URL('../src/components/landing/LandingNavbar.vue', import.meta.url), 'utf8')
const hero = await readFile(new URL('../src/components/landing/LandingHero.vue', import.meta.url), 'utf8')
const workflow = await readFile(new URL('../src/components/landing/LandingWorkflowStack.vue', import.meta.url), 'utf8')
const states = await readFile(new URL('../src/components/landing/LandingStatesCarousel.vue', import.meta.url), 'utf8')
const getStarted = await readFile(new URL('../src/components/landing/LandingGetStarted.vue', import.meta.url), 'utf8')
const faq = await readFile(new URL('../src/components/landing/LandingFaq.vue', import.meta.url), 'utf8')
const cta = await readFile(new URL('../src/components/landing/LandingCtaBanner.vue', import.meta.url), 'utf8')
const css = await readFile(new URL('../src/assets/landing.css', import.meta.url), 'utf8')

const allLandingSources = [landingView, navbar, hero, workflow, states, getStarted, faq, cta]

test('landing page is mounted at / and sign in is moved to /login', () => {
  assert.match(routerSource, /path: '\/'[\s\S]*LandingView[\s\S]*public: true[\s\S]*allowAuthenticated: true/)
  assert.match(routerSource, /path: '\/login'[\s\S]*LoginView[\s\S]*public: true/)
  assert.match(routerSource, /return \{ path: '\/login', query: \{ redirect: to\.fullPath \} \}/)
})

test('splitDisplayWords splits headline strings cleanly', () => {
  assert.deepEqual(splitDisplayWords('Monitor classroom  engagement.'), ['Monitor', 'classroom', 'engagement.'])
  assert.deepEqual(splitDisplayWords(''), [])
})

test('every navbar anchor link targets an existing section id on the landing page', () => {
  const combined = allLandingSources.join('\n')
  const hrefMatches = [...navbar.matchAll(/href:\s*'#([^']+)'/g)].map((m) => m[1])
  assert.ok(hrefMatches.length >= 4)
  for (const id of hrefMatches) {
    assert.match(combined, new RegExp(`id="${id}"`), `Missing target section #${id}`)
  }
})

test('landing page obeys flat no-gradient, reduced-motion, dark mode, and performance rules', () => {
  assert.doesNotMatch(css, /linear-gradient|radial-gradient|bg-gradient-/)
  assert.match(css, /var\(--primary-action/)
  assert.match(css, /#eef0ff/i)
  assert.match(css, /#1a2a66/i)
  assert.match(css, /html\.dark \.landing-page/)
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/)
  assert.match(css, /@media \(max-width: 1024px\)/)
  assert.match(css, /@media \(max-width: 767px\)/)

  assert.match(hero, /fetchpriority="high"/)
  assert.doesNotMatch(hero, /loading="lazy"/)
  assert.match(hero, /width="960"/)
  assert.match(hero, /height="640"/)

  for (const source of [...allLandingSources, css]) {
    assert.doesNotMatch(source, /\u2014/, 'Em dash must not appear in landing page source')
  }
})

test('landing page keeps strictly academic plain-language copy with no pricing tiers or technical jargon', () => {
  const combined = allLandingSources.join('\n')
  assert.doesNotMatch(combined, /PHP 2,499|PHP 5,999|PHP 12,999|Pilot Trial/)
  assert.doesNotMatch(combined, /\b(?:YOLO|MediaPipe|SVM|RTSP|WebSocket|WebSockets|blendshape|taxonomy|Hybrid Edge-Cloud|edge station|edge computer vision)\b/i)
  assert.match(states, /Engaged/)
  assert.match(states, /Attentive/)
  assert.match(states, /Confused/)
  assert.match(states, /Bored/)
  assert.match(states, /Disengaged/)
  assert.match(faq, /aria-expanded/)
  assert.match(navbar, /Escape/)
  assert.match(getStarted, /support@tagad\.edu\.ph/)
  assert.match(getStarted, /Contact us on/)
  assert.match(getStarted, /Register With School Code/)
})
