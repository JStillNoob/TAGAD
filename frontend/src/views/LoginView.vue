<template>
  <AuthShell accent="AI Classroom Monitoring System" description="Real-time multimodal descriptive analytics for monitoring classroom engagement.">
          <form class="login-card" @submit.prevent="handleSubmit">
            <div class="login-card-heading">
              <h2>Welcome Back</h2>
              <p>Sign in to start monitoring your classroom.</p>
            </div>

            <p v-if="route.query.registered === '1'" class="mb-5 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-700" role="status">
              Account created successfully. You can sign in now.
            </p>
            <p v-if="route.query.reset === '1'" class="mb-5 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-700" role="status">
              Password reset successfully. Sign in with your new password.
            </p>
            <p v-if="route.query.expired === '1'" class="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="alert">
              Your session expired. Sign in again to continue where you left off.
            </p>

            <div class="login-field">
              <label for="login-identity">Email or Username</label>
              <div class="login-input-wrap">
                <span class="login-field-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="5" width="19" height="14" rx="2" /><path d="m3 7 9 7 9-7" /></svg></span>
                <input id="login-identity" v-model="identity" class="login-input" type="text" placeholder="teacher@university.edu" autocomplete="username" required>
              </div>
            </div>

            <div class="login-field login-password-field">
              <label for="login-password">Password</label>
              <div class="login-input-wrap">
                <span class="login-field-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 1 1 8 0v3" /></svg></span>
                <input id="login-password" v-model="password" class="login-input login-password-input" :type="showPassword ? 'text' : 'password'" placeholder="••••••••" autocomplete="current-password" required>
                <button type="button" class="login-password-toggle" :aria-label="showPassword ? 'Hide password' : 'Show password'" :aria-pressed="showPassword" @click="showPassword = !showPassword">
                  <svg v-if="showPassword" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></svg>
                  <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3 21 21M9.9 5.2A11.7 11.7 0 0 1 12 5c6.5 0 10 7 10 7a14 14 0 0 1-3.1 3.7M6.2 6.2C3.5 8.1 2 12 2 12s3.5 7 10 7c1.6 0 3-.4 4.2-1" /><path d="M10 10a3 3 0 0 0 4 4" /></svg>
                </button>
              </div>
            </div>

            <TurnstileWidget
              ref="turnstileRef"
              v-model="turnstileToken"
              v-model:enabled="turnstileEnabled"
            />

            <p v-if="errorMessage" class="mb-4 text-sm text-red-600" role="alert">{{ errorMessage }}</p>
            <button type="submit" class="btn-primary login-submit" :disabled="submitting">{{ submitting ? 'Signing in…' : 'Sign in' }}</button>
            <div class="login-support-link"><RouterLink to="/forgot-password">Forgot password?</RouterLink></div>
            <div class="login-register-link">Need an account? <RouterLink to="/register">Register</RouterLink></div>
            <div class="mt-4 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs text-gray-500">
              <RouterLink to="/" class="hover:underline">Home</RouterLink>
              <span aria-hidden="true">·</span>
              <RouterLink to="/privacy" class="hover:underline">Privacy Policy</RouterLink>
              <span aria-hidden="true">·</span>
              <RouterLink to="/terms" class="hover:underline">Terms &amp; Refund Policy</RouterLink>
            </div>
          </form>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { login } from '../auth'
import AuthShell from '../components/AuthShell.vue'
import TurnstileWidget from '../components/TurnstileWidget.vue'

const route = useRoute()
const router = useRouter()
const identity = ref('')
const password = ref('')
const showPassword = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const turnstileRef = ref(null)
const turnstileToken = ref('')
const turnstileEnabled = ref(false)

async function handleSubmit() {
  if (submitting.value) return
  if (turnstileEnabled.value && !turnstileToken.value) {
    errorMessage.value = 'Please complete the human verification check.'
    return
  }
  submitting.value = true
  errorMessage.value = ''
  try {
    await login(identity.value, password.value, turnstileToken.value)
    const requestedPath = route.query.redirect
    const destination = typeof requestedPath === 'string'
      && requestedPath.startsWith('/')
      && !requestedPath.startsWith('//')
      ? requestedPath
      : '/dashboard'
    await router.replace(destination)
  } catch (error) {
    errorMessage.value = error.message
    turnstileRef.value?.reset()
  } finally {
    submitting.value = false
  }
}
</script>
