<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import AddressAutocompleteField from '../components/AddressAutocompleteField.vue'
import PhoneInputField from '../components/PhoneInputField.vue'
import AppLayout from '../layouts/AppLayout.vue'
import { fetchCurrentUser } from '../auth'
import { validateEmailAddress, validatePhoneNumber } from '../formControls'
import { changePassword, fetchSettings, updateOrganization, updateProfile } from '../settings'

const loading = ref(true)
const loadError = ref('')
const activeTab = ref('profile')
const user = ref(null)
const organization = ref(null)
const canEditOrganization = ref(false)
const editingProfile = ref(false)
const editingOrganization = ref(false)
const profilePending = ref(false)
const organizationPending = ref(false)
const passwordPending = ref(false)
const profileMessage = ref('')
const organizationMessage = ref('')
const passwordMessage = ref('')
const profileError = ref('')
const organizationError = ref('')
const passwordError = ref('')
const profileErrors = ref({})
const organizationErrors = ref({})
const passwordErrors = ref({})

const profileForm = reactive({ first_name: '', middle_name: '', last_name: '', email: '', contact_no: '' })
const organizationForm = reactive({ address: '', contact_email: '', contact_no: '' })
const passwordForm = reactive({ current_password: '', new_password: '', password_confirmation: '' })

const displayName = computed(() => {
  if (!user.value) return 'User'
  return [user.value.first_name, user.value.last_name].filter(Boolean).join(' ') || user.value.username
})
const initials = computed(() => displayName.value.split(' ').map(part => part[0]).join('').slice(0, 2).toUpperCase())
const passwordChecks = computed(() => {
  const password = passwordForm.new_password
  return [
    { label: 'At least 12 characters', met: password.length >= 12 },
    { label: 'One uppercase letter', met: /[A-Z]/.test(password) },
    { label: 'One lowercase letter', met: /[a-z]/.test(password) },
    { label: 'One number', met: /[0-9]/.test(password) },
    { label: 'One symbol', met: /[^A-Za-z0-9]/.test(password) },
    { label: 'Passwords match', met: Boolean(password) && password === passwordForm.password_confirmation },
  ]
})
const passwordReady = computed(() => Boolean(passwordForm.current_password) && passwordChecks.value.every(check => check.met))
const passwordDisabledReason = computed(() => {
  if (passwordPending.value || passwordReady.value) return ''
  if (!passwordForm.current_password) return 'Enter your current password and satisfy every requirement to continue.'
  const remaining = passwordChecks.value.filter(check => !check.met).length
  return `Complete ${remaining} remaining password requirement${remaining === 1 ? '' : 's'} to continue.`
})

function firstError(errors, field) {
  const value = errors.value?.[field]
  return Array.isArray(value) ? value[0] : value || ''
}

async function focusFirstInvalid(formName) {
  await nextTick()
  document.querySelector(`[data-settings-form="${formName}"] [aria-invalid="true"]`)?.focus()
}

function fillProfileForm() {
  if (!user.value) return
  for (const field of Object.keys(profileForm)) profileForm[field] = user.value[field] || ''
}

function fillOrganizationForm() {
  if (!organization.value) return
  for (const field of Object.keys(organizationForm)) organizationForm[field] = organization.value[field] || ''
}

function formatDate(value) {
  return value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value)) : '—'
}

async function loadSettings() {
  loading.value = true
  loadError.value = ''
  try {
    const response = await fetchSettings()
    user.value = response.user
    organization.value = response.organization
    canEditOrganization.value = response.can_edit_organization
    fillProfileForm()
    fillOrganizationForm()
  } catch (error) {
    loadError.value = error.message || 'Unable to load settings.'
  } finally {
    loading.value = false
  }
}

function cancelProfile() {
  fillProfileForm()
  profileErrors.value = {}
  profileError.value = ''
  profileMessage.value = ''
  editingProfile.value = false
}

async function saveProfile() {
  if (profilePending.value) return
  profileErrors.value = {}
  profileError.value = ''
  profileMessage.value = ''

  const clientErrors = {}
  const emailIssue = validateEmailAddress(profileForm.email)
  if (emailIssue) clientErrors.email = emailIssue
  const phoneIssue = validatePhoneNumber(profileForm.contact_no)
  if (phoneIssue) clientErrors.contact_no = phoneIssue
  if (Object.keys(clientErrors).length) {
    profileErrors.value = clientErrors
    await focusFirstInvalid('profile')
    return
  }

  profilePending.value = true
  try {
    user.value = await updateProfile(profileForm)
    await fetchCurrentUser({ force: true })
    profileMessage.value = `Profile saved for ${displayName.value}.`
    editingProfile.value = false
  } catch (error) {
    profileErrors.value = error.fields || {}
    if (!Object.keys(profileErrors.value).length) {
      profileError.value = error.message || 'Unable to save profile.'
    }
    await focusFirstInvalid('profile')
  } finally {
    profilePending.value = false
  }
}

