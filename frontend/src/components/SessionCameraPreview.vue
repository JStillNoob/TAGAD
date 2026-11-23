<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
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
let image = null
let boxes = []
let closed = false
let timer
let request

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
  for (const box of boxes) {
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
  }
}

function clearFrame() {
  image = null
  boxes = []
  hasFrame.value = false
  const surface = canvas.value
  surface?.getContext('2d')?.clearRect(0, 0, surface.width, surface.height)
}

async function poll(startedAt) {
  if (closed) return
  request = new AbortController()
  const timeout = setTimeout(() => request.abort(), 3000)
  try {
    const frame = await apiRequest(
      `/api/auth/sessions/${props.sessionId}/cameras/${props.camera.id}/preview/`,
      { signal: request.signal, cache: 'no-store' },
    )
    if (closed) return
    if (frame) {
      const nextImage = new Image()
      nextImage.src = `data:image/jpeg;base64,${frame.jpeg}`
      await nextImage.decode()
      if (closed) return
      image = nextImage
      boxes = frame.boxes
      draw()
      hasFrame.value = true
      message.value = ''
    } else {
      const unavailable = hasFrame.value || Date.now() - startedAt >= 6000
      clearFrame()
      if (unavailable) message.value = 'Preview unavailable. Retrying…'
    }
  } catch (error) {
    if (closed) return
    clearFrame()
    if ([401, 403, 404].includes(error.status)) {
      message.value = 'Preview is no longer available for this session.'
      return
    }
    message.value = 'Preview unavailable. Retrying…'
  } finally {
    clearTimeout(timeout)
  }
  if (!closed) timer = setTimeout(() => poll(startedAt), 650)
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
  <AppDialog open labelledby="camera-preview-title" panel-class="classes-dialog-panel-wide" @close="$emit('close')">
    <div class="space-y-4 p-5">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <h2 id="camera-preview-title" class="text-xl font-semibold">{{ camera.name }} preview</h2>
        <button type="button" class="btn-secondary" @click="$emit('close')">Close Preview</button>
      </div>
      <p v-if="message" class="rounded-xl border border-gray-200 p-4 text-sm" role="status">{{ message }}</p>
      <canvas v-show="hasFrame" ref="canvas" class="mx-auto max-h-[60dvh] max-w-full rounded-xl" role="img" :aria-label="`Latest analyzed frame from ${camera.name}`" />
      <label class="flex min-h-11 items-center gap-2 text-sm font-semibold">
        <input v-model="showDetections" type="checkbox">
        Show detections
      </label>
      <ul v-if="showDetections" class="flex flex-wrap gap-x-4 gap-y-2 text-xs" aria-label="Detection box legend">
        <li v-for="(color, state) in colors" :key="state" class="flex items-center gap-2 capitalize">
          <span aria-hidden="true" class="size-3 rounded-sm border border-gray-500" :style="{ backgroundColor: color }" />
          {{ state }}
        </li>
      </ul>
    </div>
  </AppDialog>
</template>
