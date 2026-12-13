<script setup>
import { computed, ref } from 'vue'
import { currentUser } from '../auth'
import { splitDisplayWords, useLandingReveal } from '../composables/useLandingMotion'
import LandingNavbar from '../components/landing/LandingNavbar.vue'
import LandingHero from '../components/landing/LandingHero.vue'
import LandingWorkflowStack from '../components/landing/LandingWorkflowStack.vue'
import LandingStatesCarousel from '../components/landing/LandingStatesCarousel.vue'
import LandingGetStarted from '../components/landing/LandingGetStarted.vue'
import LandingFaq from '../components/landing/LandingFaq.vue'
import LandingCtaBanner from '../components/landing/LandingCtaBanner.vue'
import '../assets/landing.css'

const pageRef = ref(null)
useLandingReveal(pageRef)

const isAuthenticated = computed(() => Boolean(currentUser.value))

const archHeadingWords = splitDisplayWords('Helpful for teachers. Private for students.')
const compareHeadingWords = splitDisplayWords('Clear lesson feedback instead of guessing')

const pillars = [
  {
    title: 'No classroom recordings saved',
    body: 'Live camera views are checked in the moment inside the classroom and cleared right away. Nothing is stored as video.',
    icon: 'edge',
  },
  {
    title: 'Class totals, never student profiles',
    body: 'TAGAD counts general room attention as a group. It never identifies students by name, grades them, or saves face profiles.',
    icon: 'shield',
  },
  {
    title: 'Matched to the exact slide',
    body: 'Every check-in links to the slide on screen, making it easy to see which topics worked and which ones need another pass.',
    icon: 'timeline',
  },
  {
    title: 'Private to your school',
    body: 'Teachers only see their own classes and reports, while school administrators manage only their own campus rooms and schedules.',
    icon: 'roles',
  },
]

const tagadPoints = [
  'See how the whole class responded to each slide right after the period ends',
  'Notice quiet confusion or dropping focus while you still have time to adjust',
  'Covers the front, left, and right sides of the room evenly',
  'Pick up multi-day lessons on the exact slide where you left off',
  'Save printable PDF summaries and spreadsheets with one click',
  'Protects student privacy with no saved videos or individual tracking',
]

const manualPoints = [
  'Easy to notice only the front rows while focused on presenting',
  'Quiet confusion often stays hidden until quizzes or exams',
  'Hard to remember which exact slide caused attention to drop',
  'Writing reflection notes after class takes extra time',
  'Difficult to track patterns across multi-day lessons',
  'End-of-term student surveys arrive too late to help that class',
]
</script>