function cancelOrganization() {
  fillOrganizationForm()
  organizationErrors.value = {}
  organizationError.value = ''
  organizationMessage.value = ''
  editingOrganization.value = false
}

async function saveOrganization() {
  if (organizationPending.value) return
  organizationErrors.value = {}
  organizationError.value = ''
  organizationMessage.value = ''

  const clientErrors = {}
  const emailIssue = validateEmailAddress(organizationForm.contact_email)
  if (emailIssue) clientErrors.contact_email = emailIssue
  const phoneIssue = validatePhoneNumber(organizationForm.contact_no)
  if (phoneIssue) clientErrors.contact_no = phoneIssue
  if (Object.keys(clientErrors).length) {
    organizationErrors.value = clientErrors
    await focusFirstInvalid('organization')
    return
  }

  organizationPending.value = true
  try {
    organization.value = await updateOrganization(organizationForm)
    organizationMessage.value = `Organization details saved for ${organization.value.organization_name}.`
    editingOrganization.value = false
  } catch (error) {
    organizationErrors.value = error.fields || {}
    if (!Object.keys(organizationErrors.value).length) {
      organizationError.value = error.message || 'Unable to save organization details.'
    }
    await focusFirstInvalid('organization')
  } finally {
    organizationPending.value = false
  }
}

async function savePassword() {
  if (passwordPending.value || !passwordReady.value) return
  passwordPending.value = true
  passwordErrors.value = {}
  passwordError.value = ''
  passwordMessage.value = ''
  try {
    await changePassword(passwordForm)
    passwordForm.current_password = ''
    passwordForm.new_password = ''
    passwordForm.password_confirmation = ''
    passwordMessage.value = 'Password changed successfully. You remain signed in.'
  } catch (error) {
    passwordErrors.value = error.fields || {}
    if (!Object.keys(passwordErrors.value).length) {
      passwordError.value = error.message || 'Unable to change password.'
    }
    await focusFirstInvalid('password')
  } finally {
    passwordPending.value = false
  }
}

onMounted(loadSettings)
</script>

