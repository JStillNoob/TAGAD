<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AppConfirmDialog from './AppConfirmDialog.vue'
import AppDialog from './AppDialog.vue'
import { fetchConfigurationOptions } from '../configurationOptions'
import {
  createEdgeStation,
  edgeStationLaunchCommand,
  fetchEdgeStations,
  revokeEdgeStation,
  rotateEdgeStationKey,
  updateEdgeStation,
} from '../edgeStations'
import { useConfirmation } from '../useConfirmation'

const props = defineProps({
  classrooms: { type: Array, default: () => [] },
})

const stations = ref([])
const activeClassrooms = ref([])
const loading = ref(true)
const saving = ref(false)
const pageError = ref('')
const pageSuccess = ref('')
const formError = ref('')
const fieldErrors = ref({})
const revealedKey = ref(null)
const copied = ref(false)
const copiedCommand = ref(false)
const modalOpen = ref(false)
const editingStation = ref(null)
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()

const selectableClassrooms = computed(() => (
  activeClassrooms.value.length
    ? activeClassrooms.value
    : props.classrooms.filter((room) => !room.is_archived)
))
const launchCommand = computed(() => (
  revealedKey.value?.key
    ? edgeStationLaunchCommand(
        revealedKey.value.key,
        typeof window !== 'undefined' ? window.location.origin : '',
      )
    : ''
))

const form = reactive({
  name: '',
  classrooms: [],
  scheduled_enabled: false,
})

function statusLabel(status) {
  return { online: 'Online', offline: 'Offline', inactive: 'Disabled' }[status] || 'Offline'
}

function statusBadgeClass(status) {
  if (status === 'online') return 'bg-emerald-50 text-emerald-700'
  if (status === 'inactive') return 'bg-gray-100 text-gray-600'
  return 'bg-amber-50 text-amber-700'
}

