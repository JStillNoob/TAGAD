<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { apiRequest } from '../api'
import AppDialog from './AppDialog.vue'

const props = defineProps({
  sessionId: { type: Number, required: true },
  camera: { type: Object, required: true },
})
const emit = defineEmits(['close'])
const canvas = ref(null)
const showDetections = ref(true)
const hasFrame = ref(false)
const message = ref('Waiting for camera preview…')
const colors = { detecting: '#ffffff', confirmed: '#35f2a5', unclassified: '#ffd65a' }
const boxes = ref([])
const selectedId = ref(null)
const tracks = computed(() => boxes.value.filter(box => box.track_id != null))
const selectedTrack = computed(() => tracks.value.find(box => box.track_id === selectedId.value) ?? tracks.value[0])
const geometry = [
  ['mean_yaw', 'Yaw', '°'], ['mean_pitch', 'Pitch', '°'], ['mean_roll', 'Roll', '°'],
  ['mean_Gh', 'Horizontal gaze ratio', ''], ['mean_Gv', 'Vertical gaze ratio', ''],
]
const blendshapes = computed(() => Object.entries(selectedTrack.value?.features ?? {}).filter(([name]) => name.startsWith('bs_')))
const PREVIEW_POLL_INTERVAL_MS = 100
let image = null
let lastJpeg = ''
let consecutiveMisses = 0
let closed = false
let timer
let request

function resultLabel(box) {
  return box.result ?? (box.state === 'detecting' ? 'Detecting' : 'Unclassified')
}

function valueLabel(value, unit = '', decimals = 2) {
  return value == null ? '-' : `${value.toFixed(decimals)}${unit}`
}

function featureLabel(key) {
  const [statistic, feature] = key.split('_')
  const label = geometry.find(([name]) => name === `mean_${feature}`)?.[1] ?? feature
  return `${statistic === 'std' ? 'SD' : 'Mean'} ${label.toLowerCase()}`
}

function draw() {
  if (!image || !canvas.value) return
  const { naturalWidth: width, naturalHeight: height } = image
  const surface = canvas.value
  if (surface.width !== width || surface.height !== height) {
    surface.width = width
    surface.height = height
  }
  const ctx = surface.getContext('2d')
  ctx.drawImage(image, 0, 0)
  if (!showDetections.value) return
  ctx.font = 'bold 13px sans-serif'
  ctx.textBaseline = 'top'
  for (const box of boxes.value) {
    const rect = [
      box.left * width / 1000, box.top * height / 1000,
      (box.right - box.left) * width / 1000, (box.bottom - box.top) * height / 1000,
    ]
    ctx.lineWidth = 4
    ctx.strokeStyle = '#101629'
    ctx.strokeRect(...rect)
    ctx.lineWidth = 2
    ctx.strokeStyle = colors[box.state]
    ctx.strokeRect(...rect)
    if (box.track_id != null) {
      const label = `#${box.track_id} · ${resultLabel(box)}`
      const labelWidth = Math.min(width, ctx.measureText(label).width + 8)
      const x = Math.max(0, Math.min(rect[0], width - labelWidth))
      const y = Math.max(0, rect[1] - 18)
      ctx.fillStyle = '#101629'
      ctx.fillRect(x, y, labelWidth, 18)
      ctx.fillStyle = colors[box.state]
      ctx.fillText(label, x + 4, y + 2, labelWidth - 8)
    }
  }
}

function clearFrame() {
  image = null
  lastJpeg = ''
  boxes.value = []
  hasFrame.value = false
  const surface = canvas.value
  surface?.getContext('2d')?.clearRect(0, 0, surface.width, surface.height)
}

async function poll(startedAt) {
  if (closed) return
  const tickStarted = Date.now()
  request = new AbortController()
  const timeout = setTimeout(() => request.abort(), 3000)
  try {
    const frame = await apiRequest(
      `/api/auth/sessions/${props.sessionId}/cameras/${props.camera.id}/preview/`,
      { signal: request.signal, cache: 'no-store' },
    )
    if (closed) return
    if (frame) {
      consecutiveMisses = 0
      if (frame.jpeg !== lastJpeg) {
        const nextImage = new Image()
        nextImage.src = `data:image/jpeg;base64,${frame.jpeg}`
        await nextImage.decode()
        if (closed) return
        image = nextImage
        lastJpeg = frame.jpeg
      }
      boxes.value = frame.boxes
      draw()
      hasFrame.value = true
      message.value = ''
    } else {
      consecutiveMisses += 1
      const unavailable = (hasFrame.value && consecutiveMisses >= 3) || (!hasFrame.value && Date.now() - startedAt >= 6000)
      if (unavailable) {
        clearFrame()
        message.value = 'Preview unavailable. Retrying…'
      }
    }
  } catch (error) {
    if (closed) return
    if ([401, 403, 404].includes(error.status)) {
      clearFrame()
      message.value = 'Preview is no longer available for this session.'
      return
    }
    consecutiveMisses += 1
    if (!hasFrame.value || consecutiveMisses >= 3) {
      clearFrame()
      message.value = 'Preview unavailable. Retrying…'
    }
  } finally {
    clearTimeout(timeout)
  }
  if (!closed) {
    const elapsed = Date.now() - tickStarted
    timer = setTimeout(() => poll(startedAt), Math.max(15, PREVIEW_POLL_INTERVAL_MS - elapsed))
  }
}

