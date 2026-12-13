<script setup>
import { onMounted, ref } from 'vue'
import { prefersReducedMotion, splitDisplayWords } from '../../composables/useLandingMotion'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false,
  },
})

const headlineWords = splitDisplayWords('Know when your class is following along, and when they need help.')
const heroReady = ref(false)

const capabilities = [
  {
    label: 'Linked to every slide',
    detail: 'See which parts of your lesson kept students focused and which parts caused confusion.',
  },
  {
    label: 'Helps during class',
    detail: 'Get a gentle alert if attention drops so you can pause, clarify, or shift the pace right away.',
  },
  {
    label: 'No student video saved',
    detail: 'Cameras are checked live in the room and never stored as video files or student profiles.',
  },
]

onMounted(() => {
  if (prefersReducedMotion()) {
    heroReady.value = true
    return
  }
  window.requestAnimationFrame(() => {
    heroReady.value = true
  })
})
</script>

<template>
  <section id="top" class="lp-hero" :class="{ 'lp-hero-ready': heroReady }">
    <div class="lp-container lp-hero-grid">
      <div class="lp-hero-copy">
        <h1 class="lp-display-h1">
          <template v-for="(word, index) in headlineWords" :key="`${word}-${index}`">
            <span class="lp-word-mask">
              <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
            </span>{{ index < headlineWords.length - 1 ? ' ' : '' }}
          </template>
        </h1>

        <p class="lp-lead lp-hero-sub">
          TAGAD shows teachers how attentive the classroom is on every slide of a lesson. It works quietly with classroom cameras and your presentation slides, without ever recording or saving video of students.
        </p>

        <div class="lp-hero-actions">
          <RouterLink
            :to="isAuthenticated ? '/dashboard' : '/login'"
            class="lp-btn lp-btn-primary"
          >
            <span class="lp-roll">
              <span class="lp-roll-primary">{{ isAuthenticated ? 'Open Dashboard' : 'Sign In to TAGAD' }}</span>
              <span class="lp-roll-clone" aria-hidden="true">{{ isAuthenticated ? 'Open Dashboard' : 'Sign In to TAGAD' }}</span>
            </span>
          </RouterLink>

          <a href="#workflow" class="lp-btn lp-btn-secondary">
            <span class="lp-roll">
              <span class="lp-roll-primary">See How a Class Works</span>
              <span class="lp-roll-clone" aria-hidden="true">See How a Class Works</span>
            </span>
          </a>
        </div>

        <ul class="lp-hero-facts" aria-label="Core platform capabilities">
          <li v-for="fact in capabilities" :key="fact.label">
            <span class="lp-hero-fact-label">{{ fact.label }}</span>
            <span class="lp-hero-fact-desc">{{ fact.detail }}</span>
          </li>
        </ul>
      </div>

      <div class="lp-hero-visual">
        <div class="lp-hero-visual-inner">
          <img
            src="/illustrations/login-classroom.webp"
            width="960"
            height="640"
            fetchpriority="high"
            decoding="async"
            alt="Classroom illustration depicting a teacher lecturing with slides while TAGAD tracks engagement across room cameras"
            class="lp-media-zoom"
          >
        </div>
      </div>
    </div>
  </section>
</template>