<template>
  <div ref="pageRef" class="landing-page">
    <a href="#main-content" class="lp-skip-link">Skip to main content</a>

    <LandingNavbar :is-authenticated="isAuthenticated" />

    <main id="main-content">
      <LandingHero :is-authenticated="isAuthenticated" />

      <LandingWorkflowStack :is-authenticated="isAuthenticated" />

      <LandingStatesCarousel />

      <!-- Section 4: Student Privacy & Classroom Fit -->
      <section id="architecture" class="lp-architecture" aria-labelledby="arch-heading">
        <div class="lp-container">
          <div class="lp-arch-head">
            <div>
              <span class="lp-section-kicker" data-reveal>Student Privacy First</span>
              <h2 id="arch-heading" class="lp-display-h2" data-reveal="heading">
                <template v-for="(word, index) in archHeadingWords" :key="`${word}-${index}`">
                  <span class="lp-word-mask">
                    <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
                  </span>{{ index < archHeadingWords.length - 1 ? ' ' : '' }}
                </template>
              </h2>
            </div>

            <p class="lp-lead" data-reveal style="--reveal-delay: 140ms">
              TAGAD is designed to measure overall classroom engagement without spying on individual students or keeping classroom recordings.
            </p>
          </div>

          <div class="lp-arch-body">
            <div class="lp-pillars-grid">
              <div
                v-for="(pillar, idx) in pillars"
                :key="pillar.title"
                class="lp-pillar"
                data-reveal
                :style="{ '--reveal-delay': `${idx * 90}ms` }"
              >
                <span class="lp-pillar-mark" aria-hidden="true">
                  <svg v-if="pillar.icon === 'edge'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M7 20h10M9 16v4M15 16v4" /></svg>
                  <svg v-else-if="pillar.icon === 'shield'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3z" /><path d="M9.5 12l2 2 3.5-4" /></svg>
                  <svg v-else-if="pillar.icon === 'timeline'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="12" r="2" /><circle cx="12" cy="12" r="2" /><circle cx="19" cy="12" r="2" /><path d="M7 12h3M14 12h3" /></svg>
                  <svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3" /><path d="M3 19a6 6 0 0 1 12 0" /><circle cx="17" cy="9" r="2.5" /><path d="M16 19a5 5 0 0 1 5-4" /></svg>
                </span>
                <h3 class="lp-display-h3">{{ pillar.title }}</h3>
                <p class="lp-body">{{ pillar.body }}</p>
              </div>
            </div>

            <div class="lp-arch-showcase" data-reveal style="--reveal-delay: 160ms">
              <div class="lp-arch-showcase-pair">
                <div class="lp-media-frame">
                  <img
                    src="/illustrations/platform-hero.webp"
                    width="800"
                    height="480"
                    loading="lazy"
                    decoding="async"
                    alt="Illustration of TAGAD organizing classroom tools and lesson summaries for a school"
                    class="lp-media-zoom"
                  >
                </div>
                <div class="lp-media-frame">
                  <img
                    src="/illustrations/teacher-hero.webp"
                    width="800"
                    height="480"
                    loading="lazy"
                    decoding="async"
                    alt="Teacher preparing lesson slides and viewing classroom attention updates in TAGAD"
                    class="lp-media-zoom"
                  >
                </div>
              </div>
              <div class="lp-arch-caption">
                <span>Designed for everyday classroom privacy and clear teacher reporting</span>
                <RouterLink to="/privacy" class="font-semibold text-brand hover:underline">Read Privacy Policy</RouterLink>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Section 5: Side-by-Side Comparison -->
      <section id="comparison" class="lp-comparison" aria-labelledby="compare-heading">
        <div class="lp-container">
          <div class="lp-centered-head">
            <span class="lp-section-kicker" data-reveal>Why TAGAD</span>
            <h2 id="compare-heading" class="lp-display-h2" data-reveal="heading">
              <template v-for="(word, index) in compareHeadingWords" :key="`${word}-${index}`">
                <span class="lp-word-mask">
                  <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
                </span>{{ index < compareHeadingWords.length - 1 ? ' ' : '' }}
              </template>
            </h2>
            <p class="lp-lead" data-reveal style="--reveal-delay: 120ms">
              See how slide-by-slide classroom insights compare with trying to read an entire room while lecturing.
            </p>
          </div>

          <div class="lp-compare-grid">
            <article class="lp-compare-card lp-compare-card--tagad" data-reveal style="--reveal-delay: 120ms">
              <h3 class="lp-display-h3 lp-compare-title">Teaching With TAGAD</h3>
              <ul class="lp-compare-list">
                <li v-for="item in tagadPoints" :key="item" class="lp-compare-item">
                  <span class="lp-compare-bullet" aria-hidden="true">&#10003;</span>
                  <span>{{ item }}</span>
                </li>
              </ul>
            </article>

            <article class="lp-compare-card lp-compare-card--manual" data-reveal style="--reveal-delay: 220ms">
              <h3 class="lp-display-h3 lp-compare-title">Reading the Room by Eye Alone</h3>
              <ul class="lp-compare-list">
                <li v-for="item in manualPoints" :key="item" class="lp-compare-item">
                  <span class="lp-compare-bullet" aria-hidden="true">&times;</span>
                  <span>{{ item }}</span>
                </li>
              </ul>
            </article>
          </div>
        </div>
      </section>

      <LandingGetStarted :is-authenticated="isAuthenticated" />

      <LandingFaq />

      <LandingCtaBanner :is-authenticated="isAuthenticated" />
    </main>

    <footer class="lp-footer">
      <div class="lp-container">
        <div class="lp-footer-top">
          <div class="lp-footer-brand">
            <a href="#top" class="lp-brand">
              <img src="/tagad_logo.svg" width="34" height="34" alt="TAGAD logo">
              <span class="lp-brand-name">TAGAD</span>
            </a>
            <p class="lp-body">
              Plain, privacy-first classroom engagement insights for teachers and schools.
            </p>
          </div>

          <div class="lp-footer-cols">
            <div>
              <p class="lp-footer-col-title">Platform</p>
              <ul class="lp-footer-list">
                <li v-if="isAuthenticated"><RouterLink to="/dashboard">Open Dashboard</RouterLink></li>
                <li v-else><RouterLink to="/login">Sign In</RouterLink></li>
                <li><RouterLink to="/register">Register Account</RouterLink></li>
                <li><RouterLink to="/forgot-password">Forgot Password</RouterLink></li>
              </ul>
            </div>

            <div>
              <p class="lp-footer-col-title">Policies</p>
              <ul class="lp-footer-list">
                <li><RouterLink to="/privacy">Privacy Policy</RouterLink></li>
                <li><RouterLink to="/terms">Terms &amp; Refund Policy</RouterLink></li>
              </ul>
            </div>
          </div>
        </div>

        <div class="lp-footer-bottom">
          <span>&copy; 2026 TAGAD. Classroom Engagement Insights.</span>
          <span>Built for teachers. Private for students.</span>
        </div>
      </div>
    </footer>
  </div>
</template>