<template>
  <AppLayout page-title="Settings">
    <div class="space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Settings</h1>
          <p>Manage your account profile, organization details, and password security.</p>
        </div>
        <img src="/illustrations/administrators.webp" width="1536" height="1024" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <div v-if="loading" class="page-card p-10 text-center text-sm text-gray-400" role="status">Loading settings…</div>
      <div v-else-if="loadError" class="page-card p-10 text-center">
        <p class="text-sm text-red-600" role="alert">{{ loadError }}</p>
        <button class="btn-secondary mt-4" @click="loadSettings">Try again</button>
      </div>

      <template v-else>
        <section class="page-card overflow-hidden" aria-label="Account settings">
          <div class="classes-section-switcher border-b border-gray-200 px-4 py-3">
            <div class="classes-section-tabs" role="tablist" aria-label="Settings sections">
              <button type="button" role="tab" :aria-selected="activeTab === 'profile'" :class="{ active: activeTab === 'profile' }" @click="activeTab = 'profile'">Profile</button>
              <button v-if="organization" type="button" role="tab" :aria-selected="activeTab === 'organization'" :class="{ active: activeTab === 'organization' }" @click="activeTab = 'organization'">Organization</button>
              <button type="button" role="tab" :aria-selected="activeTab === 'security'" :class="{ active: activeTab === 'security' }" @click="activeTab = 'security'">Security</button>
            </div>
          </div>

          <div v-if="activeTab === 'profile'" class="p-6" role="tabpanel" aria-label="User profile">
            <div class="flex flex-wrap items-center justify-between gap-3 mb-5">
              <div>
                <h2 class="text-base font-semibold text-navy">User Profile</h2>
                <p class="text-xs text-gray-400 mt-1">Your personal account information</p>
              </div>
              <button v-if="!editingProfile" type="button" class="btn-secondary" @click="editingProfile = true; profileMessage = ''">Edit profile</button>
            </div>

            <div class="flex items-center gap-3 mb-6 max-w-3xl">
              <div class="w-12 h-12 rounded-full flex items-center justify-center text-white text-sm font-bold bg-brand">{{ initials }}</div>
              <div>
                <p class="text-sm font-semibold text-navy">{{ displayName }}</p>
                <p class="text-xs text-gray-400">{{ user.role_label }} · @{{ user.username }}</p>
              </div>
              <span class="badge-engaged ml-auto">{{ user.status_label }}</span>
            </div>

            <dl v-if="!editingProfile" class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-5 max-w-3xl border-t border-gray-200 pt-5">
              <div>
                <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Full name</dt>
                <dd class="mt-1 text-sm font-medium text-navy">{{ [profileForm.first_name, profileForm.middle_name, profileForm.last_name].filter(Boolean).join(' ') || 'Not set' }}</dd>
              </div>
              <div>
                <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Username</dt>
                <dd class="mt-1 text-sm font-medium text-navy">@{{ user.username }}</dd>
              </div>
              <div>
                <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Email address</dt>
                <dd class="mt-1 text-sm font-medium text-navy">{{ profileForm.email || 'Not set' }}</dd>
              </div>
              <div>
                <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Contact number</dt>
                <dd class="mt-1 text-sm font-medium text-navy">{{ profileForm.contact_no || 'Not set' }}</dd>
              </div>
            </dl>

            <form v-else data-settings-form="profile" novalidate class="grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-3xl border-t border-gray-200 pt-5" @submit.prevent="saveProfile">
              <label v-for="field in [
                ['first_name', 'First name'], ['middle_name', 'Middle name'], ['last_name', 'Last name'],
                ['email', 'Email address'],
              ]" :key="field[0]" class="app-dialog-field" :class="field[0] === 'email' ? 'sm:col-span-2' : ''">
                <span>{{ field[1] }}</span>
                <input v-model.trim="profileForm[field[0]]" :id="`profile-${field[0]}`" :type="field[0] === 'email' ? 'email' : 'text'" :maxlength="field[0] === 'middle_name' ? 50 : field[0] === 'email' ? 254 : 150" :aria-invalid="Boolean(firstError(profileErrors, field[0]))" :aria-describedby="firstError(profileErrors, field[0]) ? `profile-${field[0]}-error` : undefined" class="app-dialog-input">
                <span v-if="firstError(profileErrors, field[0])" :id="`profile-${field[0]}-error`" class="app-field-error">{{ firstError(profileErrors, field[0]) }}</span>
              </label>
              <div class="app-dialog-field sm:col-span-2">
                <label for="profile-contact_no">Contact number</label>
                <PhoneInputField
                  id="profile-contact_no"
                  v-model="profileForm.contact_no"
                  :disabled="profilePending"
                  :invalid="Boolean(firstError(profileErrors, 'contact_no'))"
                  :describedby="firstError(profileErrors, 'contact_no') ? 'profile-contact_no-error' : undefined"
                  @update:model-value="delete profileErrors.contact_no"
                />
                <span v-if="firstError(profileErrors, 'contact_no')" id="profile-contact_no-error" class="app-field-error">{{ firstError(profileErrors, 'contact_no') }}</span>
              </div>
              <div class="sm:col-span-2 flex justify-end gap-2 pt-2">
                <button type="button" class="btn-secondary" :disabled="profilePending" @click="cancelProfile">Cancel</button>
                <button type="submit" class="btn-primary disabled:opacity-50" :disabled="profilePending">{{ profilePending ? 'Saving…' : 'Save profile' }}</button>
              </div>
            </form>
            <p v-if="profileError" class="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">{{ profileError }}</p>
            <p v-if="profileMessage" class="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800" role="status" aria-live="polite">{{ profileMessage }}</p>
          </div>

          <div v-else-if="activeTab === 'organization' && organization" class="p-6" role="tabpanel" aria-label="Organization profile">
            <div class="flex flex-wrap items-center justify-between gap-3 mb-5">
              <div>
                <h2 class="text-base font-semibold text-navy">Organization Profile</h2>
                <p class="text-xs text-gray-400 mt-1">Organization identity and contact details</p>
              </div>
              <button v-if="canEditOrganization && !editingOrganization" type="button" class="btn-secondary" @click="editingOrganization = true; organizationMessage = ''">Edit organization</button>
            </div>

            <div class="flex items-center justify-between gap-3 mb-6 max-w-3xl">
              <div>
                <p class="text-sm font-semibold text-navy">{{ organization.organization_name }}</p>
                <p class="text-xs text-gray-400 mt-1">{{ organization.organization_code }} · Registered {{ formatDate(organization.created_at) }}</p>
              </div>
              <span class="badge-engaged">{{ organization.status_label }}</span>
            </div>

            <div v-if="!editingOrganization" class="max-w-3xl border-t border-gray-200 pt-5">
              <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-5">
                <div class="sm:col-span-2">
                  <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Address</dt>
                  <dd class="mt-1 text-sm font-medium text-navy">{{ organizationForm.address || 'Not set' }}</dd>
                </div>
                <div>
                  <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Contact email</dt>
                  <dd class="mt-1 text-sm font-medium text-navy">{{ organizationForm.contact_email || 'Not set' }}</dd>
                </div>
                <div>
                  <dt class="text-xs font-semibold uppercase tracking-wide text-gray-400">Contact number</dt>
                  <dd class="mt-1 text-sm font-medium text-navy">{{ organizationForm.contact_no || 'Not set' }}</dd>
                </div>
              </dl>
              <p v-if="!canEditOrganization" class="mt-5 text-xs text-gray-400">Managed by your organization administrator.</p>
            </div>

            <form v-else data-settings-form="organization" novalidate class="space-y-4 max-w-2xl border-t border-gray-200 pt-5" @submit.prevent="saveOrganization">
              <div class="app-dialog-field">
                <label for="organization-address">Address</label>
                <AddressAutocompleteField
                  id="organization-address"
                  v-model="organizationForm.address"
                  :maxlength="255"
                  :disabled="organizationPending"
                  :invalid="Boolean(firstError(organizationErrors, 'address'))"
                  :describedby="firstError(organizationErrors, 'address') ? 'organization-address-error' : undefined"
                />
                <span v-if="firstError(organizationErrors, 'address')" id="organization-address-error" class="app-field-error">{{ firstError(organizationErrors, 'address') }}</span>
              </div>
              <label class="app-dialog-field">
                <span>Contact email</span>
                <input id="organization-contact_email" v-model.trim="organizationForm.contact_email" type="email" maxlength="100" placeholder="admin@school.edu.ph" :aria-invalid="Boolean(firstError(organizationErrors, 'contact_email'))" :aria-describedby="firstError(organizationErrors, 'contact_email') ? 'organization-contact_email-error' : undefined" class="app-dialog-input" @input="delete organizationErrors.contact_email">
                <span v-if="firstError(organizationErrors, 'contact_email')" id="organization-contact_email-error" class="app-field-error">{{ firstError(organizationErrors, 'contact_email') }}</span>
              </label>
              <div class="app-dialog-field">
                <label for="organization-contact_no">Contact number</label>
                <PhoneInputField
                  id="organization-contact_no"
                  v-model="organizationForm.contact_no"
                  :disabled="organizationPending"
                  :invalid="Boolean(firstError(organizationErrors, 'contact_no'))"
                  :describedby="firstError(organizationErrors, 'contact_no') ? 'organization-contact_no-error' : undefined"
                  @update:model-value="delete organizationErrors.contact_no"
                />
                <span v-if="firstError(organizationErrors, 'contact_no')" id="organization-contact_no-error" class="app-field-error">{{ firstError(organizationErrors, 'contact_no') }}</span>
              </div>
              <div class="flex justify-end gap-2 pt-2">
                <button type="button" class="btn-secondary" :disabled="organizationPending" @click="cancelOrganization">Cancel</button>
                <button type="submit" class="btn-primary disabled:opacity-50" :disabled="organizationPending">{{ organizationPending ? 'Saving…' : 'Save organization' }}</button>
              </div>
            </form>
            <p v-if="organizationError" class="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">{{ organizationError }}</p>
            <p v-if="organizationMessage" class="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800" role="status" aria-live="polite">{{ organizationMessage }}</p>
          </div>

          <div v-else class="p-6" role="tabpanel" aria-label="Change password">
            <div class="mb-5">
              <h2 class="text-base font-semibold text-navy">Change Password</h2>
              <p class="text-xs text-gray-400 mt-1">Confirm your current password and meet every requirement below</p>
            </div>
            <form data-settings-form="password" class="grid grid-cols-1 lg:grid-cols-2 gap-6" @submit.prevent="savePassword">
              <div class="space-y-4">
                <label class="block text-xs font-medium text-gray-600">Current password
                  <input id="current-password" v-model="passwordForm.current_password" type="password" autocomplete="current-password" required :aria-invalid="Boolean(firstError(passwordErrors, 'current_password'))" :aria-describedby="firstError(passwordErrors, 'current_password') ? 'current-password-error' : undefined" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-brand">
                  <span v-if="firstError(passwordErrors, 'current_password')" id="current-password-error" class="block mt-1 text-xs text-red-600">{{ firstError(passwordErrors, 'current_password') }}</span>
                </label>
                <label class="block text-xs font-medium text-gray-600">New password
                  <input id="new-password" v-model="passwordForm.new_password" type="password" autocomplete="new-password" required :aria-invalid="Boolean(firstError(passwordErrors, 'new_password'))" :aria-describedby="firstError(passwordErrors, 'new_password') ? 'new-password-error' : undefined" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-brand">
                  <span v-if="firstError(passwordErrors, 'new_password')" id="new-password-error" class="block mt-1 text-xs text-red-600">{{ firstError(passwordErrors, 'new_password') }}</span>
                </label>
                <label class="block text-xs font-medium text-gray-600">Confirm new password
                  <input id="password-confirmation" v-model="passwordForm.password_confirmation" type="password" autocomplete="new-password" required :aria-invalid="Boolean(firstError(passwordErrors, 'password_confirmation'))" :aria-describedby="firstError(passwordErrors, 'password_confirmation') ? 'password-confirmation-error' : undefined" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-brand">
                  <span v-if="firstError(passwordErrors, 'password_confirmation')" id="password-confirmation-error" class="block mt-1 text-xs text-red-600">{{ firstError(passwordErrors, 'password_confirmation') }}</span>
                </label>
              </div>

              <div class="flex flex-col justify-between border-t border-gray-200 pt-5 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
                <div>
                  <p class="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-3">Password requirements</p>
                  <ul class="space-y-2.5">
                    <li v-for="check in passwordChecks" :key="check.label" class="flex items-center gap-2.5 text-sm" :class="check.met ? 'text-emerald-600' : 'text-gray-400'">
                      <span class="w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold" :class="check.met ? 'bg-emerald-100' : 'bg-gray-100'">{{ check.met ? '✓' : '·' }}</span>
                      {{ check.label }}
                    </li>
                  </ul>
                  <p class="mt-4 text-xs text-gray-400">Common passwords or passwords too similar to your personal details are rejected automatically.</p>
                </div>
                <div class="mt-5">
                  <button
                    type="submit"
                    class="btn-primary w-full justify-center disabled:opacity-50"
                    :disabled="passwordPending || !passwordReady"
                    :aria-describedby="passwordDisabledReason ? 'password-disabled-hint' : undefined"
                  >
                    {{ passwordPending ? 'Changing…' : 'Change password' }}
                  </button>
                  <p v-if="passwordDisabledReason" id="password-disabled-hint" class="mt-2 text-xs text-gray-500">
                    {{ passwordDisabledReason }}
                  </p>
                  <p v-if="passwordError" class="mt-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700" role="alert">{{ passwordError }}</p>
                  <p v-if="passwordMessage" class="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800" role="status" aria-live="polite">{{ passwordMessage }}</p>
                </div>
              </div>
            </form>
          </div>
        </section>

        <section class="page-card p-6" aria-labelledby="privacy-deletion-title">
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h3 id="privacy-deletion-title" class="text-sm font-semibold text-navy">Data Privacy &amp; Deletion (RA 10173)</h3>
              <p class="mt-1 text-xs text-gray-500">
                Classroom video is processed only in local edge workstation RAM and never uploaded. Default retention windows are 30 days for failed uploads, 180 days for anonymized engagement summaries and system logs, and 365 days for generated reports.
              </p>
            </div>
            <div class="flex flex-wrap gap-2 flex-shrink-0">
              <RouterLink to="/privacy" class="btn-secondary min-h-11 px-4 py-2 text-xs">Privacy Policy</RouterLink>
              <RouterLink to="/terms" class="btn-secondary min-h-11 px-4 py-2 text-xs">Terms &amp; Refund Policy</RouterLink>
            </div>
          </div>
          <div class="mt-4 border-t border-gray-200 pt-4 text-xs text-gray-600 space-y-1.5">
            <p class="font-semibold text-gray-900">Account deactivation &amp; data erasure requests</p>
            <p v-if="user?.role === 'teacher' || user?.role === 'it_admin'">
              To deactivate your account or request deletion of your personal profile under RA 10173, contact your Organization Administrator. Completed classroom analytics remain anonymized and contain no student identities.
            </p>
            <p v-else-if="user?.role === 'org_admin'">
              You can deactivate teacher and IT administrator accounts in User Management or archive classrooms, presentations, and sessions anytime. For full institutional data deletion under RA 10173, email
              <a href="mailto:support@tagad.edu.ph" class="font-semibold text-[var(--primary-dark)] hover:underline">support@tagad.edu.ph</a>.
            </p>
            <p v-else>
              Platform Administrators can archive organizations in Organizations and process verified institutional data erasure requests sent to
              <a href="mailto:support@tagad.edu.ph" class="font-semibold text-[var(--primary-dark)] hover:underline">support@tagad.edu.ph</a>.
            </p>
          </div>
        </section>
      </template>
    </div>
  </AppLayout>
</template>
