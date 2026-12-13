<script setup>
import { computed, onErrorCaptured } from 'vue'
import { currentUser } from './auth'
import { captureFatalError, clearFatalError, fatalError } from './errorBoundary'
import ThemeToggle from './components/ThemeToggle.vue'

const fallbackDestination = computed(() => currentUser.value ? '/dashboard' : '/login')

onErrorCaptured((error, _instance, info) => {
  captureFatalError(error, info)
  return false
})

function retryView() {
  clearFatalError()
}

function reloadPage() {
  window.location.reload()
}
</script>

<template>
  <main v-if="fatalError" class="auth-content min-h-screen flex items-center justify-center p-8" role="alert" aria-live="assertive">
    <ThemeToggle class="fixed right-5 top-5 z-20 bg-white shadow-sm" />
    <section class="page-card max-w-lg p-10 text-center">
      <p class="text-xs font-semibold uppercase tracking-widest text-brand">Unexpected Error</p>
      <h1 class="mt-3 text-2xl font-bold text-navy">Something went wrong</h1>
      <p class="mt-3 text-sm text-gray-500">{{ fatalError.message }}</p>
      <div class="mt-7 flex flex-wrap items-center justify-center gap-3">
        <button type="button" class="btn-primary justify-center" @click="retryView">
          Try again
        </button>
        <button type="button" class="btn-secondary justify-center" @click="reloadPage">
          Reload page
        </button>
      </div>
      <p class="mt-5 text-xs text-gray-500">
        <RouterLink :to="fallbackDestination" class="font-semibold text-brand hover:underline" @click="retryView">
          {{ currentUser ? 'Return to dashboard' : 'Return to sign in' }}
        </RouterLink>
      </p>
    </section>
  </main>
  <RouterView v-else />
</template>
