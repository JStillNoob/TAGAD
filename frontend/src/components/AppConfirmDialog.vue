<script setup>
import { computed } from 'vue'
import AppDialog from './AppDialog.vue'

const props = defineProps({
  open: Boolean,
  title: { type: String, default: 'Confirm action' },
  description: { type: String, default: '' },
  confirmLabel: { type: String, default: 'Confirm' },
  cancelLabel: { type: String, default: 'Cancel' },
  tone: { type: String, default: 'danger' },
  destructive: { type: Boolean, default: null },
  busy: Boolean,
})
const emit = defineEmits(['confirm', 'cancel'])

const isDanger = computed(() => {
  if (props.destructive !== null) return props.destructive
  return props.tone === 'danger'
})
</script>

<template>
  <AppDialog
    :open="open"
    labelledby="app-confirm-title"
    describedby="app-confirm-description"
    size="sm"
    panel-class="app-confirm-dialog"
    :busy="busy"
    initial-focus="[data-confirm-cancel]"
    @close="emit('cancel')"
  >
    <div class="app-dialog-header">
      <div class="app-dialog-heading">
        <h2 id="app-confirm-title" class="app-dialog-title">{{ title }}</h2>
      </div>
      <button
        type="button"
        data-dialog-close
        class="app-dialog-close"
        aria-label="Close confirmation dialog"
        :disabled="busy"
        @click="emit('cancel')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6 18 18M18 6 6 18" />
        </svg>
      </button>
    </div>
    <div class="app-dialog-body">
      <p id="app-confirm-description" class="text-sm leading-6 text-gray-600">{{ description }}</p>
    </div>
    <div class="app-dialog-footer">
      <button data-confirm-cancel type="button" class="btn-secondary justify-center" :disabled="busy" @click="emit('cancel')">
        {{ cancelLabel }}
      </button>
      <button
        type="button"
        :class="isDanger ? 'btn-danger' : 'btn-primary'"
        class="justify-center"
        :disabled="busy"
        @click="emit('confirm')"
      >
        {{ busy ? 'Working…' : confirmLabel }}
      </button>
    </div>
  </AppDialog>
</template>
