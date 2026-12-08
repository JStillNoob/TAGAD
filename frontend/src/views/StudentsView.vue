<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppConfirmDialog from '../components/AppConfirmDialog.vue'
import AppDialog from '../components/AppDialog.vue'
import ClassSchedulePanel from '../components/ClassSchedulePanel.vue'
import EdgeStationsPanel from '../components/EdgeStationsPanel.vue'
import TeacherSchedulePanel from '../components/TeacherSchedulePanel.vue'
import AppLayout from '../layouts/AppLayout.vue'
import PaginationControls from '../components/PaginationControls.vue'
import SearchablePicker from '../components/SearchablePicker.vue'
import { currentUser } from '../auth'
import { fetchConfigurationOptions } from '../configurationOptions'
import { useConfirmation } from '../useConfirmation'
import {
  classroomReadiness,
  createCamera,
  createClassroom,
  createQuickSetup,
  createSubject,
  defaultClassSection,
  deleteCamera,
  deleteClassroom,
  deleteSubject,
  fetchCameras,
  fetchClassManagementOptions,
  fetchClassrooms,
  fetchSubjects,
  orderedClassSections,
  restoreCamera,
  restoreClassroom,
  restoreSubject,
  updateClassroom,
  updateCamera,
  updateSubject,
} from '../classManagement'

const route = useRoute()
const router = useRouter()

const classrooms = ref([])
const classroomCount = ref(0)
const classroomPage = ref(1)
const pageSize = 20
const subjects = ref([])
const subjectCount = ref(0)
const subjectPage = ref(1)
const subjectPageLoading = ref(false)
const cameras = ref([])
const cameraCount = ref(0)
const cameraPage = ref(1)
const cameraPageLoading = ref(false)
const options = ref({ camera_positions: [], camera_statuses: [], summary: {} })
const loading = ref(true)
const saving = ref(false)
const pageError = ref('')
const formError = ref('')
const fieldErrors = ref({})
const search = ref('')
const lifecycleFilter = ref('active')
const canManage = computed(() => ['system_admin', 'org_admin'].includes(currentUser.value?.role))
const isSystemAdmin = computed(() => currentUser.value?.role === 'system_admin')
const canSchedule = computed(() => currentUser.value?.role === 'org_admin')
const isTeacher = computed(() => currentUser.value?.role === 'teacher')
const activeSection = ref(defaultClassSection({
  canManage: canManage.value,
  canSchedule: canSchedule.value,
  requestedSection: typeof route.query.section === 'string' ? route.query.section : '',
}))
const modal = ref(null)
const editingId = ref(null)
const quickClassroomDetails = ref(null)
const subjectClassroomOrganization = ref('')
const { confirmation, requestConfirmation, acceptConfirmation, cancelConfirmation } = useConfirmation()
let classroomSearchTimer = null

const classroomForm = reactive({ organization: '', room_code: '', building: '', capacity: '' })
const subjectForm = reactive({ subject_code: '', subject_name: '', classroom: '', teacher: '' })
const cameraForm = reactive({ classroom: '', camera_name: '', ip_address: '', position: 'front', status: 'active' })
const quickForm = reactive({
  mode: 'new',
  classroom_id: '',
  organization: '',
  room_code: '',
  building: '',
  capacity: '',
  cameras: [],
  include_subject: true,
  subject_code: '',
  subject_name: '',
  teacher: '',
})

const sections = computed(() => orderedClassSections({
  canManage: canManage.value,
  canSchedule: canSchedule.value,
  counts: {
    classrooms: classroomCount.value,
    cameras: cameraCount.value,
    subjects: subjectCount.value,
  },
}))
const setupSteps = computed(() => [
  {
    step: 1,
    section: 'classrooms',
    label: 'Classrooms',
    done: classroomCount.value > 0,
    note: classroomCount.value > 0 ? `${classroomCount.value} configured` : 'Add rooms first',
  },
  {
    step: 2,
    section: 'cameras',
    label: 'Cameras',
    done: cameraCount.value > 0,
    note: cameraCount.value > 0 ? `${cameraCount.value} configured` : 'Assign room IPs',
  },
  {
    step: 3,
    section: 'subjects',
    label: canSchedule.value ? 'Subjects or Schedule' : 'Subjects',
    done: subjectCount.value > 0,
    note: subjectCount.value > 0 ? `${subjectCount.value} assigned` : 'Assign teachers',
  },
  ...(canSchedule.value
    ? [{
        step: 4,
        section: 'stations',
        label: 'Edge Stations',
        done: false,
        optional: true,
        note: 'Optional for local mode',
      }]
    : []),
])
const isEditing = computed(() => editingId.value !== null)
const totalCapacity = computed(() => options.value.summary?.capacity || 0)
const filteredSubjects = computed(() => subjects.value)
const filteredClassrooms = computed(() => classrooms.value)
const modalLabelId = computed(() => ({
  quick: 'quick-setup-title',
  classroom: 'classroom-form-title',
  subject: 'subject-form-title',
  camera: 'camera-form-title',
})[modal.value] || 'class-management-dialog-title')
const modalDescriptionId = computed(() => modal.value === 'quick' ? 'quick-setup-description' : '')
const modalPanelClass = computed(() => modal.value === 'quick'
  ? 'classes-dialog-panel classes-dialog-panel-wide'
  : 'classes-dialog-panel')
const quickClassroom = computed(() => (
  quickClassroomDetails.value?.id === Number(quickForm.classroom_id)
    ? quickClassroomDetails.value
    : classrooms.value.find((item) => item.id === Number(quickForm.classroom_id))
))
const quickOrganizationId = computed(() => (
  quickForm.mode === 'existing'
    ? quickClassroom.value?.organization
    : Number(quickForm.organization)
))
const quickSelectedCameras = computed(() => quickForm.cameras.filter((camera) => camera.selected))

watch(() => route.query.search, (value) => {
  search.value = typeof value === 'string' ? value : ''
}, { immediate: true })
watch(() => route.query.section, (value) => {
  if (sections.value.some(section => section.id === value)) activeSection.value = value
})
watch(canSchedule, value => {
  if (!value && ['schedule', 'stations'].includes(activeSection.value)) {
    selectSection(canManage.value ? 'classrooms' : 'subjects')
  }
}, { immediate: true })
watch(canManage, value => {
  if (!value && ['classrooms', 'cameras'].includes(activeSection.value)) {
    selectSection('subjects')
  }
}, { immediate: true })
watch(() => quickForm.mode, resetQuickCameras)
watch(quickOrganizationId, (value, previous) => {
  if (previous && value !== previous) quickForm.teacher = ''
})

