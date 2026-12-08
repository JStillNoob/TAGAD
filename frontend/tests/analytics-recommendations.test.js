import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { normalizeRecommendations, recommendationBadgeClass } from '../src/analytics.js'

const analyticsViewSource = await readFile(new URL('../src/views/AnalyticsView.vue', import.meta.url), 'utf8')
const mainCssSource = await readFile(new URL('../src/assets/main.css', import.meta.url), 'utf8')

test('normalizeRecommendations returns structured R1 recommendations directly', () => {
  const structured = [
    {
      category: 'confusion',
      severity: 'high',
      focus_label: 'Clarify concept',
      slide_number: 2,
      slide_title: 'Binary Search Trees',
      metric_label: '35.0% confused · 5m',
      summary: 'Slide 2 (Binary Search Trees) had 35.0% confusion.',
      action: 'Break the concept into a step-by-step worked example.',
    },
  ]

  assert.deepEqual(
    normalizeRecommendations({ recommendation: 'Fallback', recommendations: structured }),
    structured,
  )
})

test('normalizeRecommendations wraps legacy single recommendation and handles withheld insights', () => {
  const legacy = normalizeRecommendations({
    recommendation: 'Review Slide 3 (Loops), where confusion was highest.',
  })

  assert.equal(legacy.length, 1)
  assert.equal(legacy[0].focus_label, 'Recommendation')
  assert.equal(legacy[0].slide_number, null)
  assert.equal(legacy[0].summary, 'Review Slide 3 (Loops), where confusion was highest.')
  assert.deepEqual(normalizeRecommendations(null), [])
  assert.deepEqual(normalizeRecommendations(undefined), [])
  assert.deepEqual(normalizeRecommendations({}), [])
})

test('recommendationBadgeClass maps categories and trend severities to semantic badge classes', () => {
  assert.equal(recommendationBadgeClass({ category: 'confusion' }), 'badge-confused')
  assert.equal(recommendationBadgeClass({ category: 'boredom' }), 'badge-bored')
  assert.equal(recommendationBadgeClass({ category: 'disengagement' }), 'badge-disengaged')
  assert.equal(recommendationBadgeClass({ category: 'pacing' }), 'badge-confused')
  assert.equal(recommendationBadgeClass({ category: 'strength' }), 'badge-engaged')
  assert.equal(recommendationBadgeClass({ category: 'steady' }), 'badge-attentive')
  assert.equal(recommendationBadgeClass({ category: 'trend', severity: 'positive' }), 'badge-attentive')
  assert.equal(recommendationBadgeClass({ category: 'trend', severity: 'medium' }), 'badge-confused')
  assert.equal(recommendationBadgeClass({ category: 'trend', severity: 'neutral' }), 'badge-engaged')
})

test('AnalyticsView renders highlight cards, structured teaching recommendations, and withheld notice', () => {
  assert.match(analyticsViewSource, /Highest Engagement/)
  assert.match(analyticsViewSource, /Most Confusion/)
  assert.match(analyticsViewSource, /Most Disengaged/)
  assert.match(analyticsViewSource, /Teaching Recommendations/)
  assert.match(analyticsViewSource, /v-for="\(item, index\) in recommendations"/)
  assert.match(analyticsViewSource, /item\.slide_number !== null && item\.slide_number !== undefined \? `Slide \$\{item\.slide_number\}` : 'Session'/)
  assert.match(analyticsViewSource, /recommendationBadgeClass\(item\)/)
  assert.match(analyticsViewSource, /item\.metric_label/)
  assert.match(analyticsViewSource, /item\.summary/)
  assert.match(analyticsViewSource, /item\.action/)
  assert.match(analyticsViewSource, /Insights withheld/)
  assert.doesNotMatch(analyticsViewSource, /linear-gradient|radial-gradient|bg-gradient-/)
})

test('main.css styles recommendation cards using design tokens and responsive grids without gradients', () => {
  assert.match(mainCssSource, /\.analytics-recommendations-list\b/)
  assert.match(mainCssSource, /\.analytics-rec-card\b/)
  assert.match(mainCssSource, /\.analytics-rec-severity-high\b/)
  assert.match(mainCssSource, /\.analytics-rec-severity-medium\b/)
  assert.match(mainCssSource, /\.analytics-rec-severity-positive\b/)
  assert.match(mainCssSource, /\.analytics-rec-target\b/)
  assert.match(mainCssSource, /@media \(max-width: 900px\)[\s\S]*\.analytics-recommendations-list \{ grid-template-columns: 1fr; \}/)
})
