<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { splitDisplayWords } from '../../composables/useLandingMotion'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false,
  },
})

const headingWords = splitDisplayWords('Ready to bring TAGAD to your school?')
const supportEmail = 'support@tagad.edu.ph'
const mailtoHref = `mailto:${supportEmail}?subject=${encodeURIComponent('Request TAGAD for Our School')}&body=${encodeURIComponent('Hello TAGAD Team,\n\nSchool name:\nNumber of classrooms:\nContact person:\n')}`

const copied = ref(false)
let copyTimer = null

const schoolSteps = [
  'Send us an email with your school name and how many classrooms you want to start with.',
  'Receive your school setup, administrator login, and your school Organization Code.',
  'Connect your classroom cameras, add teachers, and begin reviewing lesson summaries.',
]

const teacherSteps = [
  'Ask your school administrator for your school Organization Code or existing account details.',
  'Create your teacher account or sign in to upload slides and start your class session.',
]

async function copyEmail() {
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      await navigator.clipboard.writeText(supportEmail)
    }
    copied.value = true
    if (copyTimer) clearTimeout(copyTimer)
    copyTimer = setTimeout(() => {
      copied.value = false
    }, 2500)
  } catch {
    copied.value = false
  }
}

onBeforeUnmount(() => {
  if (copyTimer) clearTimeout(copyTimer)
})
</script>

<template>
  <section id="get-tagad" class="lp-get-started" aria-labelledby="get-tagad-heading">
    <div class="lp-container">
      <div class="lp-centered-head">
        <span class="lp-section-kicker" data-reveal>How to Get TAGAD</span>
        <h2 id="get-tagad-heading" class="lp-display-h2" data-reveal="heading">
          <template v-for="(word, index) in headingWords" :key="`${word}-${index}`">
            <span class="lp-word-mask">
              <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
            </span>{{ index < headingWords.length - 1 ? ' ' : '' }}
          </template>
        </h2>
        <p class="lp-lead" data-reveal style="--reveal-delay: 120ms">
          Whether you are setting up a new school or joining as a teacher, follow the path that fits you below.
        </p>
      </div>

      <div class="lp-onboard-grid">
        <article class="lp-onboard-card lp-onboard-card--school" data-reveal style="--reveal-delay: 120ms">
          <div>
            <span class="lp-onboard-audience">New to TAGAD</span>
            <h3 class="lp-display-h3 lp-onboard-title">For Schools &amp; Administrators</h3>
            <p class="lp-body">
              Our team creates your school workspace first so your classrooms, cameras, and teachers stay organized under your own school.
            </p>

            <ol class="lp-onboard-steps">
              <li v-for="(step, idx) in schoolSteps" :key="step" class="lp-onboard-step">
                <span class="lp-onboard-num" aria-hidden="true">{{ idx + 1 }}</span>
                <span>{{ step }}</span>
              </li>
            </ol>
          </div>

          <div class="lp-onboard-footer">
            <div class="lp-contact-box">
              <div class="lp-contact-meta">
                <span class="lp-contact-label">Contact us on</span>
                <a :href="mailtoHref" class="lp-contact-email">{{ supportEmail }}</a>
              </div>
              <button
                type="button"
                class="lp-copy-btn"
                :aria-label="copied ? 'Email address copied' : `Copy ${supportEmail}`"
                @click="copyEmail"
              >
                {{ copied ? 'Copied' : 'Copy email' }}
              </button>
            </div>
            <span class="sr-only" role="status" aria-live="polite">
              {{ copied ? `Copied ${supportEmail} to clipboard.` : '' }}
            </span>

            <a :href="mailtoHref" class="lp-btn lp-btn-primary">
              <span class="lp-roll">
                <span class="lp-roll-primary">Email TAGAD Team</span>
                <span class="lp-roll-clone" aria-hidden="true">Email TAGAD Team</span>
              </span>
            </a>
          </div>
        </article>

        <article class="lp-onboard-card lp-onboard-card--teacher" data-reveal style="--reveal-delay: 220ms">
          <div>
            <span class="lp-onboard-audience">Already at a TAGAD school</span>
            <h3 class="lp-display-h3 lp-onboard-title">For Teachers</h3>
            <p class="lp-body">
              If your school already uses TAGAD, you do not need to request a new setup. Join right away with your school code.
            </p>

            <ol class="lp-onboard-steps">
              <li v-for="(step, idx) in teacherSteps" :key="step" class="lp-onboard-step">
                <span class="lp-onboard-num" aria-hidden="true">{{ idx + 1 }}</span>
                <span>{{ step }}</span>
              </li>
            </ol>
          </div>

          <div class="lp-onboard-actions">
            <RouterLink
              v-if="isAuthenticated"
              to="/dashboard"
              class="lp-btn lp-btn-primary"
            >
              <span class="lp-roll">
                <span class="lp-roll-primary">Open Dashboard</span>
                <span class="lp-roll-clone" aria-hidden="true">Open Dashboard</span>
              </span>
            </RouterLink>
            <template v-else>
              <RouterLink to="/register" class="lp-btn lp-btn-primary">
                <span class="lp-roll">
                  <span class="lp-roll-primary">Register With School Code</span>
                  <span class="lp-roll-clone" aria-hidden="true">Register With School Code</span>
                </span>
              </RouterLink>
              <RouterLink to="/login" class="lp-btn lp-btn-secondary">
                <span class="lp-roll">
                  <span class="lp-roll-primary">Sign In</span>
                  <span class="lp-roll-clone" aria-hidden="true">Sign In</span>
                </span>
              </RouterLink>
            </template>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>