function firstError(field) {
  const value = fieldErrors.value[field]
  return Array.isArray(value) ? value[0] : value
}

function selectSection(section) {
  const previous = activeSection.value
  activeSection.value = section
  router.replace({ query: { ...route.query, section } })
  if (previous === 'schedule' && ['classrooms', 'subjects', 'cameras'].includes(section)) {
    Promise.all([refreshClassroomCounts(), refreshSubjectPage()]).catch((error) => {
      pageError.value = error.message
    })
  }
}

function errorAttributes(error, id) {
  return {
    id,
    'aria-invalid': Boolean(error),
    'aria-describedby': error ? `${id}-error` : undefined,
  }
}

async function focusFirstInvalid() {
  await nextTick()
  document.querySelector('.app-dialog [aria-invalid="true"]')?.focus()
}

function nestedError(...path) {
  let value = fieldErrors.value
  for (const part of path) value = value?.[part]
  return Array.isArray(value) ? value[0] : (typeof value === 'string' ? value : '')
}

function resetErrors() {
  formError.value = ''
  fieldErrors.value = {}
}

function loadOrganizationOptions(parameters) {
  return fetchConfigurationOptions('organizations', parameters)
}

function loadClassroomOptions(parameters) {
  return fetchConfigurationOptions('classrooms', parameters)
}

function loadSubjectTeacherOptions(parameters) {
  return fetchConfigurationOptions('teachers', {
    ...parameters,
    organization: subjectClassroomOrganization.value,
  })
}

function loadQuickTeacherOptions(parameters) {
  return fetchConfigurationOptions('teachers', {
    ...parameters,
    organization: quickOrganizationId.value,
  })
}

function selectQuickClassroom(classroom) {
  quickClassroomDetails.value = classroom
  resetQuickCameras()
}

function selectSubjectClassroom(classroom) {
  const organization = classroom?.organization || ''
  if (
    subjectClassroomOrganization.value
    && organization !== subjectClassroomOrganization.value
  ) {
    subjectForm.teacher = ''
  }
  subjectClassroomOrganization.value = organization
}

function openClassroomCreate() {
  editingId.value = null
  Object.assign(classroomForm, {
    organization: isSystemAdmin.value ? '' : currentUser.value?.organization || '',
    room_code: '',
    building: '',
    capacity: '',
  })
  resetErrors()
  modal.value = 'classroom'
}

function quickRoomCode() {
  return quickForm.mode === 'existing'
    ? quickClassroom.value?.room_code || 'Classroom'
    : quickForm.room_code.trim() || 'Classroom'
}

function generatedCameraName(camera) {
  return `${quickRoomCode()} ${camera.label} Camera`
}

function quickCameraError(camera, field) {
  const index = quickSelectedCameras.value.indexOf(camera)
  return index < 0 ? '' : nestedError('cameras', String(index), field)
}

function resetQuickCameras() {
  const configured = new Set(
    quickForm.mode === 'existing'
      ? quickClassroom.value?.camera_positions || []
      : [],
  )
  quickForm.cameras = options.value.camera_positions.map((position) => ({
    position: position.value,
    label: position.label,
    selected: false,
    configured: configured.has(position.value),
    camera_name: '',
    ip_address: '',
  }))
  const firstAvailable = quickForm.cameras.find((camera) => !camera.configured)
  if (firstAvailable) firstAvailable.selected = true
}

function openQuickSetup() {
  const firstClassroom = classrooms.value[0] || null
  quickClassroomDetails.value = firstClassroom
  Object.assign(quickForm, {
    mode: classrooms.value.length ? 'existing' : 'new',
    classroom_id: firstClassroom?.id || '',
    organization: isSystemAdmin.value ? '' : currentUser.value?.organization || '',
    room_code: '',
    building: '',
    capacity: '',
    include_subject: true,
    subject_code: '',
    subject_name: '',
    teacher: '',
  })
  resetQuickCameras()
  resetErrors()
  editingId.value = null
  modal.value = 'quick'
}

function openClassroomEdit(classroom) {
  editingId.value = classroom.id
  Object.assign(classroomForm, {
    organization: classroom.organization,
    room_code: classroom.room_code,
    building: classroom.building,
    capacity: classroom.capacity ?? '',
  })
  resetErrors()
  modal.value = 'classroom'
}

function openSubjectCreate(classroom = null) {
  const target = classroom && typeof classroom === 'object' && 'id' in classroom ? classroom : classrooms.value[0]
  subjectClassroomOrganization.value = target?.organization || ''
  editingId.value = null
  Object.assign(subjectForm, {
    subject_code: '',
    subject_name: '',
    classroom: target?.id || '',
    teacher: '',
  })
  resetErrors()
  modal.value = 'subject'
}

function openSubjectEdit(subject) {
  subjectClassroomOrganization.value = subject.organization
  editingId.value = subject.id
  Object.assign(subjectForm, {
    subject_code: subject.subject_code,
    subject_name: subject.subject_name,
    classroom: subject.classroom,
    teacher: subject.teacher,
  })
  resetErrors()
  modal.value = 'subject'
}

function openCameraCreate(classroom = null) {
  const target = classroom && typeof classroom === 'object' && 'id' in classroom ? classroom : classrooms.value[0]
  editingId.value = null
  Object.assign(cameraForm, {
    classroom: target?.id || '',
    camera_name: '',
    ip_address: '',
    position: options.value.camera_positions[0]?.value || 'front',
    status: 'active',
  })
  resetErrors()
  modal.value = 'camera'
}

function openCameraEdit(camera) {
  editingId.value = camera.id
  Object.assign(cameraForm, {
    classroom: camera.classroom,
    camera_name: camera.camera_name,
    ip_address: camera.ip_address || '',
    position: camera.position,
    status: camera.status,
  })
  resetErrors()
  modal.value = 'camera'
}

function closeModal() {
  if (!saving.value) modal.value = null
}

