<script setup>
import { nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import AddressAutocompleteField from '../components/AddressAutocompleteField.vue'
import AppConfirmDialog from '../components/AppConfirmDialog.vue'
import AppDialog from '../components/AppDialog.vue'
import PhoneInputField from '../components/PhoneInputField.vue'
import AppLayout from '../layouts/AppLayout.vue'
import PaginationControls from '../components/PaginationControls.vue'
import { validateEmailAddress, validatePhoneNumber } from '../formControls'
import { useConfirmation } from '../useConfirmation'
import {
  archiveOrganization,
  createOrganization,
  fetchOrganizations,
  restoreOrganization,
  updateOrganization,
} from '../userManagement'

const organizations = ref([])
const organizationCount = ref(0)
const page = ref(1)
const pageSize = 20
const lifecycle = ref('active')
const search = ref('')
const loading = ref(true)
const saving = ref(false)
const showForm = ref(false)
const editingId = ref(null)
const pageError = ref('')
const success = ref('')
const formError = ref('')
const fieldErrors = ref({})
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

const blankForm = () => ({
  organization_name: '',
  organization_code: '',
  address: '',
  contact_email: '',
  contact_no: '',
})
const form = reactive(blankForm())

function firstError(field) {
  const value = fieldErrors.value[field]
  return Array.isArray(value) ? value[0] : value || ''
}

function resetForm() {
  Object.assign(form, blankForm())
  editingId.value = null
  formError.value = ''
  fieldErrors.value = {}
}

function openCreate() {
  resetForm()
  showForm.value = true
}

function openEdit(organization) {
  resetForm()
  editingId.value = organization.id
  Object.assign(form, {
    organization_name: organization.organization_name,
    organization_code: organization.organization_code,
    address: organization.address,
    contact_email: organization.contact_email,
    contact_no: organization.contact_no,
  })
  showForm.value = true
}

function closeForm() {
  if (!saving.value) showForm.value = false
}

async function loadOrganizations(requestedPage = page.value) {
  loading.value = true
  pageError.value = ''
  try {
    const data = await fetchOrganizations({
      page: requestedPage,
      search: search.value.trim(),
      lifecycle: lifecycle.value,
    })
    organizations.value = data.results
    organizationCount.value = data.count
    page.value = requestedPage
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

async function saveOrganization() {
  if (saving.value) return
  formError.value = ''
  fieldErrors.value = {}

  const clientErrors = {}
  if (!form.organization_name.trim()) clientErrors.organization_name = 'Organization name is required.'
  if (!form.organization_code.trim()) clientErrors.organization_code = 'Organization code is required.'
  const emailIssue = validateEmailAddress(form.contact_email)
  if (emailIssue) clientErrors.contact_email = emailIssue
  const phoneIssue = validatePhoneNumber(form.contact_no)
  if (phoneIssue) clientErrors.contact_no = phoneIssue
  if (Object.keys(clientErrors).length) {
    fieldErrors.value = clientErrors
    await nextTick()
    document.querySelector('.app-dialog [aria-invalid="true"]')?.focus()
    return
  }

  saving.value = true
  try {
    const editing = Boolean(editingId.value)
    const orgLabel = `${form.organization_name} (${form.organization_code})`
    editing
      ? await updateOrganization(editingId.value, form)
      : await createOrganization(form)
    success.value = editing
      ? `Updated organization ${orgLabel}.`
      : `Created organization ${orgLabel}.`
    showForm.value = false
    await loadOrganizations(1)
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await nextTick()
    document.querySelector('.app-dialog [aria-invalid="true"]')?.focus()
  } finally {
    saving.value = false
  }
}

async function archiveRecord(organization) {
  const confirmed = await requestConfirmation({
    title: 'Archive organization?',
    description: `${organization.organization_name} will be archived. Its users will be unable to sign in until the organization is restored.`,
    confirmLabel: 'Archive organization',
  })
  if (!confirmed) return
  pageError.value = ''
  success.value = ''
  try {
    await archiveOrganization(organization.id)
    success.value = `Archived ${organization.organization_name} (${organization.organization_code}). Users cannot sign in until restored.`
    await loadOrganizations(page.value)
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreRecord(organization) {
  pageError.value = ''
  success.value = ''
  try {
    await restoreOrganization(organization.id)
    success.value = `Restored ${organization.organization_name} (${organization.organization_code}) to active organizations.`
    await loadOrganizations(page.value)
  } catch (error) {
    pageError.value = error.message
  }
}

let filterTimer = null
watch([search, lifecycle], () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => loadOrganizations(1), 250)
})

onMounted(loadOrganizations)
onUnmounted(() => clearTimeout(filterTimer))
</script>

<template>
  <AppLayout page-title="Organizations">
    <div class="platform-management-page space-y-6">
      <section class="app-page-hero platform-management-hero page-card">
        <div class="platform-management-hero-copy">
          <h1>Organizations</h1>
          <p>Manage every institution using TAGAD.</p>
          <button type="button" class="btn-primary" @click="openCreate">
            <span class="text-xl leading-none" aria-hidden="true">+</span> Add Organization
          </button>
        </div>
        <img src="/illustrations/organizations.webp" width="960" height="640" alt="" aria-hidden="true" class="platform-management-hero-art">
      </section>

      <div v-if="pageError" class="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
        <span>{{ pageError }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageError = ''">Dismiss</button>
      </div>
      <div v-if="success" class="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status" aria-live="polite">
        <span>{{ success }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="success = ''">Dismiss</button>
      </div>

      <section class="platform-data-panel page-card" aria-label="Organizations">
        <div class="platform-filter-panel platform-organization-filters" role="group" aria-label="Organization filters">
          <label class="platform-filter-field">
            <span>Search</span>
            <span class="platform-search-field">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></svg>
              <input v-model="search" type="search" placeholder="Name or organization code…" />
            </span>
          </label>
          <label class="platform-filter-field">
            <span>Status</span>
            <select v-model="lifecycle">
              <option value="active">Active</option>
              <option value="archived">Archived</option>
              <option value="all">All</option>
            </select>
          </label>
        </div>

        <div v-if="loading" class="p-10 text-center text-sm text-gray-500">Loading organizations…</div>
        <div v-else-if="!organizations.length" class="p-10 text-center text-sm text-gray-500">No organizations match these filters.</div>
        <div v-else class="platform-table-scroll responsive-data-scroll">
          <table class="platform-data-table responsive-data-table w-full min-w-[780px] text-left text-sm">
            <thead>
              <tr>
                <th>Organization</th>
                <th>Contact</th>
                <th>Status</th>
                <th class="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="organization in organizations" :key="organization.id">
                <td data-label="Organization" data-primary>
                  <div class="platform-record-identity">
                    <span class="platform-record-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m2.5 9 9.5-5 9.5 5-9.5 5-9.5-5Z" /><path d="M6 11v5c3.3 2.8 8.7 2.8 12 0v-5M21.5 9v6" /></svg></span>
                    <span><strong>{{ organization.organization_name }}</strong><small>{{ organization.organization_code }}<template v-if="organization.address"> · {{ organization.address }}</template></small></span>
                  </div>
                </td>
                <td data-label="Contact">
                  <div class="platform-contact-line"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m4 7 8 6 8-6" /></svg><span>{{ organization.contact_email || 'No email set' }}</span></div>
                  <div class="platform-contact-line"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3.5 4 6.5c-1 1 0 5 4 9s8 5 9 4l3-3-4-4-2.5 2.5a16 16 0 0 1-4.5-4.5L11.5 8 7 3.5Z" /></svg><span>{{ organization.contact_no || 'No contact number' }}</span></div>
                </td>
                <td data-label="Status">
                  <span class="platform-status-badge" :class="organization.is_archived ? 'is-inactive' : 'is-active'">
                    {{ organization.is_archived ? 'Archived' : 'Active' }}
                  </span>
                </td>
                <td data-label="Actions" data-actions>
                  <div class="platform-row-actions">
                    <button v-if="!organization.is_archived" type="button" class="platform-action-button" @click="openEdit(organization)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20ZM13.5 7.5l3 3" /></svg>Edit</button>
                    <button v-if="!organization.is_archived" type="button" class="platform-action-button is-alert" @click="archiveRecord(organization)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="8" width="16" height="12" rx="2" /><path d="M3 4h18v4H3zm7 10h4" /></svg>Archive</button>
                    <button v-else type="button" class="platform-action-button" @click="restoreRecord(organization)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 11a8 8 0 1 1 2 6M4 17v-6h6" /></svg>Restore</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls class="platform-pagination" :page="page" :count="organizationCount" :page-size="pageSize" :disabled="loading" @change="loadOrganizations" />
      </section>
    </div>

    <AppDialog
      :open="showForm"
      labelledby="organization-form-title"
      describedby="organization-form-description"
      size="lg"
      panel-class="platform-management-dialog"
      :busy="saving"
      @close="closeForm"
    >
      <form class="app-dialog-form" novalidate @submit.prevent="saveOrganization">
        <div class="app-dialog-header">
          <div class="app-dialog-heading">
            <h2 id="organization-form-title" class="app-dialog-title">{{ editingId ? 'Edit Organization' : 'Add Organization' }}</h2>
            <p id="organization-form-description" class="app-dialog-subtitle">Fields marked with * are required.</p>
          </div>
          <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close organization form" :disabled="saving" @click="closeForm">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
          </button>
        </div>

        <div class="app-dialog-body grid gap-4 sm:grid-cols-2">
          <div v-if="formError" class="app-dialog-error sm:col-span-2" role="alert">{{ formError }}</div>
          <label class="app-dialog-field">
            <span>Organization name *</span>
            <input
              id="organization-name"
              v-model.trim="form.organization_name"
              required
              maxlength="150"
              placeholder="e.g. St. Claire Institute"
              :aria-invalid="Boolean(firstError('organization_name'))"
              :aria-describedby="firstError('organization_name') ? 'organization-name-error' : undefined"
              class="app-dialog-input"
              @input="delete fieldErrors.organization_name"
            />
            <span v-if="firstError('organization_name')" id="organization-name-error" class="app-field-error">{{ firstError('organization_name') }}</span>
          </label>
          <label class="app-dialog-field">
            <span>Organization code *</span>
            <input
              id="organization-code"
              v-model.trim="form.organization_code"
              required
              maxlength="20"
              placeholder="e.g. SCI-MAIN"
              :aria-invalid="Boolean(firstError('organization_code'))"
              :aria-describedby="firstError('organization_code') ? 'organization-code-error' : undefined"
              class="app-dialog-input uppercase"
              @input="delete fieldErrors.organization_code"
            />
            <span v-if="firstError('organization_code')" id="organization-code-error" class="app-field-error">{{ firstError('organization_code') }}</span>
          </label>
          <div class="app-dialog-field sm:col-span-2">
            <label for="organization-address">Address</label>
            <AddressAutocompleteField
              id="organization-address"
              v-model="form.address"
              :maxlength="255"
              :disabled="saving"
              :invalid="Boolean(firstError('address'))"
              :describedby="firstError('address') ? 'organization-address-error' : undefined"
            />
            <span v-if="firstError('address')" id="organization-address-error" class="app-field-error">{{ firstError('address') }}</span>
          </div>
          <label class="app-dialog-field">
            <span>Contact email</span>
            <input
              id="organization-contact-email"
              v-model.trim="form.contact_email"
              type="email"
              maxlength="100"
              placeholder="admin@school.edu.ph"
              :aria-invalid="Boolean(firstError('contact_email'))"
              :aria-describedby="firstError('contact_email') ? 'organization-contact-email-error' : undefined"
              class="app-dialog-input"
              @input="delete fieldErrors.contact_email"
            />
            <span v-if="firstError('contact_email')" id="organization-contact-email-error" class="app-field-error">{{ firstError('contact_email') }}</span>
          </label>
          <div class="app-dialog-field">
            <label for="organization-contact-number">Contact number</label>
            <PhoneInputField
              id="organization-contact-number"
              v-model="form.contact_no"
              inputmode="tel"
              :disabled="saving"
              :invalid="Boolean(firstError('contact_no'))"
              :describedby="firstError('contact_no') ? 'organization-contact-number-error' : undefined"
              @update:model-value="delete fieldErrors.contact_no"
            />
            <span v-if="firstError('contact_no')" id="organization-contact-number-error" class="app-field-error">{{ firstError('contact_no') }}</span>
          </div>
        </div>

        <div class="app-dialog-footer">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeForm">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Create Organization') }}</button>
        </div>
      </form>
    </AppDialog>
    <AppConfirmDialog
      :open="Boolean(confirmation)"
      v-bind="confirmation || {}"
      @confirm="acceptConfirmation"
      @cancel="cancelConfirmation"
    />
  </AppLayout>
</template>
