<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { currentUser } from '../auth'
import ThemeToggle from './ThemeToggle.vue'

defineProps({
  eyebrow: { type: String, required: true },
  title: { type: String, required: true },
  subtitle: { type: String, required: true },
  effectiveDate: { type: String, default: 'December 6, 2026' },
})

const route = useRoute()
const returnDestination = computed(() => (currentUser.value ? '/dashboard' : '/'))
const returnLabel = computed(() => (currentUser.value ? 'Return to Dashboard' : 'Return to Sign In'))
</script>

<template>
  <div class="auth-content min-h-screen px-4 py-8 sm:px-6 lg:px-8">
    <div class="mx-auto max-w-4xl space-y-6">
      <header class="page-card flex flex-wrap items-center justify-between gap-4 px-5 py-4">
        <div class="flex items-center gap-3">
          <img
            src="/tagad_logo.svg"
            alt="TAGAD Logo"
            class="h-10 w-10 object-contain flex-shrink-0"
          />
          <div>
            <p class="text-sm font-semibold text-gray-900 leading-tight">TAGAD</p>
            <p class="text-xs text-gray-500">AI Classroom Engagement Monitoring</p>
          </div>
        </div>

        <nav class="flex flex-wrap items-center gap-2" aria-label="Legal documentation navigation">
          <RouterLink
            to="/privacy"
            class="min-h-11 inline-flex items-center rounded-xl px-3.5 py-2 text-sm font-semibold transition-colors"
            :class="route.path === '/privacy' ? 'bg-[var(--primary-tint)] text-[var(--primary-dark)]' : 'text-gray-600 hover:bg-gray-100'"
          >
            Privacy Policy
          </RouterLink>
          <RouterLink
            to="/terms"
            class="min-h-11 inline-flex items-center rounded-xl px-3.5 py-2 text-sm font-semibold transition-colors"
            :class="route.path === '/terms' ? 'bg-[var(--primary-tint)] text-[var(--primary-dark)]' : 'text-gray-600 hover:bg-gray-100'"
          >
            Terms &amp; Billing
          </RouterLink>
          <ThemeToggle class="border border-[var(--border)] bg-[var(--card)]" />
          <RouterLink :to="returnDestination" class="btn-secondary min-h-11 px-4 py-2 text-sm">
            {{ returnLabel }}
          </RouterLink>
        </nav>
      </header>

      <main class="page-card p-6 sm:p-10 space-y-8">
        <div class="border-b border-[var(--border)] pb-6 space-y-2">
          <p class="text-xs font-semibold uppercase tracking-widest text-[var(--primary-dark)]">{{ eyebrow }}</p>
          <h1 class="text-2xl font-semibold text-gray-900 sm:text-3xl">{{ title }}</h1>
          <p class="text-sm text-gray-600 leading-relaxed">{{ subtitle }}</p>
          <p class="text-xs text-gray-500 pt-1">Effective date: {{ effectiveDate }} · Republic of the Philippines</p>
        </div>

        <slot />

        <footer class="flex flex-col gap-3 border-t border-[var(--border)] pt-6 text-xs text-gray-500 sm:flex-row sm:items-center sm:justify-between">
          <p>TAGAD — Tracking Attention &amp; Gauging Audience Dynamics · Institutional B2B Platform</p>
          <div class="flex flex-wrap items-center gap-4 font-semibold">
            <RouterLink to="/privacy" class="text-[var(--primary-dark)] hover:underline">Privacy Policy</RouterLink>
            <RouterLink to="/terms" class="text-[var(--primary-dark)] hover:underline">Terms &amp; Refund Policy</RouterLink>
            <RouterLink :to="returnDestination" class="text-[var(--primary-dark)] hover:underline">{{ returnLabel }}</RouterLink>
          </div>
        </footer>
      </main>
    </div>
  </div>
</template>