function formatSeen(value) {
  if (!value) return 'Never'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function firstError(field) {
  const value = fieldErrors.value[field]
  return Array.isArray(value) ? value[0] : value
}

async function loadActiveClassrooms() {
  const result = []
  try {
    for (let page = 1; ; page += 1) {
      const data = await fetchConfigurationOptions('classrooms', { page })
      result.push(...(data.results || []))
      if (!data.next) break
    }
    activeClassrooms.value = result
  } catch {
    activeClassrooms.value = []
  }
}

async function loadStations() {
  loading.value = true
  pageError.value = ''
  try {
    const data = await fetchEdgeStations()
    stations.value = data.results || []
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingStation.value = null
  form.name = ''
  form.classrooms = []
  form.scheduled_enabled = false
  formError.value = ''
  fieldErrors.value = {}
  modalOpen.value = true
}

function openEdit(station) {
  editingStation.value = station
  form.name = station.name
  form.classrooms = (station.classrooms || []).map((room) => room.id)
  form.scheduled_enabled = Boolean(station.scheduled_enabled)
  formError.value = ''
  fieldErrors.value = {}
  modalOpen.value = true
}

function closeModal() {
  if (saving.value) return
  modalOpen.value = false
  editingStation.value = null
}

function toggleClassroom(id) {
  const next = new Set(form.classrooms)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  form.classrooms = [...next]
}

async function submitForm() {
  if (saving.value) return
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  pageSuccess.value = ''
  try {
    const payload = {
      name: form.name.trim(),
      classrooms: form.classrooms,
      scheduled_enabled: form.scheduled_enabled,
    }
    if (editingStation.value) {
      await updateEdgeStation(editingStation.value.id, payload)
      pageSuccess.value = `Updated edge station ${payload.name}.`
    } else {
      const created = await createEdgeStation(payload)
      revealedKey.value = { name: created.name, key: created.station_key }
      copied.value = false
      copiedCommand.value = false
      pageSuccess.value = `Registered edge station ${created.name}.`
    }
    modalOpen.value = false
    editingStation.value = null
    await loadStations()
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
  } finally {
    saving.value = false
  }
}

async function handleRotateKey(station) {
  const confirmed = await requestConfirmation({
    title: 'Rotate station key?',
    description: `Generating a new key for ${station.name} will immediately disconnect any camera controller using the previous key.`,
    confirmLabel: 'Rotate key',
  })
  if (!confirmed) return
  pageError.value = ''
  pageSuccess.value = ''
  try {
    const updated = await rotateEdgeStationKey(station.id)
    revealedKey.value = { name: updated.name, key: updated.station_key }
    copied.value = false
    copiedCommand.value = false
    pageSuccess.value = `Rotated station key for ${updated.name}.`
    await loadStations()
  } catch (error) {
    pageError.value = error.message
  }
}

async function handleRevoke(station) {
  const confirmed = await requestConfirmation({
    title: 'Disable station and revoke key?',
    description: `${station.name} will immediately lose access to TAGAD until you rotate its key again.`,
    confirmLabel: 'Disable station',
    tone: 'danger',
  })
  if (!confirmed) return
  pageError.value = ''
  pageSuccess.value = ''
  try {
    await revokeEdgeStation(station.id)
    if (revealedKey.value?.name === station.name) revealedKey.value = null
    pageSuccess.value = `Disabled edge station ${station.name} and revoked its key.`
    await loadStations()
  } catch (error) {
    pageError.value = error.message
  }
}

async function copyKey() {
  if (!revealedKey.value?.key || !navigator?.clipboard) return
  try {
    await navigator.clipboard.writeText(revealedKey.value.key)
    copied.value = true
  } catch {
    copied.value = false
  }
}

async function copyCommand() {
  if (!launchCommand.value || !navigator?.clipboard) return
  try {
    await navigator.clipboard.writeText(launchCommand.value)
    copiedCommand.value = true
  } catch {
    copiedCommand.value = false
  }
}

onMounted(() => {
  loadStations()
  loadActiveClassrooms()
})
</script>

<template>
  <section id="stations-panel" class="classes-panel overflow-hidden" role="tabpanel" aria-labelledby="stations-tab stations-title">
    <div class="classes-panel-heading flex flex-col gap-3 border-b border-gray-200 p-5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h2 id="stations-title" class="font-bold text-gray-900">Edge Stations</h2>
        <p class="mt-1 text-xs text-gray-500">An Edge Station is a classroom laptop running TAGAD’s local camera AI. Only needed when connecting classroom laptops to a cloud TAGAD server (not required for single-laptop local testing).</p>
      </div>
      <button type="button" class="btn-primary justify-center" @click="openCreate">Register Edge Station</button>
    </div>

    <div v-if="pageError" class="mx-5 mt-4 flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
      <span>{{ pageError }}</span>
      <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageError = ''">Dismiss</button>
    </div>
    <div v-if="pageSuccess" class="mx-5 mt-4 flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status" aria-live="polite">
      <span>{{ pageSuccess }}</span>
      <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageSuccess = ''">Dismiss</button>
    </div>

    <div v-if="revealedKey" class="mx-5 mt-4 rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-3" role="status">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-sm font-semibold text-gray-900">One-time station key for {{ revealedKey.name }}</p>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="btn-secondary min-h-11 px-3 py-1.5 text-xs" @click="copyKey">{{ copied ? 'Key copied' : 'Copy key' }}</button>
          <button type="button" class="btn-secondary min-h-11 px-3 py-1.5 text-xs" @click="copyCommand">{{ copiedCommand ? 'Command copied' : 'Copy command' }}</button>
          <button type="button" class="btn-secondary min-h-11 px-3 py-1.5 text-xs" @click="revealedKey = null">Dismiss</button>
        </div>
      </div>
      <code class="block overflow-x-auto rounded-lg border border-indigo-200 bg-white px-3 py-2 text-xs font-mono text-gray-900">{{ revealedKey.key }}</code>
      <div class="space-y-1">
        <p class="text-xs font-semibold text-gray-700">Run this PowerShell command on the classroom laptop:</p>
        <code class="block overflow-x-auto rounded-lg border border-indigo-200 bg-white px-3 py-2 text-xs font-mono text-gray-900">{{ launchCommand }}</code>
      </div>
      <p class="text-xs text-gray-600">For security, this key will not be shown again once dismissed.</p>
    </div>

    <div v-if="loading" class="p-10 text-center text-sm text-gray-500">Loading edge stations…</div>
    <div v-else-if="!stations.length" class="p-10 text-center text-sm text-gray-500">No edge stations registered yet. Register one when you are ready to connect a classroom laptop to a cloud TAGAD server.</div>
    <div v-else class="responsive-data-scroll overflow-x-auto">
      <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
        <thead>
          <tr>
            <th class="px-5 py-3">Station</th>
            <th class="px-5 py-3">Assigned classrooms</th>
            <th class="px-5 py-3">Key</th>
            <th class="px-5 py-3">Status</th>
            <th class="px-5 py-3">Last check-in</th>
            <th class="px-5 py-3 text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="station in stations" :key="station.id">
            <td data-label="Station" data-primary class="px-5 py-4 font-semibold text-gray-900">
              {{ station.name }}
              <span v-if="station.scheduled_enabled" class="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">Scheduled</span>
            </td>
            <td data-label="Assigned classrooms" class="px-5 py-4 text-gray-600">
              <span v-if="station.classrooms && station.classrooms.length">{{ station.classrooms.map((r) => r.room_code).join(', ') }}</span>
              <span v-else>All organization classrooms</span>
            </td>
            <td data-label="Key" class="px-5 py-4 font-mono text-xs text-gray-600">{{ station.key_prefix ? `${station.key_prefix}…` : 'Revoked' }}</td>
            <td data-label="Status" class="px-5 py-4">
              <span :class="statusBadgeClass(station.status)" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">{{ statusLabel(station.status) }}</span>
            </td>
            <td data-label="Last check-in" class="px-5 py-4 text-gray-600">{{ formatSeen(station.last_seen_at) }}</td>
            <td data-label="Actions" data-actions class="px-5 py-4">
              <div class="platform-row-actions">
                <button type="button" class="platform-action-button" @click="openEdit(station)">Edit</button>
                <button type="button" class="platform-action-button" @click="handleRotateKey(station)">Rotate Key</button>
                <button v-if="station.is_active" type="button" class="platform-action-button is-alert" @click="handleRevoke(station)">Disable</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <AppDialog
    :open="modalOpen"
    labelledby="station-form-title"
    size="md"
    panel-class="classes-dialog-panel"
    :busy="saving"
    @close="closeModal"
  >
    <form class="app-dialog-form" @submit.prevent="submitForm">
      <div class="app-dialog-header">
        <div class="app-dialog-heading">
          <h2 id="station-form-title" class="app-dialog-title">{{ editingStation ? 'Edit Processing Station' : 'Register Processing Station' }}</h2>
        </div>
        <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close station dialog" :disabled="saving" @click="closeModal">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
        </button>
      </div>
      <div class="app-dialog-body space-y-5">
        <div v-if="formError" class="app-dialog-error" role="alert">{{ formError }}</div>
        <label class="app-dialog-field">
          <span>Station name *</span>
          <input
            v-model.trim="form.name"
            type="text"
            required
            maxlength="100"
            placeholder="e.g. Room 201 Laptop"
            :aria-invalid="Boolean(firstError('name'))"
            class="app-dialog-input"
          >
          <span v-if="firstError('name')" class="app-field-error">{{ firstError('name') }}</span>
        </label>

        <fieldset class="app-dialog-section space-y-2">
          <legend class="app-dialog-section-title">Assigned classrooms (optional)</legend>
          <p class="app-dialog-hint">Leave unchecked to let this station serve all classrooms in your organization.</p>
          <div v-if="selectableClassrooms.length" class="grid grid-cols-2 gap-x-4 gap-y-1 pt-1">
            <label v-for="room in selectableClassrooms" :key="room.id" class="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm hover:bg-[var(--primary-tint)]">
              <input type="checkbox" :checked="form.classrooms.includes(room.id)" class="h-4 w-4 rounded border-gray-300" @change="toggleClassroom(room.id)">
              <span>{{ room.room_code }}</span>
            </label>
          </div>
          <p v-else class="app-dialog-hint">No active classrooms found yet. Add a classroom first, or leave unchecked to serve all future classrooms.</p>
        </fieldset>

        <label class="app-dialog-section flex min-h-11 cursor-pointer items-center gap-2.5 text-sm font-medium text-gray-700">
          <input v-model="form.scheduled_enabled" type="checkbox" class="h-4 w-4 rounded border-gray-300">
          <span>Enable scheduled class starts on this station</span>
        </label>
      </div>
      <div class="app-dialog-footer">
        <button type="button" class="btn-secondary" :disabled="saving" @click="closeModal">Cancel</button>
        <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : (editingStation ? 'Save Changes' : 'Register Station') }}</button>
      </div>
    </form>
  </AppDialog>

  <AppConfirmDialog
    :open="Boolean(confirmation)"
    v-bind="confirmation || {}"
    @confirm="acceptConfirmation"
    @cancel="cancelConfirmation"
  />
</template>
