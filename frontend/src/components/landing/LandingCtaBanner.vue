<script setup>
import { ref } from 'vue'
import { splitDisplayWords, useScrollScrub } from '../../composables/useLandingMotion'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false,
  },
})

const headingWords = splitDisplayWords('See how your next lesson connects with the class.')
const sectionRef = ref(null)

useScrollScrub(sectionRef, '--cta-progress')
</script>

<template>
  <section ref="sectionRef" class="lp-cta" aria-labelledby="cta-heading">
    <div class="lp-container">
      <div class="lp-cta-top">
        <div>
          <h2 id="cta-heading" class="lp-display-h2 lp-cta-title" data-reveal="heading">
            <template v-for="(word, index) in headingWords" :key="`${word}-${index}`">
              <span class="lp-word-mask">
                <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
              </span>{{ index < headingWords.length - 1 ? ' ' : '' }}
            </template>
          </h2>
          <p class="lp-lead lp-cta-sub" data-reveal style="--reveal-delay: 140ms">
            Sign in with your school account to upload your slides, start a class session, or review past lesson summaries.
          </p>
        </div>

        <div class="lp-cta-actions" data-reveal style="--reveal-delay: 220ms">
          <RouterLink
            :to="isAuthenticated ? '/dashboard' : '/login'"
            class="lp-btn lp-btn-on-navy"
          >
            <span class="lp-roll">
              <span class="lp-roll-primary">{{ isAuthenticated ? 'Open Dashboard' : 'Sign In to TAGAD' }}</span>
              <span class="lp-roll-clone" aria-hidden="true">{{ isAuthenticated ? 'Open Dashboard' : 'Sign In to TAGAD' }}</span>
            </span>
          </RouterLink>

          <RouterLink
            v-if="!isAuthenticated"
            to="/register"
            class="lp-btn lp-btn-outline-navy"
          >
            <span class="lp-roll">
              <span class="lp-roll-primary">Register Account</span>
              <span class="lp-roll-clone" aria-hidden="true">Register Account</span>
            </span>
          </RouterLink>
        </div>
      </div>
    </div>

    <div class="lp-cta-fan" aria-hidden="true">
      <span class="lp-fan-shape lp-fan-shape--l3" />
      <span class="lp-fan-shape lp-fan-shape--l2" />
      <span class="lp-fan-shape lp-fan-shape--l1" />
      <span class="lp-fan-shape lp-fan-shape--center" />
      <span class="lp-fan-shape lp-fan-shape--r1" />
      <span class="lp-fan-shape lp-fan-shape--r2" />
      <span class="lp-fan-shape lp-fan-shape--r3" />
    </div>
  </section>
</template>
