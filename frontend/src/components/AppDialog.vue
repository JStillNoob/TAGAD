<script>
let openDialogCount = 0

function syncDocumentScrollLock(delta) {
  openDialogCount = Math.max(0, openDialogCount + delta)
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('has-open-dialog', openDialogCount > 0)
  }
}
</script>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

const SIZE_CLASSES = {
  sm: 'app-dialog-size-sm',
  md: 'app-dialog-size-md',
  lg: 'app-dialog-size-lg',
  xl: 'app-dialog-size-xl',
}

const props = defineProps({
  open: Boolean,
  labelledby: { type: String, required: true },
  describedby: { type: String, default: '' },
  panelClass: { type: String, default: '' },
  size: { type: String, default: '' },
  busy: Boolean,
  initialFocus: { type: String, default: '' },
  closeOnBackdrop: { type: Boolean, default: true },
})
const emit = defineEmits(['close'])
const dialog = ref(null)
let opener = null
let countedOpen = false

const resolvedPanelClass = computed(() => [
  SIZE_CLASSES[props.size] || '',
  props.panelClass,
])

async function focusInitialControl() {
  await nextTick()
  const preferred = props.initialFocus
    ? dialog.value?.querySelector(props.initialFocus)
    : null
  const fallback = dialog.value?.querySelector(
    '[autofocus], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), button:not([disabled]):not([data-dialog-close]), a[href], button:not([disabled])',
  )
  ;(preferred || fallback)?.focus()
}

function setCountedOpen(nextState) {
  if (nextState === countedOpen) return
  countedOpen = nextState
  syncDocumentScrollLock(nextState ? 1 : -1)
}

watch(
  () => props.open,
  async (open) => {
    if (!open) {
      if (dialog.value?.open) dialog.value.close()
      setCountedOpen(false)
      return
    }
    await nextTick()
    if (!dialog.value) return
    if (!dialog.value.open) {
      opener = document.activeElement
      dialog.value.showModal()
      setCountedOpen(true)
      await focusInitialControl()
    }
  },
  { immediate: true },
)

function requestClose() {
  if (!props.busy) emit('close')
}

function handleBackdrop(event) {
  if (!props.closeOnBackdrop) return
  if (event.target === dialog.value) requestClose()
}

function handleClosed() {
  setCountedOpen(false)
  if (props.open) emit('close')
  if (opener?.isConnected) opener.focus()
  opener = null
}

onBeforeUnmount(() => {
  setCountedOpen(false)
  if (dialog.value?.open) dialog.value.close()
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <dialog
    ref="dialog"
    class="app-dialog"
    :aria-labelledby="labelledby"
    :aria-describedby="describedby || undefined"
    :aria-busy="busy || undefined"
    @cancel.prevent="requestClose"
    @click="handleBackdrop"
    @close="handleClosed"
  >
    <div v-if="open" class="app-dialog-panel" :class="resolvedPanelClass">
      <slot />
    </div>
  </dialog>
</template>
