<script setup>
import { splitDisplayWords } from '../../composables/useLandingMotion'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false,
  },
})

const headingWords = splitDisplayWords('Four simple steps from lesson slides to class summary')

const steps = [
  {
    number: 'Step 01',
    title: 'Upload your lesson slides',
    body: 'Upload your regular PDF or PowerPoint presentation once and connect it to your class and room schedule.',
    meta: 'Reuse your saved presentations anytime across classes',
    variant: 'lp-step-card--1',
    icon: 'slides',
  },
  {
    number: 'Step 02',
    title: 'Check that room cameras are ready',
    body: 'Before class starts, TAGAD checks the Front, Left, and Right classroom cameras so you know everything is connected before you begin.',
    meta: 'One quick readiness check before pressing Start Session',
    variant: 'lp-step-card--2',
    icon: 'camera',
  },
  {
    number: 'Step 03',
    title: 'Teach normally while TAGAD watches for focus cues',
    body: 'Click through your slides as usual. TAGAD follows overall classroom attention for each slide and lets you know if the room starts losing focus.',
    meta: 'Runs quietly in the background so you can focus on teaching',
    variant: 'lp-step-card--3',
    icon: 'pulse',
  },
  {
    number: 'Step 04',
    title: 'Continue next period or download your class summary',
    body: 'Running out of time? Tap Save & Continue Later to resume on the exact same slide next meeting, or finish to view and download a clear lesson summary.',
    meta: 'Download a printable PDF summary or spreadsheet anytime',
    variant: 'lp-step-card--4',
    icon: 'report',
  },
]
</script>

<template>
  <section id="workflow" class="lp-workflow" aria-labelledby="workflow-heading">
    <div class="lp-container lp-workflow-grid">
      <div class="lp-workflow-sticky">
        <span class="lp-section-kicker" data-reveal>How a Class Works</span>

        <h2 id="workflow-heading" class="lp-display-h2" data-reveal="heading">
          <template v-for="(word, index) in headingWords" :key="`${word}-${index}`">
            <span class="lp-word-mask">
              <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
            </span>{{ index < headingWords.length - 1 ? ' ' : '' }}
          </template>
        </h2>

        <p class="lp-lead" data-reveal style="--reveal-delay: 120ms">
          TAGAD fits into the way teachers already teach. Upload your slides once, check the room cameras, teach naturally, and review clear takeaways afterward.
        </p>

        <div data-reveal style="--reveal-delay: 200ms">
          <RouterLink
            :to="isAuthenticated ? '/session' : '/register'"
            class="lp-btn lp-btn-primary"
          >
            <span class="lp-roll">
              <span class="lp-roll-primary">{{ isAuthenticated ? 'Prepare a Live Session' : 'Create Teacher Account' }}</span>
              <span class="lp-roll-clone" aria-hidden="true">{{ isAuthenticated ? 'Prepare a Live Session' : 'Create Teacher Account' }}</span>
            </span>
          </RouterLink>
        </div>
      </div>

      <div class="lp-workflow-stack">
        <article
          v-for="(step, idx) in steps"
          :key="step.number"
          class="lp-step-card"
          :class="step.variant"
          :style="{ '--step-offset': idx }"
        >
          <div class="lp-step-top">
            <span class="lp-step-icon" aria-hidden="true">
              <svg v-if="step.icon === 'slides'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></svg>
              <svg v-else-if="step.icon === 'camera'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M23 7l-7 5 7 5V7z" /><rect x="1" y="5" width="15" height="14" rx="2" /></svg>
              <svg v-else-if="step.icon === 'pulse'" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l3-7 4 14 3-7h4" /></svg>
              <svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M8 13h8M8 17h5" /></svg>
            </span>
            <span class="lp-step-num">{{ step.number }}</span>
          </div>

          <h3 class="lp-display-h3">{{ step.title }}</h3>
          <p class="lp-body">{{ step.body }}</p>
          <p class="lp-step-meta">{{ step.meta }}</p>
        </article>
      </div>
    </div>
  </section>
</template>
