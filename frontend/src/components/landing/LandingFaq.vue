<script setup>
import { ref } from 'vue'
import { splitDisplayWords } from '../../composables/useLandingMotion'

const headingWords = splitDisplayWords('Simple answers before your school tries TAGAD')

const faqs = [
  {
    id: 'privacy-video',
    question: 'Does TAGAD record or save video of students?',
    answer: 'No. Classroom cameras are checked live in the moment and cleared right away. TAGAD only keeps general class attention totals for each slide, never video footage or student photos.',
  },
  {
    id: 'individual-tracking',
    question: 'Does TAGAD identify or grade individual students?',
    answer: 'No. TAGAD looks at overall classroom engagement as a group. It does not recognize student names, build student profiles, or affect student grades.',
  },
  {
    id: 'classroom-hardware',
    question: 'What does a classroom need to use TAGAD?',
    answer: 'A room uses up to three standard classroom cameras (Front, Left, and Right) connected to a classroom computer, while the teacher uses any web browser to upload slides, run class, and view summaries.',
  },
  {
    id: 'presentation-formats',
    question: 'Can teachers use their existing presentations?',
    answer: 'Yes. Upload any PDF or PowerPoint file you already teach with. TAGAD turns each page into slides automatically and links classroom attention directly to the slide on screen.',
  },
  {
    id: 'lesson-continuation',
    question: 'What if a lesson takes more than one day to finish?',
    answer: 'Teachers can choose Save & Continue Later when class ends. TAGAD remembers the last slide taught so the next class picks up right where you left off without losing earlier results.',
  },
]

const openIndex = ref(0)

function toggleFaq(index) {
  openIndex.value = openIndex.value === index ? -1 : index
}
</script>

<template>
  <section id="faq" class="lp-faq" aria-labelledby="faq-heading">
    <div class="lp-container lp-faq-grid">
      <div class="lp-faq-sticky">
        <span class="lp-section-kicker" data-reveal>Common Questions</span>

        <h2 id="faq-heading" class="lp-display-h2" data-reveal="heading">
          <template v-for="(word, index) in headingWords" :key="`${word}-${index}`">
            <span class="lp-word-mask">
              <span class="lp-word" :style="{ '--word-index': index }">{{ word }}</span>
            </span>{{ index < headingWords.length - 1 ? ' ' : '' }}
          </template>
        </h2>

        <p class="lp-lead" data-reveal style="--reveal-delay: 120ms">
          Clear details on student privacy, classroom setup, lesson slides, and who can see class reports.
        </p>
      </div>

      <div class="lp-faq-list" data-reveal style="--reveal-delay: 140ms">
        <div
          v-for="(item, index) in faqs"
          :key="item.id"
          class="lp-faq-item"
          :class="{ 'is-open': openIndex === index }"
        >
          <h3>
            <button
              :id="`faq-btn-${item.id}`"
              type="button"
              class="lp-faq-trigger"
              :aria-expanded="String(openIndex === index)"
              :aria-controls="`faq-panel-${item.id}`"
              @click="toggleFaq(index)"
            >
              <span>{{ item.question }}</span>
              <span class="lp-faq-plus" aria-hidden="true">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14" /></svg>
              </span>
            </button>
          </h3>

          <div
            :id="`faq-panel-${item.id}`"
            class="lp-faq-panel"
            role="region"
            :aria-labelledby="`faq-btn-${item.id}`"
          >
            <div class="lp-faq-panel-inner">
              <p class="lp-faq-answer">{{ item.answer }}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
