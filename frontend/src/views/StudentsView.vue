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
  nextTableSort,
  orderedClassSections,
  restoreCamera,
  restoreClassroom,
  restoreSubject,
  sortArrow,
  sortDirection,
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
const pageSuccess = ref('')
const formError = ref('')
const fieldErrors = ref({})
const search = ref('')
const lifecycleFilter = ref('active')
const filterClassrooms = ref([])
const filterTeachers = ref([])
const classroomFilters = reactive({ readiness: '', ordering: '' })
const cameraFilters = reactive({ classroom: '', position: '', ip_state: '', status: '', ordering: '' })
const subjectFilters = reactive({ classroom: '', teacher: '', ordering: '' })
const editingIpCameraId = ref(null)
const inlineIpValue = ref('')
const inlineIpSaving = ref(false)
const inlineIpError = ref('')
const togglingCameraId = ref(null)
const isItAdmin = computed(() => currentUser.value?.role === 'it_admin')
const canManage = computed(() => ['system_admin', 'org_admin', 'it_admin'].includes(currentUser.value?.role))
const canManageSubjects = computed(() => ['system_admin', 'org_admin'].includes(currentUser.value?.role))
const isSystemAdmin = computed(() => currentUser.value?.role === 'system_admin')
const canSchedule = computed(() => currentUser.value?.role === 'org_admin')
const canManageStations = computed(() => ['org_admin', 'it_admin'].includes(currentUser.value?.role))
const isTeacher = computed(() => currentUser.value?.role === 'teacher')
const activeSection = ref(defaultClassSection({
  canManage: canManage.value,
  canSchedule: canSchedule.value,
  canManageSubjects: canManageSubjects.value,
  canManageStations: canManageStations.value,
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
  canManageSubjects: canManageSubjects.value,
  canManageStations: canManageStations.value,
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
  ...(canManageSubjects.value
    ? [{
        step: 3,
        section: 'subjects',
        label: canSchedule.value ? 'Subjects or Schedule' : 'Subjects',
        done: subjectCount.value > 0,
        note: subjectCount.value > 0 ? `${subjectCount.value} assigned` : 'Assign teachers',
      }]
    : []),
  ...(canManageStations.value
    ? [{
        step: canManageSubjects.value ? 4 : 3,
        section: 'stations',
        label: 'Edge Stations',
        done: false,
        optional: canManageSubjects.value,
        note: canManageSubjects.value ? 'Optional for local mode' : 'Register classroom nodes',
      }]
    : []),
])
const isEditing = computed(() => editingId.value !== null)
const totalCapacity = computed(() => options.value.summary?.capacity || 0)
const filteredSubjects = computed(() => subjects.value)
const filteredClassrooms = computed(() => classrooms.value)
const classroomFilterOptions = computed(() => (
  filterClassrooms.value.length ? filterClassrooms.value : classrooms.value
))
const hasClassroomFilters = computed(() => Boolean(
  classroomFilters.readiness || classroomFilters.ordering || search.value.trim() || lifecycleFilter.value !== 'active',
))
const hasCameraFilters = computed(() => Boolean(
  cameraFilters.classroom || cameraFilters.position || cameraFilters.ip_state || cameraFilters.status || cameraFilters.ordering || search.value.trim() || lifecycleFilter.value !== 'active',
))
const hasSubjectFilters = computed(() => Boolean(
  subjectFilters.classroom || subjectFilters.teacher || subjectFilters.ordering || search.value.trim() || lifecycleFilter.value !== 'active',
))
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
watch(sections, (allowedSections) => {
  if (!allowedSections.some((section) => section.id === activeSection.value)) {
    selectSection(defaultClassSection({
      canManage: canManage.value,
      canSchedule: canSchedule.value,
      canManageSubjects: canManageSubjects.value,
      canManageStations: canManageStations.value,
    }))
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
    include_subject: canManageSubjects.value,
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

function buildClassroomQuery(page = classroomPage.value) {
  return {
    page,
    search: search.value.trim(),
    lifecycle: lifecycleFilter.value,
    ...(classroomFilters.readiness ? { readiness: classroomFilters.readiness } : {}),
    ...(classroomFilters.ordering ? { ordering: classroomFilters.ordering } : {}),
  }
}

function buildSubjectQuery(page = subjectPage.value) {
  return {
    page,
    search: search.value.trim(),
    lifecycle: canManage.value ? lifecycleFilter.value : 'active',
    ...(canManage.value && subjectFilters.classroom ? { classroom: subjectFilters.classroom } : {}),
    ...(canManage.value && subjectFilters.teacher ? { teacher: subjectFilters.teacher } : {}),
    ...(canManage.value && subjectFilters.ordering ? { ordering: subjectFilters.ordering } : {}),
  }
}

function buildCameraQuery(page = cameraPage.value) {
  return {
    page,
    search: search.value.trim(),
    lifecycle: lifecycleFilter.value,
    ...(cameraFilters.classroom ? { classroom: cameraFilters.classroom } : {}),
    ...(cameraFilters.position ? { position: cameraFilters.position } : {}),
    ...(cameraFilters.ip_state ? { ip_state: cameraFilters.ip_state } : {}),
    ...(cameraFilters.status ? { status: cameraFilters.status } : {}),
    ...(cameraFilters.ordering ? { ordering: cameraFilters.ordering } : {}),
  }
}

async function loadAllFilterOptions(kind) {
  const results = []
  try {
    for (let page = 1; page <= 10; page += 1) {
      const data = await fetchConfigurationOptions(kind, { page })
      results.push(...(data.results || []))
      if (!data.next) break
    }
  } catch {
    return []
  }
  return results
}

function toggleClassroomSort(field) {
  classroomFilters.ordering = nextTableSort(classroomFilters.ordering, field)
  classroomPage.value = 1
  refreshClassroomCounts().catch((error) => { pageError.value = error.message })
}

function toggleCameraSort(field) {
  cameraFilters.ordering = nextTableSort(cameraFilters.ordering, field)
  cameraPage.value = 1
  refreshCameraPage(1).catch((error) => { pageError.value = error.message })
}

function toggleSubjectSort(field) {
  subjectFilters.ordering = nextTableSort(subjectFilters.ordering, field)
  subjectPage.value = 1
  refreshSubjectPage(1).catch((error) => { pageError.value = error.message })
}

function resetClassroomFilters() {
  classroomFilters.readiness = ''
  classroomFilters.ordering = ''
  search.value = ''
  lifecycleFilter.value = 'active'
  classroomPage.value = 1
  refreshClassroomCounts().catch((error) => { pageError.value = error.message })
}

function resetCameraFilters() {
  cameraFilters.classroom = ''
  cameraFilters.position = ''
  cameraFilters.ip_state = ''
  cameraFilters.status = ''
  cameraFilters.ordering = ''
  search.value = ''
  lifecycleFilter.value = 'active'
  cameraPage.value = 1
  refreshCameraPage(1).catch((error) => { pageError.value = error.message })
}

function resetSubjectFilters() {
  subjectFilters.classroom = ''
  subjectFilters.teacher = ''
  subjectFilters.ordering = ''
  search.value = ''
  lifecycleFilter.value = 'active'
  subjectPage.value = 1
  refreshSubjectPage(1).catch((error) => { pageError.value = error.message })
}

function jumpToRoomCameras(classroom) {
  const nextId = String(classroom.id)
  const unchanged = cameraFilters.classroom === nextId
  cameraFilters.classroom = nextId
  cameraPage.value = 1
  selectSection('cameras')
  if (unchanged) {
    refreshCameraPage(1).catch((error) => { pageError.value = error.message })
  }
}

function jumpToRoomSubjects(classroom) {
  const nextId = String(classroom.id)
  const unchanged = subjectFilters.classroom === nextId
  subjectFilters.classroom = nextId
  subjectPage.value = 1
  selectSection('subjects')
  if (unchanged) {
    refreshSubjectPage(1).catch((error) => { pageError.value = error.message })
  }
}

async function startInlineIpEdit(camera) {
  editingIpCameraId.value = camera.id
  inlineIpValue.value = camera.ip_address || ''
  inlineIpError.value = ''
  await nextTick()
  document.getElementById(`inline-camera-ip-${camera.id}`)?.focus()
}

function cancelInlineIpEdit() {
  if (inlineIpSaving.value) return
  editingIpCameraId.value = null
  inlineIpValue.value = ''
  inlineIpError.value = ''
}

async function saveInlineIp(camera) {
  if (inlineIpSaving.value) return
  inlineIpSaving.value = true
  inlineIpError.value = ''
  try {
    await updateCamera(camera.id, { ip_address: inlineIpValue.value.trim() || null })
    editingIpCameraId.value = null
    inlineIpValue.value = ''
    await refreshCameraPage()
  } catch (error) {
    inlineIpError.value = error.fields?.ip_address?.[0] || error.message || 'Invalid IP address.'
  } finally {
    inlineIpSaving.value = false
  }
}

async function toggleCameraStatus(camera) {
  if (camera.is_archived || togglingCameraId.value === camera.id) return
  togglingCameraId.value = camera.id
  pageError.value = ''
  const nextStatus = camera.status === 'active' ? 'inactive' : 'active'
  try {
    await updateCamera(camera.id, { status: nextStatus })
    await Promise.all([refreshCameraPage(), refreshClassroomCounts()])
  } catch (error) {
    pageError.value = error.message
  } finally {
    togglingCameraId.value = null
  }
}

async function loadPage() {
  loading.value = true
  pageError.value = ''
  try {
    if (!canManage.value) {
      const subjectData = await fetchSubjects(buildSubjectQuery(subjectPage.value))
      subjects.value = subjectData.results
      subjectCount.value = subjectData.count
      classrooms.value = []
      classroomCount.value = 0
      cameras.value = []
      cameraCount.value = 0
      return
    }
    const [classroomData, subjectData, cameraData, optionData, roomChoices, teacherChoices] = await Promise.all([
      fetchClassrooms(buildClassroomQuery(classroomPage.value)),
      canManageSubjects.value ? fetchSubjects(buildSubjectQuery(subjectPage.value)) : Promise.resolve({ results: [], count: 0 }),
      fetchCameras(buildCameraQuery(cameraPage.value)),
      fetchClassManagementOptions(),
      loadAllFilterOptions('classrooms'),
      canManageSubjects.value ? loadAllFilterOptions('teachers') : Promise.resolve([]),
    ])
    classrooms.value = classroomData.results
    classroomCount.value = classroomData.count
    subjects.value = subjectData.results
    subjectCount.value = subjectData.count
    cameras.value = cameraData.results
    cameraCount.value = cameraData.count
    options.value = optionData
    filterClassrooms.value = roomChoices
    filterTeachers.value = teacherChoices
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
    const editing = isEditing.value
    const roomLabel = payload.room_code
    editing
      ? await updateClassroom(editingId.value, payload)
      : await createClassroom(payload)
    if (!editing) classroomPage.value = 1
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
    modal.value = null
    pageSuccess.value = editing
      ? `Updated classroom ${roomLabel}.`
      : `Created classroom ${roomLabel}.`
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
    const editing = isEditing.value
    const subjectLabel = `${payload.subject_code} (${payload.subject_name})`
    editing
      ? await updateSubject(editingId.value, payload)
      : await createSubject(payload)
    if (!editing) subjectPage.value = 1
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
    modal.value = null
    pageSuccess.value = editing
      ? `Updated subject ${subjectLabel}.`
      : `Created subject ${subjectLabel}.`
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
    const editing = isEditing.value
    const cameraLabel = payload.camera_name
    editing
      ? await updateCamera(editingId.value, payload)
      : await createCamera(payload)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
    modal.value = null
    pageSuccess.value = editing
      ? `Updated camera ${cameraLabel}.`
      : `Added camera ${cameraLabel}.`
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
  const includeSubject = canManageSubjects.value && quickForm.include_subject
  const payload = {
    cameras: selectedCameras,
    subject: includeSubject ? {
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
    const roomSummary = quickForm.mode === 'existing'
      ? (quickClassroomDetails.value?.room_code || 'selected classroom')
      : quickForm.room_code
    const subjectSummary = includeSubject && quickForm.subject_code
      ? ` and subject ${quickForm.subject_code}`
      : ''
    modal.value = null
    await loadPage()
    pageSuccess.value = `Quick setup saved for ${roomSummary} with ${selectedCameras.length} camera(s)${subjectSummary}.`
  } catch (error) {
    formError.value = error.message
    fieldErrors.value = error.fields || {}
    await focusFirstInvalid()
  } finally {
    saving.value = false
  }
}

async function refreshClassroomCounts() {
  const page = await fetchClassrooms(buildClassroomQuery(classroomPage.value))
  classrooms.value = page.results
  classroomCount.value = page.count
}

async function refreshClassManagementOptions() {
  const [optionData, roomChoices, teacherChoices] = await Promise.all([
    fetchClassManagementOptions(),
    loadAllFilterOptions('classrooms'),
    canManageSubjects.value ? loadAllFilterOptions('teachers') : Promise.resolve([]),
  ])
  options.value = optionData
  filterClassrooms.value = roomChoices
  filterTeachers.value = teacherChoices
}

async function refreshSubjectPage(page = subjectPage.value) {
  const data = await fetchSubjects(buildSubjectQuery(page))
  subjectPage.value = page
  subjects.value = data.results
  subjectCount.value = data.count
}

async function refreshCameraPage(page = cameraPage.value) {
  const data = await fetchCameras(buildCameraQuery(page))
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
      ? [
          refreshClassroomCounts(),
          ...(canManageSubjects.value ? [refreshSubjectPage()] : []),
          refreshCameraPage(),
        ]
      : [refreshSubjectPage()]
    Promise.all(tasks).catch((error) => {
      pageError.value = error.message
    })
  }, 250)
})

watch(() => classroomFilters.readiness, () => {
  if (!canManage.value) return
  classroomPage.value = 1
  refreshClassroomCounts().catch((error) => { pageError.value = error.message })
})

watch(
  () => [cameraFilters.classroom, cameraFilters.position, cameraFilters.ip_state, cameraFilters.status],
  () => {
    if (!canManage.value) return
    cameraPage.value = 1
    refreshCameraPage(1).catch((error) => { pageError.value = error.message })
  },
)

watch(
  () => [subjectFilters.classroom, subjectFilters.teacher],
  () => {
    if (!canManageSubjects.value) return
    subjectPage.value = 1
    refreshSubjectPage(1).catch((error) => { pageError.value = error.message })
  },
)

async function removeClassroom(classroom) {
  const confirmed = await requestConfirmation({
    title: 'Archive classroom?',
    description: `${classroom.room_code} will be archived. Its subjects, cameras, and history stay preserved and the classroom can be restored.`,
    confirmLabel: 'Archive classroom',
  })
  if (!confirmed) return
  pageError.value = ''
  pageSuccess.value = ''
  try {
    await deleteClassroom(classroom.id)
    classrooms.value = classrooms.value.filter((item) => item.id !== classroom.id)
    classroomCount.value = Math.max(0, classroomCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(classroomCount.value / pageSize))
    classroomPage.value = Math.min(classroomPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
    pageSuccess.value = `Archived classroom ${classroom.room_code}. Historical records remain available.`
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedClassroom(classroom) {
  pageError.value = ''
  pageSuccess.value = ''
  try {
    await restoreClassroom(classroom.id)
    await Promise.all([refreshClassroomCounts(), refreshClassManagementOptions()])
    pageSuccess.value = `Restored classroom ${classroom.room_code} to active records.`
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
  pageSuccess.value = ''
  try {
    await deleteSubject(subject.id)
    subjectCount.value = Math.max(0, subjectCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(subjectCount.value / pageSize))
    subjectPage.value = Math.min(subjectPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
    pageSuccess.value = `Archived subject ${subject.subject_code}. Its sessions and analytics remain available.`
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedSubject(subject) {
  pageError.value = ''
  pageSuccess.value = ''
  try {
    await restoreSubject(subject.id)
    await Promise.all([refreshClassroomCounts(), refreshSubjectPage()])
    pageSuccess.value = `Restored subject ${subject.subject_code} to active records.`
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
  pageSuccess.value = ''
  try {
    await deleteCamera(camera.id)
    cameraCount.value = Math.max(0, cameraCount.value - 1)
    const finalPage = Math.max(1, Math.ceil(cameraCount.value / pageSize))
    cameraPage.value = Math.min(cameraPage.value, finalPage)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
    pageSuccess.value = `Archived camera ${camera.camera_name}. Historical sessions remain available.`
  } catch (error) {
    pageError.value = error.message
  }
}

async function restoreArchivedCamera(camera) {
  pageError.value = ''
  pageSuccess.value = ''
  try {
    await restoreCamera(camera.id)
    await Promise.all([refreshClassroomCounts(), refreshCameraPage()])
    pageSuccess.value = `Restored camera ${camera.camera_name} to active records.`
  } catch (error) {
    pageError.value = error.message
  }
}

onMounted(loadPage)
onUnmounted(() => clearTimeout(classroomSearchTimer))
</script>

<template>
  <AppLayout :page-title="isItAdmin ? 'Infrastructure' : 'Classes'">
    <div class="classes-page max-w-7xl mx-auto space-y-6">
      <section class="app-page-hero classes-hero page-card">
        <div class="classes-hero-copy">
          <h1>{{ isItAdmin ? 'Infrastructure' : 'Classes' }}</h1>
          <p>{{ isItAdmin ? 'Set up classrooms, cameras, and edge stations for your organization.' : canManage ? 'Set up classrooms, cameras, subjects, schedules, and edge stations.' : 'View your assigned subjects and weekly teaching schedule.' }}</p>
          <button v-if="canManage" type="button" class="btn-primary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active'" @click="openQuickSetup">Quick Setup</button>
        </div>
        <img src="/illustrations/classes-hero.webp" width="960" height="640" alt="" aria-hidden="true" class="classes-hero-art">
      </section>

      <nav v-if="canManage && lifecycleFilter === 'active'" class="classes-setup-guide page-card" aria-label="Classroom setup flow">
        <div class="classes-setup-guide-heading">
          <h2>Setup order</h2>
          <p>{{ isItAdmin ? 'Configure classrooms first, assign camera IPs, then register edge stations.' : 'Configure rooms first, assign cameras, then add on-demand subjects or a term schedule.' }}</p>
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

      <div v-if="pageError" class="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
        <span>{{ pageError }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageError = ''">Dismiss</button>
      </div>
      <div v-if="pageSuccess" class="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status" aria-live="polite">
        <span>{{ pageSuccess }}</span>
        <button type="button" class="text-xs font-semibold underline flex-shrink-0" @click="pageSuccess = ''">Dismiss</button>
      </div>

      <div v-if="canManage && !['schedule', 'stations'].includes(activeSection)" class="classes-stats grid grid-cols-1 sm:grid-cols-2 gap-4" :class="canManageSubjects ? 'lg:grid-cols-4' : 'lg:grid-cols-3'">
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 21h18M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16M9 7h2m2 0h2M9 11h2m2 0h2M9 15h6" /></svg></span><div><p>Classrooms</p><strong class="text-right">{{ classroomCount }}</strong><small>{{ lifecycleFilter === 'archived' ? 'Archived rooms' : lifecycleFilter === 'all' ? 'All classroom records' : 'Active classrooms' }}</small></div></div>
        <div v-if="canManageSubjects" class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Zm16 0A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" /></svg></span><div><p>Subjects</p><strong class="text-right">{{ subjectCount }}</strong><small>{{ lifecycleFilter === 'archived' ? 'Archived subjects' : lifecycleFilter === 'all' ? 'All subject records' : 'Active subjects' }}</small></div></div>
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20v-7h16v7M7 13V8h10v5M8 20v-3m8 3v-3M7 4h10" /></svg></span><div><p>Seats</p><strong class="text-right">{{ totalCapacity }}</strong><small>Combined room capacity</small></div></div>
        <div class="stat-card classes-stat-card"><span class="classes-stat-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="6" width="13" height="12" rx="2" /><path d="m16 10 5-3v10l-5-3" /></svg></span><div><p>Cameras</p><strong class="text-right">{{ cameraCount }}</strong><small>Configured sources</small></div></div>
      </div>

      <div class="platform-data-panel page-card overflow-hidden">
        <div class="classes-section-switcher border-b border-gray-200 px-4 py-3" role="tablist" aria-label="Class management sections">
          <div class="classes-section-tabs">
            <button v-for="section in sections" :id="`${section.id}-tab`" :key="section.id" type="button" role="tab" :aria-selected="activeSection === section.id" :aria-controls="`${section.id}-panel`" :class="{ active: activeSection === section.id }" @click="selectSection(section.id)">{{ section.label }} <span v-if="section.count !== undefined">{{ section.count }}</span></button>
          </div>
          <label v-if="!['schedule', 'stations', 'my_schedule'].includes(activeSection)" class="classes-section-search"><span class="sr-only">Search the selected records</span><input v-model="search" type="search" placeholder="Search records…"></label>
        </div>

        <ClassSchedulePanel v-if="activeSection === 'schedule' && canSchedule" />
        <EdgeStationsPanel v-if="activeSection === 'stations' && canManageStations" :classrooms="classrooms" />
        <TeacherSchedulePanel v-if="activeSection === 'my_schedule' && isTeacher" @go-subjects="selectSection('subjects')" />

        <section v-if="activeSection === 'subjects'" id="subjects-panel" class="classes-panel overflow-hidden" role="tabpanel" aria-labelledby="subjects-tab subjects-title">
          <div class="classes-panel-heading classes-panel-header">
            <div>
              <h2 id="subjects-title" class="font-bold text-gray-900">{{ canManage ? 'Subjects' : 'My Subjects' }}</h2>
              <p class="text-xs text-gray-500 mt-1">{{ canManage ? 'On-demand and term classes assigned to teachers. Filter by classroom or teacher, or sort any column.' : 'Subjects assigned to your account. Open any active subject to launch a live session.' }}</p>
            </div>
            <div v-if="canManage" class="classes-panel-actions">
              <span class="classes-count-pill">{{ subjectCount }} {{ subjectCount === 1 ? 'subject' : 'subjects' }}</span>
              <button type="button" class="btn-secondary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active' || !classroomFilterOptions.length" @click="openSubjectCreate()">+ Add Subject</button>
            </div>
          </div>
          <div v-if="canManage" class="classes-table-filters">
            <label class="classes-filter-field">
              <span>Records</span>
              <select v-model="lifecycleFilter" aria-label="Filter subject records">
                <option value="active">Active</option>
                <option value="archived">Archived</option>
                <option value="all">All</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Classroom</span>
              <select v-model="subjectFilters.classroom" aria-label="Filter subjects by classroom">
                <option value="">All classrooms</option>
                <option v-for="room in classroomFilterOptions" :key="room.id" :value="String(room.id)">{{ room.room_code || room.label }}</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Teacher</span>
              <select v-model="subjectFilters.teacher" aria-label="Filter subjects by teacher">
                <option value="">All teachers</option>
                <option v-for="teacher in filterTeachers" :key="teacher.id" :value="String(teacher.id)">{{ teacher.label }}</option>
              </select>
            </label>
            <button v-if="hasSubjectFilters" type="button" class="classes-filter-reset" @click="resetSubjectFilters">Reset</button>
          </div>
          <div v-if="loading" class="p-10 text-center text-sm text-gray-500">Loading classes…</div>
          <div v-else-if="!filteredSubjects.length" class="p-10 text-center text-sm text-gray-500">
            No subjects match the current view.
            <button v-if="canManage && hasSubjectFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetSubjectFilters">Reset filters</button>
          </div>
          <div v-else-if="canManage" class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
              <thead>
                <tr>
                  <th class="px-5 py-3" :aria-sort="sortDirection(subjectFilters.ordering, 'subject_code')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(subjectFilters.ordering, 'subject_code') !== 'none' }" @click="toggleSubjectSort('subject_code')">Subject <span aria-hidden="true">{{ sortArrow(subjectFilters.ordering, 'subject_code') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(subjectFilters.ordering, 'classroom')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(subjectFilters.ordering, 'classroom') !== 'none' }" @click="toggleSubjectSort('classroom')">Classroom <span aria-hidden="true">{{ sortArrow(subjectFilters.ordering, 'classroom') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(subjectFilters.ordering, 'teacher')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(subjectFilters.ordering, 'teacher') !== 'none' }" @click="toggleSubjectSort('teacher')">Teacher <span aria-hidden="true">{{ sortArrow(subjectFilters.ordering, 'teacher') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(subjectFilters.ordering, 'session_count')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(subjectFilters.ordering, 'session_count') !== 'none' }" @click="toggleSubjectSort('session_count')">Sessions <span aria-hidden="true">{{ sortArrow(subjectFilters.ordering, 'session_count') }}</span></button>
                  </th>
                  <th v-if="isSystemAdmin" class="px-5 py-3">Organization</th>
                  <th class="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="subject in filteredSubjects" :key="subject.id">
                  <td data-label="Subject" data-primary class="px-5 py-4">
                    <div class="classes-subject-cell">
                      <div class="flex flex-wrap items-center gap-1.5">
                        <span class="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-bold text-indigo-700">{{ subject.subject_code }}</span>
                        <span v-if="subject.section" class="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{{ subject.section }}</span>
                        <span v-if="subject.is_archived" class="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-600">Archived</span>
                      </div>
                      <strong class="text-sm font-semibold text-gray-900">{{ subject.subject_name }}</strong>
                    </div>
                  </td>
                  <td data-label="Classroom" class="px-5 py-4 text-gray-600">
                    <span class="font-medium text-gray-800">{{ subject.classroom_room_code }}</span>
                    <span v-if="subject.building" class="block text-xs text-gray-500">{{ subject.building }}</span>
                  </td>
                  <td data-label="Teacher" class="px-5 py-4 text-gray-700">{{ subject.teacher_name }}</td>
                  <td data-label="Sessions" class="px-5 py-4 tabular-nums text-gray-600">{{ subject.session_count }}</td>
                  <td v-if="isSystemAdmin" data-label="Organization" class="px-5 py-4 text-gray-600">{{ subject.organization_name }}</td>
                  <td data-label="Actions" data-actions class="px-5 py-4">
                    <div class="platform-row-actions">
                      <RouterLink v-if="!subject.is_archived" :to="`/session?subject=${subject.id}`" class="platform-action-button">Start Session</RouterLink>
                      <button v-if="!subject.is_archived" type="button" class="platform-action-button" @click="openSubjectEdit(subject)">Edit</button>
                      <button v-if="!subject.is_archived" type="button" class="platform-action-button is-alert" @click="removeSubject(subject)">Archive</button>
                      <button v-else type="button" class="platform-action-button" @click="restoreArchivedSubject(subject)">Restore</button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="grid gap-5 p-5 md:grid-cols-2 xl:grid-cols-3">
            <article v-for="subject in filteredSubjects" :key="subject.id" class="classes-subject-card rounded-xl border border-gray-200 p-5">
              <div class="flex items-start justify-between gap-3">
                <div><span class="rounded-md bg-indigo-50 px-2 py-1 text-xs font-bold text-indigo-700">{{ subject.subject_code }}</span><span v-if="subject.is_archived" class="ml-2 rounded-md bg-gray-100 px-2 py-1 text-xs font-semibold text-gray-600">Archived</span><h3 class="mt-3 font-bold text-gray-900">{{ subject.subject_name }}</h3></div>
              </div>
              <dl class="mt-4 space-y-2 text-sm">
                <div class="flex justify-between gap-3"><dt class="text-gray-500">Teacher</dt><dd class="font-medium text-gray-800 text-right">{{ subject.teacher_name }}</dd></div>
                <div class="flex justify-between gap-3"><dt class="text-gray-500">Classroom</dt><dd class="font-medium text-gray-800 text-right">{{ subject.classroom_room_code }}<span v-if="subject.building">, {{ subject.building }}</span></dd></div>
                <div class="flex justify-between gap-3"><dt class="text-gray-500">Sessions</dt><dd class="font-medium text-gray-800">{{ subject.session_count }}</dd></div>
              </dl>
              <RouterLink v-if="!subject.is_archived" :to="`/session?subject=${subject.id}`" class="btn-secondary mt-5 w-full justify-center">Start Session</RouterLink>
            </article>
          </div>
          <PaginationControls class="platform-pagination" :page="subjectPage" :count="subjectCount" :page-size="pageSize" :disabled="loading || subjectPageLoading" @change="changeSubjectPage" />
        </section>

        <section v-if="activeSection === 'classrooms' && canManage" id="classrooms-panel" class="classes-panel overflow-hidden" role="tabpanel" aria-labelledby="classrooms-tab classrooms-title">
          <div class="classes-panel-heading classes-panel-header">
            <div>
              <h2 id="classrooms-title" class="font-bold text-gray-900">Classrooms</h2>
              <p class="text-xs text-gray-500 mt-1">{{ canManageSubjects ? 'Create rooms, track readiness, and click a room’s camera or subject count to inspect its linked records.' : 'Create rooms, track camera readiness, and click a room’s camera count to inspect its linked cameras.' }}</p>
            </div>
            <div class="classes-panel-actions">
              <span class="classes-count-pill">{{ classroomCount }} {{ classroomCount === 1 ? 'room' : 'rooms' }}</span>
              <button type="button" class="btn-secondary justify-center" @click="openClassroomCreate">+ Add Classroom</button>
            </div>
          </div>
          <div class="classes-table-filters">
            <label class="classes-filter-field">
              <span>Records</span>
              <select v-model="lifecycleFilter" aria-label="Filter classroom records">
                <option value="active">Active</option>
                <option value="archived">Archived</option>
                <option value="all">All</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Readiness</span>
              <select v-model="classroomFilters.readiness" aria-label="Filter classrooms by readiness">
                <option value="">All readiness</option>
                <option value="ready">Ready</option>
                <option value="camera">Needs camera</option>
                <option v-if="canManageSubjects" value="subject">Needs subject</option>
                <option value="setup">Needs setup</option>
              </select>
            </label>
            <button v-if="hasClassroomFilters" type="button" class="classes-filter-reset" @click="resetClassroomFilters">Reset</button>
          </div>
          <div v-if="!loading && !filteredClassrooms.length" class="p-10 text-center text-sm text-gray-500">
            No classrooms match the current view.
            <button v-if="hasClassroomFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetClassroomFilters">Reset filters</button>
          </div>
          <div v-else class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
              <thead>
                <tr>
                  <th class="px-5 py-3" :aria-sort="sortDirection(classroomFilters.ordering, 'room_code')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(classroomFilters.ordering, 'room_code') !== 'none' }" @click="toggleClassroomSort('room_code')">Room <span aria-hidden="true">{{ sortArrow(classroomFilters.ordering, 'room_code') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(classroomFilters.ordering, 'building')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(classroomFilters.ordering, 'building') !== 'none' }" @click="toggleClassroomSort('building')">Building <span aria-hidden="true">{{ sortArrow(classroomFilters.ordering, 'building') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(classroomFilters.ordering, 'capacity')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(classroomFilters.ordering, 'capacity') !== 'none' }" @click="toggleClassroomSort('capacity')">Capacity <span aria-hidden="true">{{ sortArrow(classroomFilters.ordering, 'capacity') }}</span></button>
                  </th>
                  <th v-if="canManageSubjects" class="px-5 py-3" :aria-sort="sortDirection(classroomFilters.ordering, 'subject_count')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(classroomFilters.ordering, 'subject_count') !== 'none' }" @click="toggleClassroomSort('subject_count')">Subjects <span aria-hidden="true">{{ sortArrow(classroomFilters.ordering, 'subject_count') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(classroomFilters.ordering, 'camera_count')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(classroomFilters.ordering, 'camera_count') !== 'none' }" @click="toggleClassroomSort('camera_count')">Cameras <span aria-hidden="true">{{ sortArrow(classroomFilters.ordering, 'camera_count') }}</span></button>
                  </th>
                  <th class="px-5 py-3">Readiness</th>
                  <th v-if="isSystemAdmin" class="px-5 py-3">Organization</th>
                  <th v-if="canManage" class="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="classroom in filteredClassrooms" :key="classroom.id">
                  <td data-label="Room" data-primary class="px-5 py-4 font-semibold text-gray-900">{{ classroom.room_code }} <span v-if="classroom.is_archived" class="ml-2 rounded bg-gray-100 px-2 py-1 text-xs text-gray-600">Archived</span></td>
                  <td data-label="Building" class="px-5 py-4 text-gray-600">{{ classroom.building || '—' }}</td>
                  <td data-label="Capacity" class="px-5 py-4 tabular-nums text-gray-600">{{ classroom.capacity || '—' }}</td>
                  <td v-if="canManageSubjects" data-label="Subjects" class="px-5 py-4">
                    <button type="button" class="classes-jump-pill" :title="`View subjects in ${classroom.room_code}`" @click="jumpToRoomSubjects(classroom)">{{ classroom.subject_count }} {{ classroom.subject_count === 1 ? 'subject' : 'subjects' }}</button>
                  </td>
                  <td data-label="Cameras" class="px-5 py-4">
                    <button type="button" class="classes-jump-pill" :title="`View cameras in ${classroom.room_code}`" @click="jumpToRoomCameras(classroom)">{{ classroom.camera_count }} {{ classroom.camera_count === 1 ? 'camera' : 'cameras' }}</button>
                  </td>
                  <td data-label="Readiness" class="px-5 py-4">
                    <span class="inline-flex rounded-full px-2.5 py-1 text-xs font-semibold" :class="classroomReadiness(classroom).badgeClass">{{ classroomReadiness(classroom).label }}</span>
                  </td>
                  <td v-if="isSystemAdmin" data-label="Organization" class="px-5 py-4 text-gray-600">{{ classroom.organization_name }}</td>
                  <td v-if="canManage" data-label="Actions" data-actions class="px-5 py-4"><div class="platform-row-actions"><button v-if="!classroom.is_archived" type="button" class="platform-action-button" @click="openCameraCreate(classroom)">+ Camera</button><button v-if="canManageSubjects && !classroom.is_archived" type="button" class="platform-action-button" @click="openSubjectCreate(classroom)">+ Subject</button><button v-if="!classroom.is_archived" type="button" class="platform-action-button" @click="openClassroomEdit(classroom)">Edit</button><button v-if="!classroom.is_archived" type="button" class="platform-action-button is-alert" @click="removeClassroom(classroom)">Archive</button><button v-else type="button" class="platform-action-button" @click="restoreArchivedClassroom(classroom)">Restore</button></div></td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationControls class="platform-pagination" :page="classroomPage" :count="classroomCount" :page-size="pageSize" :disabled="loading" @change="changeClassroomPage" />
        </section>

        <section v-if="activeSection === 'cameras' && canManage" id="cameras-panel" class="classes-panel overflow-hidden" role="tabpanel" aria-labelledby="cameras-tab camera-setup-title">
          <div class="classes-panel-heading classes-panel-header">
            <div>
              <h2 id="camera-setup-title" class="font-bold text-gray-900">Camera Setup</h2>
              <p class="text-xs text-gray-500 mt-1">Click any IP address to edit inline, or click a camera status pill to toggle Active / Disabled.</p>
            </div>
            <div class="classes-panel-actions">
              <span class="classes-count-pill">{{ cameraCount }} {{ cameraCount === 1 ? 'camera' : 'cameras' }}</span>
              <button type="button" class="btn-secondary justify-center disabled:opacity-50" :disabled="lifecycleFilter !== 'active' || !classroomFilterOptions.length" @click="openCameraCreate()">+ Add Camera</button>
            </div>
          </div>
          <div class="classes-table-filters">
            <label class="classes-filter-field">
              <span>Records</span>
              <select v-model="lifecycleFilter" aria-label="Filter camera records">
                <option value="active">Active</option>
                <option value="archived">Archived</option>
                <option value="all">All</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Classroom</span>
              <select v-model="cameraFilters.classroom" aria-label="Filter cameras by classroom">
                <option value="">All classrooms</option>
                <option v-for="room in classroomFilterOptions" :key="room.id" :value="String(room.id)">{{ room.room_code || room.label }}</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Position</span>
              <select v-model="cameraFilters.position" aria-label="Filter cameras by position">
                <option value="">All positions</option>
                <option v-for="position in options.camera_positions" :key="position.value" :value="position.value">{{ position.label }}</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>IP setup</span>
              <select v-model="cameraFilters.ip_state" aria-label="Filter cameras by IP setup">
                <option value="">All IPs</option>
                <option value="missing">Missing IP</option>
                <option value="set">IP assigned</option>
              </select>
            </label>
            <label class="classes-filter-field">
              <span>Status</span>
              <select v-model="cameraFilters.status" aria-label="Filter cameras by status">
                <option value="">All statuses</option>
                <option v-for="item in options.camera_statuses" :key="item.value" :value="item.value">{{ item.label }}</option>
              </select>
            </label>
            <button v-if="hasCameraFilters" type="button" class="classes-filter-reset" @click="resetCameraFilters">Reset</button>
          </div>
          <div v-if="!loading && !cameras.length" class="p-10 text-center text-sm text-gray-500">
            No cameras match the current view.
            <button v-if="hasCameraFilters" type="button" class="ml-2 font-semibold text-indigo-700 underline" @click="resetCameraFilters">Reset filters</button>
          </div>
          <div v-else class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table classes-data-table w-full text-left text-sm">
              <thead>
                <tr>
                  <th class="px-5 py-3" :aria-sort="sortDirection(cameraFilters.ordering, 'camera_name')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(cameraFilters.ordering, 'camera_name') !== 'none' }" @click="toggleCameraSort('camera_name')">Camera <span aria-hidden="true">{{ sortArrow(cameraFilters.ordering, 'camera_name') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(cameraFilters.ordering, 'classroom')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(cameraFilters.ordering, 'classroom') !== 'none' }" @click="toggleCameraSort('classroom')">Classroom <span aria-hidden="true">{{ sortArrow(cameraFilters.ordering, 'classroom') }}</span></button>
                  </th>
                  <th class="px-5 py-3">IP address</th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(cameraFilters.ordering, 'position')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(cameraFilters.ordering, 'position') !== 'none' }" @click="toggleCameraSort('position')">Position <span aria-hidden="true">{{ sortArrow(cameraFilters.ordering, 'position') }}</span></button>
                  </th>
                  <th class="px-5 py-3" :aria-sort="sortDirection(cameraFilters.ordering, 'status')">
                    <button type="button" class="classes-sort-btn" :class="{ active: sortDirection(cameraFilters.ordering, 'status') !== 'none' }" @click="toggleCameraSort('status')">Status <span aria-hidden="true">{{ sortArrow(cameraFilters.ordering, 'status') }}</span></button>
                  </th>
                  <th v-if="isSystemAdmin" class="px-5 py-3">Organization</th>
                  <th v-if="canManage" class="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="camera in cameras" :key="camera.id">
                  <td data-label="Camera" data-primary class="px-5 py-4 font-semibold text-gray-900">{{ camera.camera_name }} <span v-if="camera.is_archived" class="ml-2 rounded bg-gray-100 px-2 py-1 text-xs text-gray-600">Archived</span></td>
                  <td data-label="Classroom" class="px-5 py-4 text-gray-600">{{ camera.classroom_room_code }}</td>
                  <td data-label="IP address" class="px-5 py-4">
                    <form v-if="editingIpCameraId === camera.id" class="classes-inline-ip-form" @submit.prevent="saveInlineIp(camera)">
                      <div class="classes-inline-ip-row">
                        <input
                          :id="`inline-camera-ip-${camera.id}`"
                          v-model.trim="inlineIpValue"
                          type="text"
                          inputmode="decimal"
                          placeholder="192.168.0.60"
                          :aria-label="`IP address for ${camera.camera_name}`"
                          :disabled="inlineIpSaving"
                          class="classes-inline-ip-input"
                          @keydown.esc.prevent="cancelInlineIpEdit"
                        >
                        <button type="submit" class="classes-inline-ip-save" :disabled="inlineIpSaving">{{ inlineIpSaving ? '…' : 'Save' }}</button>
                        <button type="button" class="classes-inline-ip-cancel" :disabled="inlineIpSaving" @click="cancelInlineIpEdit">Cancel</button>
                      </div>
                      <p v-if="inlineIpError" class="mt-1 text-xs text-red-600" role="alert">{{ inlineIpError }}</p>
                    </form>
                    <button
                      v-else-if="!camera.is_archived"
                      type="button"
                      class="classes-ip-trigger"
                      :class="{ 'is-missing': !camera.ip_address }"
                      :title="camera.ip_address ? `Edit IP for ${camera.camera_name}` : `Assign IP for ${camera.camera_name}`"
                      @click="startInlineIpEdit(camera)"
                    >
                      <span class="font-mono">{{ camera.ip_address || 'Not set' }}</span>
                      <span class="classes-ip-hint">{{ camera.ip_address ? 'Edit' : 'Set IP' }}</span>
                    </button>
                    <span v-else class="font-mono text-gray-500">{{ camera.ip_address || 'Not set' }}</span>
                  </td>
                  <td data-label="Position" class="px-5 py-4 text-gray-600">{{ camera.position_label }}</td>
                  <td data-label="Status" class="px-5 py-4">
                    <button
                      v-if="!camera.is_archived"
                      type="button"
                      class="classes-status-toggle"
                      :class="camera.status === 'active' ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'"
                      :disabled="togglingCameraId === camera.id"
                      :title="camera.status === 'active' ? `Disable ${camera.camera_name}` : `Enable ${camera.camera_name}`"
                      :aria-label="`${camera.camera_name} status ${camera.status_label}. Click to switch.`"
                      @click="toggleCameraStatus(camera)"
                    >
                      {{ togglingCameraId === camera.id ? 'Updating…' : camera.status_label }}
                    </button>
                    <span v-else class="inline-flex rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">{{ camera.status_label }}</span>
                  </td>
                  <td v-if="isSystemAdmin" data-label="Organization" class="px-5 py-4 text-gray-600">{{ camera.organization_name }}</td>
                  <td v-if="canManage" data-label="Actions" data-actions class="px-5 py-4"><div class="platform-row-actions"><button v-if="!camera.is_archived" type="button" class="platform-action-button" @click="openCameraEdit(camera)">Edit</button><button v-if="!camera.is_archived" type="button" class="platform-action-button is-alert" @click="removeCamera(camera)">Archive</button><button v-else type="button" class="platform-action-button" @click="restoreArchivedCamera(camera)">Restore</button></div></td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationControls class="platform-pagination" :page="cameraPage" :count="cameraCount" :page-size="pageSize" :disabled="loading || cameraPageLoading" @change="changeCameraPage" />
        </section>
      </div>
    </div>

    <AppDialog
      :open="Boolean(modal)"
      :labelledby="modalLabelId"
      :describedby="modalDescriptionId"
      :size="modal === 'quick' ? 'xl' : 'md'"
      :panel-class="modalPanelClass"
      :busy="saving"
      @close="closeModal"
    >
      <form v-if="modal === 'quick'" class="app-dialog-form" @submit.prevent="saveQuickSetup">
        <div class="app-dialog-header">
          <div class="app-dialog-heading">
            <h2 id="quick-setup-title" class="app-dialog-title">Quick Classroom Setup</h2>
            <p id="quick-setup-description" class="app-dialog-subtitle">{{ canManageSubjects ? 'Configure the room, cameras, and first subject in one save.' : 'Configure the classroom and its cameras in one save.' }}</p>
          </div>
          <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close quick setup" :disabled="saving" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
          </button>
        </div>

        <div class="app-dialog-body space-y-6">
          <div v-if="formError" class="app-dialog-error" role="alert">{{ formError }}</div>

          <section>
            <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-3">
                <span class="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">1</span>
                <h3 class="app-dialog-section-title">Classroom</h3>
              </div>
              <div v-if="classrooms.length" class="app-segmented-tabs" role="group" aria-label="Classroom setup mode">
                <button type="button" class="app-segmented-tab" :class="{ 'is-active': quickForm.mode === 'existing' }" @click="quickForm.mode = 'existing'">Use existing</button>
                <button type="button" class="app-segmented-tab" :class="{ 'is-active': quickForm.mode === 'new' }" @click="quickForm.mode = 'new'">Create new</button>
              </div>
            </div>
            <div v-if="quickForm.mode === 'existing'" class="app-dialog-field">
              <label for="quick-classroom">Classroom *</label>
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
              <span v-if="nestedError('classroom_id')" id="quick-classroom-error" class="app-field-error">{{ nestedError('classroom_id') }}</span>
            </div>
            <div v-else class="grid gap-4 sm:grid-cols-2">
              <div v-if="isSystemAdmin" class="app-dialog-field sm:col-span-2">
                <label for="quick-organization">Organization *</label>
                <SearchablePicker v-model="quickForm.organization" :loader="loadOrganizationOptions" required placeholder="Select organization" select-label="Quick Setup organization" search-label="Search Quick Setup organizations" search-placeholder="Search organization name or code…" control-id="quick-organization" :invalid="Boolean(nestedError('classroom', 'organization'))" :describedby="nestedError('classroom', 'organization') ? 'quick-organization-error' : ''" />
                <span v-if="nestedError('classroom', 'organization')" id="quick-organization-error" class="app-field-error">{{ nestedError('classroom', 'organization') }}</span>
              </div>
              <label class="app-dialog-field">
                <span>Room code *</span>
                <input v-model.trim="quickForm.room_code" v-bind="errorAttributes(nestedError('classroom', 'room_code'), 'quick-room-code')" required maxlength="30" placeholder="e.g. ROOM-204" class="app-dialog-input">
                <span v-if="nestedError('classroom', 'room_code')" id="quick-room-code-error" class="app-field-error">{{ nestedError('classroom', 'room_code') }}</span>
              </label>
              <label class="app-dialog-field">
                <span>Building</span>
                <input v-model.trim="quickForm.building" v-bind="errorAttributes(nestedError('classroom', 'building'), 'quick-building')" maxlength="100" placeholder="e.g. Main Building" class="app-dialog-input">
                <span v-if="nestedError('classroom', 'building')" id="quick-building-error" class="app-field-error">{{ nestedError('classroom', 'building') }}</span>
              </label>
              <label class="app-dialog-field sm:col-span-2">
                <span>Capacity</span>
                <input v-model="quickForm.capacity" v-bind="errorAttributes(nestedError('classroom', 'capacity'), 'quick-capacity')" type="number" min="1" max="10000" placeholder="Optional" class="app-dialog-input">
                <span v-if="nestedError('classroom', 'capacity')" id="quick-capacity-error" class="app-field-error">{{ nestedError('classroom', 'capacity') }}</span>
              </label>
            </div>
          </section>

          <section class="app-dialog-section">
            <div class="mb-1 flex items-center gap-3">
              <span class="flex h-7 w-7 items-center justify-center rounded-full bg-teal-100 text-xs font-bold text-teal-700">2</span>
              <h3 class="app-dialog-section-title">Cameras</h3>
            </div>
            <p class="mb-3 ml-10 app-dialog-hint">Select every position you want to configure. Names are generated automatically unless you enter your own.</p>
            <div class="divide-y divide-gray-200">
              <div v-for="camera in quickForm.cameras" :key="camera.position" class="py-3" :class="camera.configured ? 'opacity-60' : ''">
                <label class="flex min-h-10 cursor-pointer items-center gap-2.5 text-sm font-semibold text-gray-800">
                  <input v-model="camera.selected" type="checkbox" :disabled="camera.configured" class="h-4 w-4 rounded border-gray-300">
                  <span>{{ camera.label }}</span>
                  <span v-if="camera.configured" class="ml-auto text-xs font-normal text-gray-500">Already configured</span>
                </label>
                <div v-if="camera.selected" class="mt-2.5 grid gap-3 pl-6 sm:grid-cols-2">
                  <div>
                    <input v-model.trim="camera.camera_name" v-bind="errorAttributes(quickCameraError(camera, 'camera_name'), `quick-camera-${camera.position}-name`)" :placeholder="generatedCameraName(camera)" maxlength="50" class="app-dialog-input">
                    <span v-if="quickCameraError(camera, 'camera_name')" :id="`quick-camera-${camera.position}-name-error`" class="mt-1 app-field-error">{{ quickCameraError(camera, 'camera_name') }}</span>
                  </div>
                  <div>
                    <input v-model.trim="camera.ip_address" v-bind="errorAttributes(quickCameraError(camera, 'ip_address'), `quick-camera-${camera.position}-ip`)" inputmode="decimal" placeholder="Camera IP, e.g. 192.168.0.60" class="app-dialog-input">
                    <span v-if="quickCameraError(camera, 'ip_address')" :id="`quick-camera-${camera.position}-ip-error`" class="mt-1 app-field-error">{{ quickCameraError(camera, 'ip_address') }}</span>
                  </div>
                  <span v-if="quickCameraError(camera, 'position')" class="sm:col-span-2 app-field-error">{{ quickCameraError(camera, 'position') }}</span>
                </div>
              </div>
            </div>
            <span v-if="nestedError('cameras')" class="mt-2 app-field-error">{{ nestedError('cameras') }}</span>
          </section>

          <section v-if="canManageSubjects" class="app-dialog-section">
            <div class="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div class="flex items-center gap-3">
                  <span class="flex h-7 w-7 items-center justify-center rounded-full bg-violet-100 text-xs font-bold text-violet-700">3</span>
                  <h3 class="app-dialog-section-title">First subject</h3>
                </div>
                <p class="ml-10 mt-1 app-dialog-hint">Optional: you can add more subjects later.</p>
              </div>
              <label class="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-medium text-gray-700">
                <input v-model="quickForm.include_subject" type="checkbox" class="h-4 w-4 rounded border-gray-300">
                <span>Add subject</span>
              </label>
            </div>
            <div v-if="quickForm.include_subject" class="mt-4 grid gap-4 sm:grid-cols-2">
              <label class="app-dialog-field">
                <span>Subject code *</span>
                <input v-model.trim="quickForm.subject_code" v-bind="errorAttributes(nestedError('subject', 'subject_code'), 'quick-subject-code')" required maxlength="30" placeholder="e.g. IT-301" class="app-dialog-input">
                <span v-if="nestedError('subject', 'subject_code')" id="quick-subject-code-error" class="app-field-error">{{ nestedError('subject', 'subject_code') }}</span>
              </label>
              <label class="app-dialog-field">
                <span>Subject name *</span>
                <input v-model.trim="quickForm.subject_name" v-bind="errorAttributes(nestedError('subject', 'subject_name'), 'quick-subject-name')" required maxlength="150" placeholder="e.g. Data Structures" class="app-dialog-input">
                <span v-if="nestedError('subject', 'subject_name')" id="quick-subject-name-error" class="app-field-error">{{ nestedError('subject', 'subject_name') }}</span>
              </label>
              <div class="app-dialog-field sm:col-span-2">
                <label for="quick-teacher">Teacher *</label>
                <SearchablePicker v-model="quickForm.teacher" :loader="loadQuickTeacherOptions" :refresh-key="quickOrganizationId" required placeholder="Select teacher" select-label="Quick Setup teacher" search-label="Search Quick Setup teachers" search-placeholder="Search teacher name, username, or email…" control-id="quick-teacher" :invalid="Boolean(nestedError('subject', 'teacher'))" :describedby="nestedError('subject', 'teacher') ? 'quick-teacher-error' : ''" />
                <span v-if="nestedError('subject', 'teacher')" id="quick-teacher-error" class="app-field-error">{{ nestedError('subject', 'teacher') }}</span>
              </div>
            </div>
          </section>

          <div class="app-review-summary" aria-label="Quick setup summary">
            <span><span class="app-review-summary-label">Classroom:</span> <strong>{{ quickForm.mode === 'existing' ? (quickClassroomDetails?.room_code || 'Select classroom') : (quickForm.room_code || 'New room') }}</strong></span>
            <span><span class="app-review-summary-label">Cameras:</span> <strong>{{ quickSelectedCameras.length ? quickSelectedCameras.map(c => c.label).join(', ') : 'None selected' }}</strong></span>
            <span v-if="canManageSubjects && quickForm.include_subject"><span class="app-review-summary-label">Subject:</span> <strong>{{ quickForm.subject_code || 'Pending code' }}</strong></span>
          </div>
        </div>

        <div class="app-dialog-footer app-dialog-footer-split">
          <p class="app-dialog-hint">
            {{ quickSelectedCameras.length ? `${quickSelectedCameras.length} camera(s) ready to save${canManageSubjects && quickForm.include_subject ? ' · 1 subject' : ''}` : 'Select at least one camera position to complete setup.' }}
          </p>
          <div class="app-dialog-footer-actions flex flex-wrap gap-2.5">
            <button type="button" class="btn-secondary" :disabled="saving" @click="closeModal">Cancel</button>
            <button type="submit" class="btn-primary" :disabled="saving || !quickSelectedCameras.length">{{ saving ? 'Saving everything…' : 'Complete Setup' }}</button>
          </div>
        </div>
      </form>

      <form v-else-if="modal === 'classroom'" class="app-dialog-form" @submit.prevent="saveClassroom">
        <div class="app-dialog-header">
          <div class="app-dialog-heading">
            <h2 id="classroom-form-title" class="app-dialog-title">{{ isEditing ? 'Edit Classroom' : 'Add Classroom' }}</h2>
          </div>
          <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close classroom form" :disabled="saving" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
          </button>
        </div>
        <div class="app-dialog-body grid gap-4 sm:grid-cols-2">
          <div v-if="formError" class="app-dialog-error sm:col-span-2" role="alert">{{ formError }}</div>
          <div v-if="isSystemAdmin" class="app-dialog-field sm:col-span-2">
            <label for="classroom-organization">Organization *</label>
            <SearchablePicker v-model="classroomForm.organization" :loader="loadOrganizationOptions" required placeholder="Select organization" select-label="Classroom organization" search-label="Search classroom organizations" search-placeholder="Search organization name or code…" control-id="classroom-organization" :invalid="Boolean(firstError('organization'))" :describedby="firstError('organization') ? 'classroom-organization-error' : ''" />
            <span v-if="firstError('organization')" id="classroom-organization-error" class="app-field-error">{{ firstError('organization') }}</span>
          </div>
          <label class="app-dialog-field">
            <span>Room code *</span>
            <input v-model.trim="classroomForm.room_code" v-bind="errorAttributes(firstError('room_code'), 'classroom-room-code')" required maxlength="30" placeholder="e.g. ROOM-204" class="app-dialog-input">
            <span v-if="firstError('room_code')" id="classroom-room-code-error" class="app-field-error">{{ firstError('room_code') }}</span>
          </label>
          <label class="app-dialog-field">
            <span>Building</span>
            <input v-model.trim="classroomForm.building" v-bind="errorAttributes(firstError('building'), 'classroom-building')" maxlength="100" placeholder="e.g. Main Building" class="app-dialog-input">
            <span v-if="firstError('building')" id="classroom-building-error" class="app-field-error">{{ firstError('building') }}</span>
          </label>
          <label class="app-dialog-field sm:col-span-2">
            <span>Capacity</span>
            <input v-model="classroomForm.capacity" v-bind="errorAttributes(firstError('capacity'), 'classroom-capacity')" type="number" min="1" max="10000" placeholder="Optional" class="app-dialog-input">
            <span v-if="firstError('capacity')" id="classroom-capacity-error" class="app-field-error">{{ firstError('capacity') }}</span>
          </label>
        </div>
        <div class="app-dialog-footer">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeModal">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Classroom' }}</button>
        </div>
      </form>

      <form v-else-if="modal === 'subject'" class="app-dialog-form" @submit.prevent="saveSubject">
        <div class="app-dialog-header">
          <div class="app-dialog-heading">
            <h2 id="subject-form-title" class="app-dialog-title">{{ isEditing ? 'Edit Subject' : 'Add Subject' }}</h2>
          </div>
          <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close subject form" :disabled="saving" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
          </button>
        </div>
        <div class="app-dialog-body grid gap-4 sm:grid-cols-2">
          <div v-if="formError" class="app-dialog-error sm:col-span-2" role="alert">{{ formError }}</div>
          <label class="app-dialog-field">
            <span>Subject code *</span>
            <input v-model.trim="subjectForm.subject_code" v-bind="errorAttributes(firstError('subject_code'), 'subject-code')" required maxlength="30" placeholder="e.g. IT-301" class="app-dialog-input">
            <span v-if="firstError('subject_code')" id="subject-code-error" class="app-field-error">{{ firstError('subject_code') }}</span>
          </label>
          <label class="app-dialog-field">
            <span>Subject name *</span>
            <input v-model.trim="subjectForm.subject_name" v-bind="errorAttributes(firstError('subject_name'), 'subject-name')" required maxlength="150" placeholder="e.g. Data Structures" class="app-dialog-input">
            <span v-if="firstError('subject_name')" id="subject-name-error" class="app-field-error">{{ firstError('subject_name') }}</span>
          </label>
          <div class="app-dialog-field">
            <label for="subject-classroom">Classroom *</label>
            <SearchablePicker v-model="subjectForm.classroom" :loader="loadClassroomOptions" required placeholder="Select classroom" select-label="Subject classroom" search-label="Search subject classrooms" search-placeholder="Search room, building, or organization…" control-id="subject-classroom" :invalid="Boolean(firstError('classroom'))" :describedby="firstError('classroom') ? 'subject-classroom-error' : ''" @selected="selectSubjectClassroom" />
            <span v-if="firstError('classroom')" id="subject-classroom-error" class="app-field-error">{{ firstError('classroom') }}</span>
          </div>
          <div class="app-dialog-field">
            <label for="subject-teacher">Teacher *</label>
            <SearchablePicker v-model="subjectForm.teacher" :loader="loadSubjectTeacherOptions" :refresh-key="subjectClassroomOrganization" required placeholder="Select teacher" select-label="Subject teacher" search-label="Search subject teachers" search-placeholder="Search teacher name, username, or email…" control-id="subject-teacher" :invalid="Boolean(firstError('teacher'))" :describedby="firstError('teacher') ? 'subject-teacher-error' : ''" />
            <span v-if="firstError('teacher')" id="subject-teacher-error" class="app-field-error">{{ firstError('teacher') }}</span>
          </div>
        </div>
        <div class="app-dialog-footer">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeModal">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Subject' }}</button>
        </div>
      </form>

      <form v-else class="app-dialog-form" @submit.prevent="saveCamera">
        <div class="app-dialog-header">
          <div class="app-dialog-heading">
            <h2 id="camera-form-title" class="app-dialog-title">{{ isEditing ? 'Edit Camera' : 'Add Camera' }}</h2>
          </div>
          <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close camera form" :disabled="saving" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
          </button>
        </div>
        <div class="app-dialog-body grid gap-4 sm:grid-cols-2">
          <div v-if="formError" class="app-dialog-error sm:col-span-2" role="alert">{{ formError }}</div>
          <div class="app-dialog-field sm:col-span-2">
            <label for="camera-classroom">Classroom *</label>
            <SearchablePicker v-model="cameraForm.classroom" :loader="loadClassroomOptions" required placeholder="Select classroom" select-label="Camera classroom" search-label="Search camera classrooms" search-placeholder="Search room, building, or organization…" control-id="camera-classroom" :invalid="Boolean(firstError('classroom'))" :describedby="firstError('classroom') ? 'camera-classroom-error' : ''" />
            <span v-if="firstError('classroom')" id="camera-classroom-error" class="app-field-error">{{ firstError('classroom') }}</span>
          </div>
          <label class="app-dialog-field sm:col-span-2">
            <span>Camera name *</span>
            <input v-model.trim="cameraForm.camera_name" v-bind="errorAttributes(firstError('camera_name'), 'camera-name')" required maxlength="50" class="app-dialog-input">
            <span v-if="firstError('camera_name')" id="camera-name-error" class="app-field-error">{{ firstError('camera_name') }}</span>
          </label>
          <label class="app-dialog-field sm:col-span-2">
            <span>Camera IP address</span>
            <input v-model.trim="cameraForm.ip_address" id="camera-ip" inputmode="decimal" placeholder="e.g. 192.168.0.60" :aria-invalid="Boolean(firstError('ip_address'))" :aria-describedby="firstError('ip_address') ? 'camera-ip-help camera-ip-error' : 'camera-ip-help'" class="app-dialog-input">
            <span id="camera-ip-help" class="app-dialog-hint">Required for live availability checks and exact RTSP source mapping.</span>
            <span v-if="firstError('ip_address')" id="camera-ip-error" class="app-field-error">{{ firstError('ip_address') }}</span>
          </label>
          <label class="app-dialog-field">
            <span>Position *</span>
            <select v-model="cameraForm.position" v-bind="errorAttributes(firstError('position'), 'camera-position')" required class="app-dialog-select">
              <option v-for="position in options.camera_positions" :key="position.value" :value="position.value">{{ position.label }}</option>
            </select>
            <span v-if="firstError('position')" id="camera-position-error" class="app-field-error">{{ firstError('position') }}</span>
          </label>
          <label class="app-dialog-field">
            <span>Status *</span>
            <select v-model="cameraForm.status" v-bind="errorAttributes(firstError('status'), 'camera-status')" required class="app-dialog-select">
              <option v-for="status in options.camera_statuses" :key="status.value" :value="status.value">{{ status.label }}</option>
            </select>
            <span v-if="firstError('status')" id="camera-status-error" class="app-field-error">{{ firstError('status') }}</span>
          </label>
        </div>
        <div class="app-dialog-footer">
          <button type="button" class="btn-secondary" :disabled="saving" @click="closeModal">Cancel</button>
          <button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save Camera' }}</button>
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
