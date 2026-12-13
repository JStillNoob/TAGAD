<template>
  <AuthShell wide accent="Create your teacher account" description="Join your organization using the code provided by your administrator.">
        <form class="login-card" @submit.prevent="handleSubmit">
          <div class="mb-6">
            <h2 class="text-2xl font-bold mb-1 text-navy">Create Account</h2>
            <p class="text-sm text-gray-400">All fields are required.</p>
          </div>

          <div class="grid sm:grid-cols-2 gap-4">
            <FormField v-model="form.first_name" label="First Name" name="first_name" autocomplete="given-name" :error="errorFor('first_name')" />
            <FormField v-model="form.last_name" label="Last Name" name="last_name" autocomplete="family-name" :error="errorFor('last_name')" />
            <FormField v-model="form.username" label="Username" name="username" autocomplete="username" :error="errorFor('username')" />
            <FormField v-model="form.email" label="Email Address" name="email" type="email" autocomplete="email" :error="errorFor('email')" />
          </div>

          <div class="mt-4">
            <FormField v-model="form.organization_code" label="Organization Code" name="organization_code" autocomplete="off" :error="errorFor('organization_code')" />
          </div>

          <div class="grid sm:grid-cols-2 gap-4 mt-4">
            <FormField v-model="form.password" label="Password" name="password" type="password" autocomplete="new-password" :error="errorFor('password')" />
            <FormField v-model="form.password_confirmation" label="Confirm Password" name="password_confirmation" type="password" autocomplete="new-password" :error="errorFor('password_confirmation')" />
          </div>
          <p class="mt-2 text-xs text-gray-400">
            Use at least 12 characters. Avoid common, numeric-only, or personal passwords.
          </p>

          <div class="mt-4">
            <label for="register-consent" class="flex items-start gap-2.5 text-xs text-gray-600 cursor-pointer">
              <input
                id="register-consent"
                v-model="acceptedTerms"
                type="checkbox"
                class="mt-0.5 h-4 w-4 rounded border-gray-300 flex-shrink-0"
                :aria-invalid="Boolean(consentError)"
                :aria-describedby="consentError ? 'register-consent-error' : undefined"
                @change="consentError = ''"
              />
              <span>
                I agree to the
                <RouterLink to="/terms" class="font-semibold text-brand hover:underline">Terms of Service &amp; Billing Policy</RouterLink>
                and acknowledge the
                <RouterLink to="/privacy" class="font-semibold text-brand hover:underline">Privacy Policy</RouterLink>
                (RA 10173 institutional classroom privacy notice).
              </span>
            </label>
            <p v-if="consentError" id="register-consent-error" class="mt-1.5 text-xs text-red-600" role="alert">
              {{ consentError }}
            </p>
          </div>

          <TurnstileWidget
            ref="turnstileRef"
            v-model="turnstileToken"
            v-model:enabled="turnstileEnabled"
          />

          <p v-if="errorMessage" class="mt-4 text-sm text-red-600" role="alert">
            {{ errorMessage }}
          </p>

          <button type="submit" class="btn-primary w-full justify-center mt-6" :disabled="submitting">
            {{ submitting ? 'Creating account…' : 'Create Account' }}
          </button>

          <div class="auth-footer-link text-center mt-5 text-sm text-gray-500">
            Already have an account?
            <RouterLink to="/login" class="font-medium text-brand">Sign in</RouterLink>
          </div>
        </form>
  </AuthShell>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import FormField from '../components/FormField.vue'
import AuthShell from '../components/AuthShell.vue'
import TurnstileWidget from '../components/TurnstileWidget.vue'
import { register } from '../auth'

const router = useRouter()
const form = reactive({
  first_name: '',
  last_name: '',
  username: '',
  email: '',
  organization_code: '',
  password: '',
  password_confirmation: '',
})
const submitting = ref(false)
const acceptedTerms = ref(false)
const consentError = ref('')
const errorMessage = ref('')
const fieldErrors = ref({})
const turnstileRef = ref(null)
const turnstileToken = ref('')
const turnstileEnabled = ref(false)

function errorFor(field) {
  const error = fieldErrors.value[field]
  return Array.isArray(error) ? error.join(' ') : error || ''
}

async function handleSubmit() {
  if (submitting.value) return
  if (!acceptedTerms.value) {
    consentError.value = 'Please agree to the Terms of Service and Privacy Policy before creating your account.'
    document.getElementById('register-consent')?.focus()
    return
  }
  if (turnstileEnabled.value && !turnstileToken.value) {
    errorMessage.value = 'Please complete the human verification check.'
    return
  }
  submitting.value = true
  consentError.value = ''
  errorMessage.value = ''
  fieldErrors.value = {}
  try {
    const payload = turnstileToken.value
      ? { ...form, turnstile_token: turnstileToken.value }
      : { ...form }
    await register(payload)
    await router.replace({ path: '/login', query: { registered: '1' } })
  } catch (error) {
    fieldErrors.value = error.fields || {}
    errorMessage.value = error.message
    turnstileRef.value?.reset()
  } finally {
    submitting.value = false
  }
}
</script>