function closeWhenHidden() {
  if (document.hidden) emit('close')
}

watch(showDetections, draw)
onMounted(() => {
  document.addEventListener('visibilitychange', closeWhenHidden)
  poll(Date.now())
})
onUnmounted(() => {
  closed = true
  clearTimeout(timer)
  request?.abort()
  clearFrame()
  document.removeEventListener('visibilitychange', closeWhenHidden)
})
</script>

<template>
  <AppDialog open labelledby="camera-preview-title" size="xl" panel-class="classes-dialog-panel-wide" @close="$emit('close')">
    <div class="app-dialog-shell">
      <div class="app-dialog-header">
        <div class="app-dialog-heading">
          <h2 id="camera-preview-title" class="app-dialog-title">{{ camera.name }} preview</h2>
          <p class="app-dialog-subtitle">Live detection check. Video frames are never recorded or stored.</p>
        </div>
        <button type="button" data-dialog-close class="app-dialog-close" aria-label="Close camera preview" @click="$emit('close')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6 18 18M18 6 6 18" /></svg>
        </button>
      </div>

      <div class="app-dialog-body space-y-4">
        <p v-if="message" class="border-b border-gray-200 pb-4 text-sm text-gray-600" role="status">{{ message }}</p>
        <canvas v-show="hasFrame" ref="canvas" class="mx-auto max-h-[56dvh] max-w-full rounded-xl" role="img" :aria-label="`Latest analyzed frame from ${camera.name}`" />

        <div class="flex flex-wrap items-center justify-between gap-3">
          <label class="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold">
            <input v-model="showDetections" type="checkbox" class="h-4 w-4 rounded border-gray-300">
            <span>Show detections</span>
          </label>
          <ul v-if="showDetections" class="flex flex-wrap gap-x-4 gap-y-2 text-xs" aria-label="Detection box legend">
            <li v-for="(color, state) in colors" :key="state" class="flex items-center gap-2 capitalize">
              <span aria-hidden="true" class="size-3 rounded-sm border border-gray-500" :style="{ backgroundColor: color }" />
              {{ state }}
            </li>
          </ul>
        </div>

        <section v-if="showDetections && selectedTrack" class="app-dialog-section space-y-3" aria-labelledby="preview-signals-title">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h3 id="preview-signals-title" class="app-dialog-section-title">Pipeline readings</h3>
            <label class="flex items-center gap-2 text-sm font-medium">
              <span>Track</span>
              <select :value="selectedTrack.track_id" class="app-dialog-select w-auto min-w-24" @change="selectedId = Number($event.target.value)">
                <option v-for="track in tracks" :key="track.track_id" :value="track.track_id">#{{ track.track_id }}</option>
              </select>
            </label>
          </div>
          <dl class="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            <div><dt class="text-xs text-gray-500">Engagement estimate</dt><dd class="font-semibold">{{ resultLabel(selectedTrack) }}</dd></div>
            <div><dt class="text-xs text-gray-500">Face model class</dt><dd>{{ selectedTrack.raw_state || '-' }}</dd></div>
            <div><dt class="text-xs text-gray-500">Peak class probability</dt><dd>{{ valueLabel(selectedTrack.state_score == null ? null : selectedTrack.state_score * 100, '%', 1) }}</dd></div>
            <div><dt class="text-xs text-gray-500">Temporal attention</dt><dd>{{ selectedTrack.attention || (selectedTrack.features ? 'Warming up' : '-') }}</dd></div>
            <div><dt class="text-xs text-gray-500">Attention decision margin</dt><dd>{{ valueLabel(selectedTrack.attention_margin) }}</dd></div>
            <div v-for="[feature, label, unit] in geometry" :key="feature">
              <dt class="text-xs text-gray-500">{{ label }}</dt><dd>{{ valueLabel(selectedTrack.features?.[feature], unit) }}</dd>
            </div>
          </dl>
          <p v-if="!selectedTrack.features" class="text-sm text-gray-500">Facial measurements are unavailable for this frame.</p>
          <details v-if="blendshapes.length || selectedTrack.attention_features" class="border-t border-gray-200 pt-2">
            <summary class="min-h-11 cursor-pointer py-2.5 text-sm font-semibold">Model inputs</summary>
            <div v-if="blendshapes.length" class="mb-3">
              <h4 class="mb-1 text-sm font-semibold">Facial blendshapes</h4>
              <dl class="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                <div v-for="[feature, value] in blendshapes" :key="feature">
                  <dt class="break-all text-gray-500">{{ feature.slice(3) }}</dt><dd>{{ valueLabel(value, '', 3) }}</dd>
                </div>
              </dl>
            </div>
            <div v-if="selectedTrack.attention_features">
              <h4 class="mb-1 text-sm font-semibold">Temporal attention inputs</h4>
              <dl class="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                <div v-for="(value, feature) in selectedTrack.attention_features" :key="feature">
                  <dt class="text-gray-500">{{ featureLabel(feature) }}</dt><dd>{{ valueLabel(value, /yaw|pitch|roll/.test(feature) ? '°' : '', 3) }}</dd>
                </div>
              </dl>
            </div>
          </details>
        </section>
      </div>

      <div class="app-dialog-footer">
        <button type="button" class="btn-secondary" @click="$emit('close')">Close Preview</button>
      </div>
    </div>
  </AppDialog>
</template>
