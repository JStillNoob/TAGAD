<script setup>
import { computed, ref } from 'vue'
import { splitDisplayWords } from '../../composables/useLandingMotion'

const headingWords = splitDisplayWords('Five everyday classroom signals, matched to each slide')

const states = [
  {
    index: '01',
    name: 'Engaged',
    color: '#5A77DF',
    signal: 'Students are actively following the lesson and staying focused on the current slide.',
    cue: 'What it tells you: your pace and explanation are landing well with the class.',
    alertNote: '',
  },
  {
    index: '02',
    name: 'Attentive',
    color: '#3E53A0',
    signal: 'Students are facing forward and listening steadily during the discussion.',
    cue: 'What it tells you: steady classroom attention with room to invite more interaction.',
    alertNote: '',
  },
  {
    index: '03',
    name: 'Confused',
    color: '#323958',
    signal: 'Facial cues suggest parts of the class may be unsure about what is being explained.',
    cue: 'What it tells you: a helpful cue to pause, walk through an example, or check for questions.',
    alertNote: '',
  },
  {
    index: '04',
    name: 'Bored',
    color: '#94A3B8',
    signal: 'Energy and interest are starting to dip across the classroom.',
    cue: 'What it tells you: a good time to ask a quick question, switch visuals, or start a short activity.',
    alertNote: '',
  },
  {
    index: '05',
    name: 'Disengaged',
    color: '#08112F',
    signal: 'Students are looking away or starting to tune out from the lesson.',
    cue: 'What it tells you: if this lasts across several check-ins, TAGAD alerts you so you can bring the class back.',
    alertNote: 'Sends a live classroom alert when attention stays low',
  },
]

const activeIndex = ref(0)
const viewportRef = ref(null)

const counterText = computed(() => {
  const current = String(activeIndex.value + 1).padStart(2, '0')
  const total = String(states.length).padStart(2, '0')
  return `${current} / ${total}`
})

function scrollToCard(index) {
  const clamped = Math.max(0, Math.min(states.length - 1, index))
  activeIndex.value = clamped
  const viewport = viewportRef.value
  if (!viewport) return
  const cards = viewport.querySelectorAll('.lp-state-card')
  const target = cards[clamped]
  if (target && typeof viewport.scrollTo === 'function') {
    viewport.scrollTo({ left: target.offsetLeft - 4, behavior: 'smooth' })
  }
}

function stepPrev() {
  scrollToCard(activeIndex.value - 1)
}

function stepNext() {
  scrollToCard(activeIndex.value + 1)
}

function handleViewportScroll() {
  const viewport = viewportRef.value
  if (!viewport) return
  const cards = Array.from(viewport.querySelectorAll('.lp-state-card'))
  if (!cards.length) return
  let nearest = 0
  let smallest = Infinity
  for (let i = 0; i < cards.length; i += 1) {
    const distance = Math.abs(cards[i].offsetLeft - viewport.scrollLeft)
    if (distance < smallest) {
      smallest = distance
      nearest = i
    }
  }
  activeIndex.value = nearest
}

function handleKeydown(event) {
  if (event.key === 'ArrowRight') {
    event.preventDefault()
    stepNext()
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    stepPrev()
  }
}
</script>

<template>
  <section id="states" class="lp-states" aria-labelledby="states-heading">
    <div class="lp-container">
      <div class="lp-split-header">
        <div class="lp-split-header-copy">
          <span class="lp-section-kicker" data-reveal>What TAGAD Notices</span>
          <h2 id="states-heading" class="lp-display-h2" data-reveal="heading">
            <template v-for="(word, index) in headingWords" :key="`${word}-${index}`">
              <span class="lp-word-mask">
                <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
              </span>{{ index < headingWords.length - 1 ? ' ' : '' }}
            </template>
          </h2>
        </div>

        <div class="lp-carousel-controls" role="group" aria-label="Engagement state slides">
          <button
            type="button"
            class="lp-circle-btn"
            aria-label="Previous engagement state"
            :disabled="activeIndex === 0"
            @click="stepPrev"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
          </button>
          <span class="lp-carousel-counter" aria-live="polite">{{ counterText }}</span>
          <button
            type="button"
            class="lp-circle-btn"
            aria-label="Next engagement state"
            :disabled="activeIndex === states.length - 1"
            @click="stepNext"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 18l6-6-6-6" /></svg>
          </button>
        </div>
      </div>

      <div
        ref="viewportRef"
        class="lp-states-viewport"
        tabindex="0"
        role="region"
        aria-label="Five engagement states carousel"
        @keydown="handleKeydown"
        @scroll.passive="handleViewportScroll"
      >
        <div class="lp-states-track">
          <article
            v-for="(state, idx) in states"
            :key="state.name"
            class="lp-state-card"
            :class="{ 'is-active': idx === activeIndex }"
          >
            <div>
              <div class="lp-state-card-head">
                <span class="lp-state-swatch">
                  <span class="lp-state-dot" :style="{ backgroundColor: state.color }" aria-hidden="true" />
                  <span>Classroom Signal</span>
                </span>
                <span class="lp-state-index">/{{ state.index }}</span>
              </div>

              <h3 class="lp-display-h3" style="margin-top: 18px">{{ state.name }}</h3>
              <p class="lp-body" style="margin-top: 10px">{{ state.signal }}</p>
            </div>

            <div>
              <p class="lp-state-cue">{{ state.cue }}</p>
              <span v-if="state.alertNote" class="lp-state-alert-tag">{{ state.alertNote }}</span>
            </div>
          </article>
        </div>
      </div>

      <p class="lp-states-footnote" data-reveal>
        If a student's face is blocked or turned out of view, TAGAD leaves it uncounted rather than guessing.
      </p>
    </div>
  </section>
</template>