async function loadPage() {
  loading.value = true
  pageError.value = ''
  try {
    if (!canManage.value) {
      const subjectData = await fetchSubjects({
        page: subjectPage.value,
        search: search.value.trim(),
        lifecycle: 'active',
      })
      subjects.value = subjectData.results
      subjectCount.value = subjectData.count
      classrooms.value = []
      classroomCount.value = 0
      cameras.value = []
      cameraCount.value = 0
      return
    }
    const [classroomData, subjectData, cameraData, optionData] = await Promise.all([
      fetchClassrooms({ page: classroomPage.value, search: search.value.trim(), lifecycle: lifecycleFilter.value }),
      fetchSubjects({ page: subjectPage.value, search: search.value.trim(), lifecycle: lifecycleFilter.value }),
      fetchCameras({ page: cameraPage.value, search: search.value.trim(), lifecycle: lifecycleFilter.value }),
      fetchClassManagementOptions(),
    ])
    classrooms.value = classroomData.results
    classroomCount.value = classroomData.count
    subjects.value = subjectData.results
    subjectCount.value = subjectData.count
    cameras.value = cameraData.results
    cameraCount.value = cameraData.count
    options.value = optionData
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

async function saveClassroom() {
  if (saving.value) return
  saving.value = true
  resetErrors()
  const payload = {
    ...classroomForm,
    organization: Number(classroomForm.organization),
    capacity: classroomForm.capacity === '' ? null : Number(classroomForm.capacity),
  }
  try {
    isEditing.value
      ? await updateClassroom(editingId.value, payload)
      : await createClassroom(payload)
    if (!isEditing.value) classroomPage.value = 1
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
    modal.value = null
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await focusFirstInvalid()
  } finally {
    saving.value = false
  }
}

async function saveSubject() {
  if (saving.value) return
  saving.value = true
  resetErrors()
  try {
    const payload = {
      ...subjectForm,
      classroom: Number(subjectForm.classroom),
      teacher: Number(subjectForm.teacher),
    }
    isEditing.value
      ? await updateSubject(editingId.value, payload)
      : await createSubject(payload)
    if (!isEditing.value) subjectPage.value = 1
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
    modal.value = null
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await focusFirstInvalid()
  } finally {
    saving.value = false
  }
}

async function saveCamera() {
  if (saving.value) return
  saving.value = true
  resetErrors()
  try {
    const payload = {
      ...cameraForm,
      classroom: Number(cameraForm.classroom),
      ip_address: cameraForm.ip_address || null,
    }
    isEditing.value
      ? await updateCamera(editingId.value, payload)
      : await createCamera(payload)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
    modal.value = null
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await focusFirstInvalid()
  } finally {
    saving.value = false
  }
}

async function saveQuickSetup() {
  if (saving.value) return
  saving.value = true
  resetErrors()
  const selectedCameras = quickSelectedCameras.value.map((camera) => ({
    position: camera.position,
    camera_name: camera.camera_name.trim() || generatedCameraName(camera),
    ip_address: camera.ip_address || null,
  }))
  const payload = {
    cameras: selectedCameras,
    subject: quickForm.include_subject ? {
      subject_code: quickForm.subject_code,
      subject_name: quickForm.subject_name,
      teacher: Number(quickForm.teacher),
    } : null,
  }
  if (quickForm.mode === 'existing') {
    payload.classroom_id = Number(quickForm.classroom_id)
  } else {
    payload.classroom = {
      organization: Number(quickForm.organization),
      room_code: quickForm.room_code,
      building: quickForm.building,
      capacity: quickForm.capacity === '' ? null : Number(quickForm.capacity),
    }
  }

  try {
    await createQuickSetup(payload)
    modal.value = null
    await loadPage()
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await focusFirstInvalid()
  } finally {
    saving.value = false
  }
}

async function refreshClassroomCounts() {
  const page = await fetchClassrooms({
    page: classroomPage.value,
    search: search.value.trim(),
    lifecycle: lifecycleFilter.value,
  })
  classrooms.value = page.results
  classroomCount.value = page.count
}

async function refreshClassManagementOptions() {
  options.value = await fetchClassManagementOptions()
}

async function refreshSubjectPage(page = subjectPage.value) {
  const data = await fetchSubjects({ page, search: search.value.trim(), lifecycle: lifecycleFilter.value })
  subjectPage.value = page
  subjects.value = data.results
  subjectCount.value = data.count
}

async function refreshCameraPage(page = cameraPage.value) {
  const data = await fetchCameras({ page, search: search.value.trim(), lifecycle: lifecycleFilter.value })
  cameraPage.value = page
  cameras.value = data.results
  cameraCount.value = data.count
}

function changeClassroomPage(page) {
  classroomPage.value = page
  refreshClassroomCounts().catch((error) => { pageError.value = error.message })
}

async function changeSubjectPage(page) {
  subjectPageLoading.value = true
  pageError.value = ''
  try {
    await refreshSubjectPage(page)
  } catch (error) {
    pageError.value = error.message
  } finally {
    subjectPageLoading.value = false
  }
}

async function changeCameraPage(page) {
  cameraPageLoading.value = true
  pageError.value = ''
  try {
    await refreshCameraPage(page)
  } catch (error) {
    pageError.value = error.message
  } finally {
    cameraPageLoading.value = false
  }
}

watch([search, lifecycleFilter], () => {
  clearTimeout(classroomSearchTimer)
  classroomSearchTimer = setTimeout(() => {
    classroomPage.value = 1
    subjectPage.value = 1
    cameraPage.value = 1
    const tasks = canManage.value
      ? [refreshClassroomCounts(), refreshSubjectPage(), refreshCameraPage()]
      : [refreshSubjectPage()]
    Promise.all(tasks).catch((error) => {
      pageError.value = error.message
    })
  }, 250)
})

async function removeClassroom(classroom) {
  const confirmed = await requestConfirmation({
    title: 'Archive classroom?',
    description: `${classroom.room_code} will be archived. Its subjects, cameras, and history stay preserved and the classroom can be restored.`,
    confirmLabel: 'Archive classroom',
  })
  if (!confirmed) return
  pageError.value = ''
  try {
    await deleteClassroom(classroom.id)
    classrooms.value = classrooms.value.filter((item) => item.id !== classroom.id)
    classroomCount.value = Math.max(0, classroomCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(classroomCount.value / pageSize))
    classroomPage.value = Math.min(classroomPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedClassroom(classroom) {
  pageError.value = ''
  try {
    await restoreClassroom(classroom.id)
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
  } catch (error) {
    pageError.value = error.message
  }
}

async function removeSubject(subject) {
  const confirmed = await requestConfirmation({
    title: 'Archive subject?',
    description: `${subject.subject_code} will be archived. Its sessions and analytics stay preserved and the subject can be restored.`,
    confirmLabel: 'Archive subject',
  })
  if (!confirmed) return
  pageError.value = ''
  try {
    await deleteSubject(subject.id)
    subjectCount.value = Math.max(0, subjectCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(subjectCount.value / pageSize))
    subjectPage.value = Math.min(subjectPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedSubject(subject) {
  pageError.value = ''
  try {
    await restoreSubject(subject.id)
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
  } catch (error) {
    pageError.value = error.message
  }
}

async function removeCamera(camera) {
  const confirmed = await requestConfirmation({
    title: 'Archive camera?',
    description: `${camera.camera_name} will be archived. Historical sessions stay preserved and the camera can be restored.`,
    confirmLabel: 'Archive camera',
  })
  if (!confirmed) return
  pageError.value = ''
  try {
    await deleteCamera(camera.id)
    cameraCount.value = Math.max(0, cameraCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(cameraCount.value / pageSize))
    cameraPage.value = Math.min(cameraPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedCamera(camera) {
  pageError.value = ''
  try {
    await restoreCamera(camera.id)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
  } catch (error) {
    pageError.value = error.message
  }
}

onMounted(loadPage)
onUnmounted(() => clearTimeout(classroomSearchTimer))
</script>

<template>
  <AppLayout page-title="Classes">
    <div class="classes-page max-w-7xl mx-auto space-y-6">
      <section class="app-page-hero classes-hero page-card">
        <div class="classes-hero-copy">
          <h1>Classes</h1>
          <p>{{ canManage ? 'Set up classrooms, cameras, subjects, schedules, and edge stations.' : 'View your assigned subjects and weekly teaching schedule.' }}</p>
          <button v-if="canManage" type="button" class="btn-primary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active'" @click="openQuickSetup">Quick Setup</button>
        </div>
        <img src="/illustrations/classes-hero.webp" width="960" height="640" alt="" aria-hidden="true" class="classes-hero-art">
      </section>

      <nav v-if="canManage && lifecycleFilter === 'active'" class="classes-setup-guide page-card" aria-label="Classroom setup flow">
        <div class="classes-setup-guide-heading">
          <h2>Setup order</h2>
          <p>Configure rooms first, assign cameras, then add on-demand subjects or a term schedule.</p>
        </div>
        <ol class="classes-setup-steps">
          <li v-for="item in setupSteps" :key="item.section">
            <button
              type="button"
              class="classes-setup-step"
              :class="{ active: activeSection === item.section, done: item.done }"
              @click="selectSection(item.section)"
            >
              <span class="classes-setup-step-num" aria-hidden="true">{{ item.done ? '✓' : item.step }}</span>
              <span class="classes-setup-step-copy">
                <strong>{{ item.label }}</strong>
                <small>{{ item.note }}</small>
              </span>
            </button>
          </li>
        </ol>
      </nav>

      <div v-if="canManage && !['schedule', 'stations'].includes(activeSection)" class="classes-toolbar page-card">
        <label class="classes-record-filter">Records
          <select v-model="lifecycleFilter">
            <option value="active">Active</option>
            <option value="archived">Archived</option>
            <option value="all">All</option>
          </select>
        </label>
        <div class="classes-toolbar-actions">
          <button type="button" class="btn-secondary justify-center" @click="openClassroomCreate">Add Classroom</button>
          <button type="button" class="btn-secondary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active' || !classrooms.length" @click="openCameraCreate()">Add Camera</button>
          <button type="button" class="btn-secondary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active' || !classrooms.length" @click="openSubjectCreate()">Add Subject</button>
        </div>
      </div>

      <div v-if="pageError" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ pageError }}</div>

      <div v-if="canManage && !['schedule', 'stations'].includes(activeSection)" class="classes-stats grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 21h18M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16M9 7h2m2 0h2M9 11h2m2 0h2M9 15h6" /></svg></span><div><p>Classrooms</p><strong class="text-right">{{ classroomCount }}</strong><small>Accessible records</small></div></div>
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Zm16 0A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" /></svg></span><div><p>Subjects</p><strong class="text-right">{{ subjectCount }}</strong><small>Accessible records</small></div></div>
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20v-7h16v7M7 13V8h10v5M8 20v-3m8 3v-3M7 4h10" /></svg></span><div><p>Seats</p><strong class="text-right">{{ totalCapacity }}</strong><small>Combined room capacity</small></div></div>
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="6" width="13" height="12" rx="2" /><path d="m16 10 5-3v10l-5-3" /></svg></span><div><p>Cameras</p><strong class="text-right">{{ cameraCount }}</strong><small>Configured sources</small></div></div>
      </div>

      <div class="classes-section-switcher page-card" role="tablist" aria-label="Class management sections">
        <div class="classes-section-tabs">
          <button v-for="section in sections" :id="`${section.id}-tab`" :key="section.id" type="button" role="tab" :aria-selected="activeSection === section.id" :aria-controls="`${section.id}-panel`" :class="{ active: activeSection === section.id }" @click="selectSection(section.id)">{{ section.label }} <span v-if="section.count !== undefined">{{ section.count }}</span></button>
        </div>
        <label v-if="!['schedule', 'stations', 'my_schedule'].includes(activeSection)" class="classes-section-search"><span class="sr-only">Search the selected records</span><input v-model="search" type="search" placeholder="Search records…"></label>
      </div>

      <ClassSchedulePanel v-if="activeSection === 'schedule' && canSchedule" />
      <EdgeStationsPanel v-if="activeSection === 'stations' && canSchedule" :classrooms="classrooms" />
      <TeacherSchedulePanel v-if="activeSection === 'my_schedule' && isTeacher" @go-subjects="selectSection('subjects')" />

      <section v-if="activeSection === 'subjects'" id="subjects-panel" class="page-card classes-panel overflow-hidden" role="tabpanel" aria-labelledby="subjects-tab subjects-title">
        <div class="classes-panel-heading flex flex-col gap-3 border-b border-gray-200 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div><h2 id="subjects-title" class="font-bold text-gray-900">Subjects</h2><p class="text-xs text-gray-500 mt-1">On-demand and term classes assigned to teachers. Teachers see only subjects assigned to them.</p></div>
        </div>
        <div v-if="loading" class="p-10 text-center text-sm text-gray-500">Loading classes…</div>
        <div v-else-if="!filteredSubjects.length" class="p-10 text-center text-sm text-gray-500">No subjects found.</div>
        <div v-else class="grid gap-5 p-5 md:grid-cols-2 xl:grid-cols-3">
          <article v-for="subject in filteredSubjects" :key="subject.id" class="classes-subject-card rounded-xl border border-gray-200 p-5">
            <div class="flex items-start justify-between gap-3">
              <div><span class="rounded-md bg-indigo-50 px-2 py-1 text-xs font-bold text-indigo-700">{{ subject.subject_code }}</span><span v-if="subject.is_archived" class="ml-2 rounded-md bg-gray-100 px-2 py-1 text-xs font-semibold text-gray-600">Archived</span><h3 class="mt-3 font-bold text-gray-900">{{ subject.subject_name }}</h3></div>
              <div v-if="canManage" class="flex gap-1">
                <button v-if="!subject.is_archived" type="button" class="rounded-lg p-2 text-gray-500 hover:bg-gray-100" title="Edit subject" @click="openSubjectEdit(subject)">✎</button>
                <button v-if="!subject.is_archived" type="button" class="rounded-lg p-2 text-amber-600 hover:bg-amber-50" title="Archive subject" @click="removeSubject(subject)">Archive</button>
                <button v-else type="button" class="rounded-lg p-2 text-emerald-700 hover:bg-emerald-50" title="Restore subject" @click="restoreArchivedSubject(subject)">Restore</button>
              </div>
            </div>
            <dl class="mt-4 space-y-2 text-sm">
              <div class="flex justify-between gap-3"><dt class="text-gray-500">Teacher</dt><dd class="font-medium text-gray-800 text-right">{{ subject.teacher_name }}</dd></div>
              <div class="flex justify-between gap-3"><dt class="text-gray-500">Classroom</dt><dd class="font-medium text-gray-800 text-right">{{ subject.classroom_room_code }}<span v-if="subject.building">, {{ subject.building }}</span></dd></div>
              <div v-if="isSystemAdmin" class="flex justify-between gap-3"><dt class="text-gray-500">Organization</dt><dd class="font-medium text-gray-800 text-right">{{ subject.organization_name }}</dd></div>
              <div class="flex justify-between gap-3"><dt class="text-gray-500">Sessions</dt><dd class="font-medium text-gray-800">{{ subject.session_count }}</dd></div>
            </dl>
            <RouterLink v-if="!subject.is_archived" :to="`/session?subject=${subject.id}`" class="btn-secondary mt-5 w-full justify-center">Start Session</RouterLink>
          </article>
        </div>
        <PaginationControls :page="subjectPage" :count="subjectCount" :page-size="pageSize" :disabled="loading || subjectPageLoading" @change="changeSubjectPage" />
      </section>

      <section v-if="activeSection === 'classrooms' && canManage" id="classrooms-panel" class="page-card classes-panel overflow-hidden" role="tabpanel" aria-labelledby="classrooms-tab classrooms-title">
        <div class="classes-panel-heading border-b border-gray-200 p-5"><h2 id="classrooms-title" class="font-bold text-gray-900">Classrooms</h2><p class="text-xs text-gray-500 mt-1">Start by creating rooms, then assign cameras and subjects. Archived rooms preserve their history.</p></div>
        <div v-if="!loading && !filteredClassrooms.length" class="p-10 text-center text-sm text-gray-500">No classrooms found.</div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
            <thead class="bg-gray-50 text-xs uppercase text-gray-500"><tr><th class="px-5 py-3">Room</th><th class="px-5 py-3">Building</th><th class="px-5 py-3">Capacity</th><th class="px-5 py-3">Subjects</th><th class="px-5 py-3">Cameras</th><th class="px-5 py-3">Readiness</th><th v-if="isSystemAdmin" class="px-5 py-3">Organization</th><th v-if="canManage" class="px-5 py-3 text-right">Actions</th></tr></thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="classroom in filteredClassrooms" :key="classroom.id">
                <td data-label="Room" data-primary class="px-5 py-4 font-semibold text-gray-900">{{ classroom.room_code }} <span v-if="classroom.is_archived" class="ml-2 rounded bg-gray-100 px-2 py-1 text-xs text-gray-600">Archived</span></td>
                <td data-label="Building" class="px-5 py-4 text-gray-600">{{ classroom.building || '—' }}</td>
                <td data-label="Capacity" class="px-5 py-4 text-gray-600">{{ classroom.capacity || '—' }}</td>
                <td data-label="Subjects" class="px-5 py-4 text-gray-600">{{ classroom.subject_count }}</td>
                <td data-label="Cameras" class="px-5 py-4 text-gray-600">{{ classroom.camera_count }}</td>
                <td data-label="Readiness" class="px-5 py-4">
                  <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold" :class="classroomReadiness(classroom).badgeClass">{{ classroomReadiness(classroom).label }}</span>
                </td>
                <td v-if="isSystemAdmin" data-label="Organization" class="px-5 py-4 text-gray-600">{{ classroom.organization_name }}</td>
                <td v-if="canManage" data-label="Actions" data-actions class="px-5 py-4"><div class="flex flex-wrap justify-end gap-2"><button v-if="!classroom.is_archived" type="button" class="rounded-lg border border-indigo-200 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-50" @click="openCameraCreate(classroom)">+ Camera</button><button v-if="!classroom.is_archived" type="button" class="rounded-lg border border-indigo-200 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-50" @click="openSubjectCreate(classroom)">+ Subject</button><button v-if="!classroom.is_archived" type="button" class="rounded-lg border border-gray-300 px-3 py-1.5 text-xs font-semibold hover:bg-gray-50" @click="openClassroomEdit(classroom)">Edit</button><button v-if="!classroom.is_archived" type="button" class="rounded-lg border border-amber-200 px-3 py-1.5 text-xs font-semibold text-amber-700 hover:bg-amber-50" @click="removeClassroom(classroom)">Archive</button><button v-else type="button" class="rounded-lg border border-emerald-200 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-50" @click="restoreArchivedClassroom(classroom)">Restore</button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls :page="classroomPage" :count="classroomCount" :page-size="pageSize" :disabled="loading" @change="changeClassroomPage" />
      </section>

      <section v-if="activeSection === 'cameras' && canManage" id="cameras-panel" class="page-card classes-panel overflow-hidden" role="tabpanel" aria-labelledby="cameras-tab camera-setup-title">
        <div class="classes-panel-heading border-b border-gray-200 p-5">
          <h2 id="camera-setup-title" class="font-bold text-gray-900">Camera Setup</h2>
          <p class="text-xs text-gray-500 mt-1">Assign each physical camera IP so sessions can verify and open the correct stream.</p>
        </div>
        <div v-if="!loading && !cameras.length" class="p-10 text-center text-sm text-gray-500">No cameras configured.</div>
        <div v-else class="responsive-data-scroll overflow-x-auto">
          <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
            <thead class="bg-gray-50 text-xs uppercase text-gray-500">
              <tr><th class="px-5 py-3">Camera</th><th class="px-5 py-3">Classroom</th><th class="px-5 py-3">IP address</th><th class="px-5 py-3">Position</th><th class="px-5 py-3">Status</th><th v-if="isSystemAdmin" class="px-5 py-3">Organization</th><th v-if="canManage" class="px-5 py-3 text-right">Actions</th></tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="camera in cameras" :key="camera.id">
                <td data-label="Camera" data-primary class="px-5 py-4 font-semibold text-gray-900">{{ camera.camera_name }} <span v-if="camera.is_archived" class="ml-2 rounded bg-gray-100 px-2 py-1 text-xs text-gray-600">Archived</span></td>
                <td data-label="Classroom" class="px-5 py-4 text-gray-600">{{ camera.classroom_room_code }}</td>
                <td data-label="IP address" class="px-5 py-4 font-mono text-gray-600">{{ camera.ip_address || 'Not set' }}</td>
                <td data-label="Position" class="px-5 py-4 text-gray-600">{{ camera.position_label }}</td>
                <td data-label="Status" class="px-5 py-4"><span :class="camera.status === 'active' ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'" class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold">{{ camera.status_label }}</span></td>
                <td v-if="isSystemAdmin" data-label="Organization" class="px-5 py-4 text-gray-600">{{ camera.organization_name }}</td>
                <td v-if="canManage" data-label="Actions" data-actions class="px-5 py-4"><div class="flex justify-end gap-2"><button v-if="!camera.is_archived" type="button" class="rounded-lg border border-gray-300 px-3 py-1.5 text-xs font-semibold hover:bg-gray-50" @click="openCameraEdit(camera)">Edit</button><button v-if="!camera.is_archived" type="button" class="rounded-lg border border-amber-200 px-3 py-1.5 text-xs font-semibold text-amber-700 hover:bg-amber-50" @click="removeCamera(camera)">Archive</button><button v-else type="button" class="rounded-lg border border-emerald-200 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-50" @click="restoreArchivedCamera(camera)">Restore</button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationControls :page="cameraPage" :count="cameraCount" :page-size="pageSize" :disabled="loading || cameraPageLoading" @change="changeCameraPage" />
      </section>
    </div>

    <AppDialog
      :open="Boolean(modal)"
      :labelledby="modalLabelId"
      :describedby="modalDescriptionId"
      :panel-class="modalPanelClass"
      :busy="saving"
      @close="closeModal"
    >
      <form v-if="modal === 'quick'" @submit.prevent="saveQuickSetup">
        <div class="sticky top-0 z-10 flex items-center justify-between border-b bg-white px-6 py-4">
          <div><h2 id="quick-setup-title" class="text-lg font-bold text-gray-900">Quick Classroom Setup</h2><p id="quick-setup-description" class="mt-0.5 text-xs text-gray-500">Configure the room, cameras, and first subject in one save.</p></div>
          <button type="button" class="text-gray-400" aria-label="Close quick setup" @click="closeModal">✕</button>
        </div>

        <div class="space-y-6 p-6">
          <div v-if="formError" class="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{{ formError }}</div>

          <section>
            <div class="mb-3 flex items-center gap-3"><span class="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">1</span><h3 class="font-bold text-gray-900">Classroom</h3></div>
            <div v-if="classrooms.length" class="mb-4 inline-flex rounded-xl bg-gray-100 p-1 text-sm">
              <button type="button" class="rounded-lg px-4 py-2 font-semibold" :class="quickForm.mode === 'existing' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500'" @click="quickForm.mode = 'existing'">Use existing</button>
              <button type="button" class="rounded-lg px-4 py-2 font-semibold" :class="quickForm.mode === 'new' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500'" @click="quickForm.mode = 'new'">Create new</button>
            </div>
            <label v-if="quickForm.mode === 'existing'" class="block text-sm font-medium text-gray-700">Classroom *
              <SearchablePicker
                v-model="quickForm.classroom_id"
                :loader="loadClassroomOptions"
                required
                placeholder="Select classroom"
                select-label="Quick Setup classroom"
                search-label="Search Quick Setup classrooms"
                search-placeholder="Search room, building, or organization…"
                control-id="quick-classroom"
                :invalid="Boolean(nestedError('classroom_id'))"
                :describedby="nestedError('classroom_id') ? 'quick-classroom-error' : ''"
                @selected="selectQuickClassroom"
              />
              <span v-if="nestedError('classroom_id')" id="quick-classroom-error" class="mt-1 block text-xs text-red-600">{{ nestedError('classroom_id') }}</span>
            </label>
            <div v-else class="grid gap-4 md:grid-cols-2">
              <label v-if="isSystemAdmin" class="md:col-span-2 text-sm font-medium text-gray-700">Organization *
                <SearchablePicker v-model="quickForm.organization" :loader="loadOrganizationOptions" required placeholder="Select organization" select-label="Quick Setup organization" search-label="Search Quick Setup organizations" search-placeholder="Search organization name or code…" control-id="quick-organization" :invalid="Boolean(nestedError('classroom', 'organization'))" :describedby="nestedError('classroom', 'organization') ? 'quick-organization-error' : ''" />
                <span v-if="nestedError('classroom', 'organization')" id="quick-organization-error" class="mt-1 block text-xs text-red-600">{{ nestedError('classroom', 'organization') }}</span>
              </label>
              <label class="text-sm font-medium text-gray-700">Room code *<input v-model.trim="quickForm.room_code" v-bind="errorAttributes(nestedError('classroom', 'room_code'), 'quick-room-code')" required maxlength="30" placeholder="e.g. ROOM-204" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="nestedError('classroom', 'room_code')" id="quick-room-code-error" class="mt-1 block text-xs text-red-600">{{ nestedError('classroom', 'room_code') }}</span></label>
              <label class="text-sm font-medium text-gray-700">Building<input v-model.trim="quickForm.building" v-bind="errorAttributes(nestedError('classroom', 'building'), 'quick-building')" maxlength="100" placeholder="e.g. Main Building" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="nestedError('classroom', 'building')" id="quick-building-error" class="mt-1 block text-xs text-red-600">{{ nestedError('classroom', 'building') }}</span></label>
              <label class="md:col-span-2 text-sm font-medium text-gray-700">Capacity<input v-model="quickForm.capacity" v-bind="errorAttributes(nestedError('classroom', 'capacity'), 'quick-capacity')" type="number" min="1" max="10000" placeholder="Optional" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="nestedError('classroom', 'capacity')" id="quick-capacity-error" class="mt-1 block text-xs text-red-600">{{ nestedError('classroom', 'capacity') }}</span></label>
            </div>
          </section>

          <section class="border-t border-gray-200 pt-6">
            <div class="mb-1 flex items-center gap-3"><span class="flex h-7 w-7 items-center justify-center rounded-full bg-teal-100 text-xs font-bold text-teal-700">2</span><h3 class="font-bold text-gray-900">Cameras</h3></div>
            <p class="mb-4 ml-10 text-xs text-gray-500">Select every position you want to configure. Names are generated automatically unless you enter your own.</p>
            <div class="grid gap-3 md:grid-cols-3">
              <label v-for="camera in quickForm.cameras" :key="camera.position" class="rounded-xl border p-4" :class="camera.configured ? 'border-gray-200 bg-gray-50 opacity-60' : camera.selected ? 'border-teal-400 bg-teal-50/40' : 'border-gray-200'">
                <span class="flex items-center gap-2 text-sm font-semibold text-gray-800"><input v-model="camera.selected" type="checkbox" :disabled="camera.configured" class="h-4 w-4 rounded border-gray-300 text-teal-600">{{ camera.label }}<span v-if="camera.configured" class="ml-auto text-xs font-normal text-gray-500">Configured</span></span>
                <input v-if="camera.selected" v-model.trim="camera.camera_name" v-bind="errorAttributes(quickCameraError(camera, 'camera_name'), `quick-camera-${camera.position}-name`)" :placeholder="generatedCameraName(camera)" maxlength="50" class="mt-3 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm">
                <input v-if="camera.selected" v-model.trim="camera.ip_address" v-bind="errorAttributes(quickCameraError(camera, 'ip_address'), `quick-camera-${camera.position}-ip`)" inputmode="decimal" placeholder="Camera IP, e.g. 192.168.0.60" class="mt-2 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm">
                <span v-if="quickCameraError(camera, 'camera_name')" :id="`quick-camera-${camera.position}-name-error`" class="mt-1 block text-xs text-red-600">{{ quickCameraError(camera, 'camera_name') }}</span>
                <span v-if="quickCameraError(camera, 'ip_address')" :id="`quick-camera-${camera.position}-ip-error`" class="mt-1 block text-xs text-red-600">{{ quickCameraError(camera, 'ip_address') }}</span>
                <span v-if="quickCameraError(camera, 'position')" class="mt-1 block text-xs text-red-600">{{ quickCameraError(camera, 'position') }}</span>
              </label>
            </div>
            <span v-if="nestedError('cameras')" class="mt-2 block text-xs text-red-600">{{ nestedError('cameras') }}</span>
          </section>

          <section class="border-t border-gray-200 pt-6">
            <div class="flex items-center justify-between gap-4">
              <div><div class="flex items-center gap-3"><span class="flex h-7 w-7 items-center justify-center rounded-full bg-violet-100 text-xs font-bold text-violet-700">3</span><h3 class="font-bold text-gray-900">First subject</h3></div><p class="ml-10 mt-1 text-xs text-gray-500">Optional—you can add more subjects later.</p></div>
              <label class="flex items-center gap-2 text-sm font-medium text-gray-700"><input v-model="quickForm.include_subject" type="checkbox" class="h-4 w-4 rounded border-gray-300 text-indigo-600">Add subject</label>
            </div>
            <div v-if="quickForm.include_subject" class="mt-4 grid gap-4 md:grid-cols-2">
              <label class="text-sm font-medium text-gray-700">Subject code *<input v-model.trim="quickForm.subject_code" v-bind="errorAttributes(nestedError('subject', 'subject_code'), 'quick-subject-code')" required maxlength="30" placeholder="e.g. IT-301" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="nestedError('subject', 'subject_code')" id="quick-subject-code-error" class="mt-1 block text-xs text-red-600">{{ nestedError('subject', 'subject_code') }}</span></label>
              <label class="text-sm font-medium text-gray-700">Subject name *<input v-model.trim="quickForm.subject_name" v-bind="errorAttributes(nestedError('subject', 'subject_name'), 'quick-subject-name')" required maxlength="150" placeholder="e.g. Data Structures" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="nestedError('subject', 'subject_name')" id="quick-subject-name-error" class="mt-1 block text-xs text-red-600">{{ nestedError('subject', 'subject_name') }}</span></label>
              <label class="md:col-span-2 text-sm font-medium text-gray-700">Teacher *
                <SearchablePicker v-model="quickForm.teacher" :loader="loadQuickTeacherOptions" :refresh-key="quickOrganizationId" required placeholder="Select teacher" select-label="Quick Setup teacher" search-label="Search Quick Setup teachers" search-placeholder="Search teacher name, username, or email…" control-id="quick-teacher" :invalid="Boolean(nestedError('subject', 'teacher'))" :describedby="nestedError('subject', 'teacher') ? 'quick-teacher-error' : ''" />
                <span v-if="nestedError('subject', 'teacher')" id="quick-teacher-error" class="mt-1 block text-xs text-red-600">{{ nestedError('subject', 'teacher') }}</span>
              </label>
            </div>
          </section>
        </div>

        <div class="sticky bottom-0 flex items-center justify-between gap-3 border-t bg-white px-6 py-4">
          <p class="text-xs text-gray-500">{{ quickSelectedCameras.length }} camera(s) selected<span v-if="quickForm.include_subject"> · 1 subject</span></p>
          <div class="flex gap-3"><button type="button" class="rounded-xl border px-5 py-2.5 text-sm font-semibold" @click="closeModal">Cancel</button><button class="btn-primary" :disabled="saving || !quickSelectedCameras.length">{{ saving ? 'Saving everything…' : 'Complete Setup' }}</button></div>
        </div>
      </form>

      <form v-else-if="modal === 'classroom'" @submit.prevent="saveClassroom">
        <div class="flex items-center justify-between border-b px-6 py-4"><h2 id="classroom-form-title" class="text-lg font-bold">{{ isEditing ? 'Edit Classroom' : 'Add Classroom' }}</h2><button type="button" class="text-gray-400" aria-label="Close classroom form" @click="closeModal">✕</button></div>
        <div class="grid gap-4 p-6 sm:grid-cols-2">
          <div v-if="formError" class="sm:col-span-2 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{{ formError }}</div>
          <label v-if="isSystemAdmin" class="sm:col-span-2 text-sm font-medium text-gray-700">Organization *<SearchablePicker v-model="classroomForm.organization" :loader="loadOrganizationOptions" required placeholder="Select organization" select-label="Classroom organization" search-label="Search classroom organizations" search-placeholder="Search organization name or code…" control-id="classroom-organization" :invalid="Boolean(firstError('organization'))" :describedby="firstError('organization') ? 'classroom-organization-error' : ''" /><span v-if="firstError('organization')" id="classroom-organization-error" class="mt-1 block text-xs text-red-600">{{ firstError('organization') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Room code *<input v-model.trim="classroomForm.room_code" v-bind="errorAttributes(firstError('room_code'), 'classroom-room-code')" required maxlength="30" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('room_code')" id="classroom-room-code-error" class="mt-1 block text-xs text-red-600">{{ firstError('room_code') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Building<input v-model.trim="classroomForm.building" v-bind="errorAttributes(firstError('building'), 'classroom-building')" maxlength="100" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('building')" id="classroom-building-error" class="mt-1 block text-xs text-red-600">{{ firstError('building') }}</span></label>
          <label class="sm:col-span-2 text-sm font-medium text-gray-700">Capacity<input v-model="classroomForm.capacity" v-bind="errorAttributes(firstError('capacity'), 'classroom-capacity')" type="number" min="1" max="10000" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('capacity')" id="classroom-capacity-error" class="mt-1 block text-xs text-red-600">{{ firstError('capacity') }}</span></label>
        </div>
        <div class="flex justify-end gap-3 border-t px-6 py-4"><button type="button" class="rounded-xl border px-5 py-2.5 text-sm font-semibold" @click="closeModal">Cancel</button><button class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Classroom' }}</button></div>
      </form>

      <form v-else-if="modal === 'subject'" @submit.prevent="saveSubject">
        <div class="flex items-center justify-between border-b px-6 py-4"><h2 id="subject-form-title" class="text-lg font-bold">{{ isEditing ? 'Edit Subject' : 'Add Subject' }}</h2><button type="button" class="text-gray-400" aria-label="Close subject form" @click="closeModal">✕</button></div>
        <div class="grid gap-4 p-6 sm:grid-cols-2">
          <div v-if="formError" class="sm:col-span-2 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{{ formError }}</div>
          <label class="text-sm font-medium text-gray-700">Subject code *<input v-model.trim="subjectForm.subject_code" v-bind="errorAttributes(firstError('subject_code'), 'subject-code')" required maxlength="30" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('subject_code')" id="subject-code-error" class="mt-1 block text-xs text-red-600">{{ firstError('subject_code') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Subject name *<input v-model.trim="subjectForm.subject_name" v-bind="errorAttributes(firstError('subject_name'), 'subject-name')" required maxlength="150" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('subject_name')" id="subject-name-error" class="mt-1 block text-xs text-red-600">{{ firstError('subject_name') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Classroom *<SearchablePicker v-model="subjectForm.classroom" :loader="loadClassroomOptions" required placeholder="Select classroom" select-label="Subject classroom" search-label="Search subject classrooms" search-placeholder="Search room, building, or organization…" control-id="subject-classroom" :invalid="Boolean(firstError('classroom'))" :describedby="firstError('classroom') ? 'subject-classroom-error' : ''" @selected="selectSubjectClassroom" /><span v-if="firstError('classroom')" id="subject-classroom-error" class="mt-1 block text-xs text-red-600">{{ firstError('classroom') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Teacher *<SearchablePicker v-model="subjectForm.teacher" :loader="loadSubjectTeacherOptions" :refresh-key="subjectClassroomOrganization" required placeholder="Select teacher" select-label="Subject teacher" search-label="Search subject teachers" search-placeholder="Search teacher name, username, or email…" control-id="subject-teacher" :invalid="Boolean(firstError('teacher'))" :describedby="firstError('teacher') ? 'subject-teacher-error' : ''" /><span v-if="firstError('teacher')" id="subject-teacher-error" class="mt-1 block text-xs text-red-600">{{ firstError('teacher') }}</span></label>
        </div>
        <div class="flex justify-end gap-3 border-t px-6 py-4"><button type="button" class="rounded-xl border px-5 py-2.5 text-sm font-semibold" @click="closeModal">Cancel</button><button class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Subject' }}</button></div>
      </form>

      <form v-else @submit.prevent="saveCamera">
        <div class="flex items-center justify-between border-b px-6 py-4"><h2 id="camera-form-title" class="text-lg font-bold">{{ isEditing ? 'Edit Camera' : 'Add Camera' }}</h2><button type="button" class="text-gray-400" aria-label="Close camera form" @click="closeModal">✕</button></div>
        <div class="grid gap-4 p-6 sm:grid-cols-2">
          <div v-if="formError" class="sm:col-span-2 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{{ formError }}</div>
          <label class="sm:col-span-2 text-sm font-medium text-gray-700">Classroom *<SearchablePicker v-model="cameraForm.classroom" :loader="loadClassroomOptions" required placeholder="Select classroom" select-label="Camera classroom" search-label="Search camera classrooms" search-placeholder="Search room, building, or organization…" control-id="camera-classroom" :invalid="Boolean(firstError('classroom'))" :describedby="firstError('classroom') ? 'camera-classroom-error' : ''" /><span v-if="firstError('classroom')" id="camera-classroom-error" class="mt-1 block text-xs text-red-600">{{ firstError('classroom') }}</span></label>
          <label class="sm:col-span-2 text-sm font-medium text-gray-700">Camera name *<input v-model.trim="cameraForm.camera_name" v-bind="errorAttributes(firstError('camera_name'), 'camera-name')" required maxlength="50" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span v-if="firstError('camera_name')" id="camera-name-error" class="mt-1 block text-xs text-red-600">{{ firstError('camera_name') }}</span></label>
          <label class="sm:col-span-2 text-sm font-medium text-gray-700">Camera IP address<input v-model.trim="cameraForm.ip_address" id="camera-ip" inputmode="decimal" placeholder="e.g. 192.168.0.60" :aria-invalid="Boolean(firstError('ip_address'))" :aria-describedby="firstError('ip_address') ? 'camera-ip-help camera-ip-error' : 'camera-ip-help'" class="mt-1.5 w-full rounded-lg border border-gray-300 px-3 py-2.5"><span id="camera-ip-help" class="mt-1 block text-xs font-normal text-gray-500">Required for live availability checks and exact RTSP source mapping.</span><span v-if="firstError('ip_address')" id="camera-ip-error" class="mt-1 block text-xs text-red-600">{{ firstError('ip_address') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Position *<select v-model="cameraForm.position" v-bind="errorAttributes(firstError('position'), 'camera-position')" required class="mt-1.5 w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5"><option v-for="position in options.camera_positions" :key="position.value" :value="position.value">{{ position.label }}</option></select><span v-if="firstError('position')" id="camera-position-error" class="mt-1 block text-xs text-red-600">{{ firstError('position') }}</span></label>
          <label class="text-sm font-medium text-gray-700">Status *<select v-model="cameraForm.status" v-bind="errorAttributes(firstError('status'), 'camera-status')" required class="mt-1.5 w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5"><option v-for="status in options.camera_statuses" :key="status.value" :value="status.value">{{ status.label }}</option></select><span v-if="firstError('status')" id="camera-status-error" class="mt-1 block text-xs text-red-600">{{ firstError('status') }}</span></label>
        </div>
        <div class="flex justify-end gap-3 border-t px-6 py-4"><button type="button" class="rounded-xl border px-5 py-2.5 text-sm font-semibold" @click="closeModal">Cancel</button><button class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Camera' }}</button></div>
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
