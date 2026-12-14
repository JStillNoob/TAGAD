<script setup>
import { computed, ref, watch } from 'vue'
import AppDialog from './AppDialog.vue'

const props = defineProps({
  open: Boolean,
  canSave: Boolean,
  savedLesson: Boolean,
  title: { type: String, default: '' },
  progress: { type: String, default: '' },
  busyAction: { type: String, default: '' },
  pending: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits(['close', 'choose', 'recover'])
const confirmFinish = ref(false)
const locked = computed(() => Boolean(props.busyAction) || props.pending)

watch(() => props.open, (open) => {
  if (open) confirmFinish.value = props.savedLesson
})

function close() {
  if (!locked.value) emit('close')
}
</script>

<template>
  <AppDialog
    :open="open"
    labelledby="end-class-title"
    describedby="end-class-description"
    size="md"
    :busy="locked"
    @close="close"
  >
    <div class="app-dialog-header">
      <div class="app-dialog-heading">
        <h2 id="end-class-title" class="app-dialog-title">
          {{ confirmFinish ? 'Finish this lesson?' : 'End this class?' }}
        </h2>
        <p v-if="progress" class="app-dialog-subtitle">{{ progress }}</p>
      </div>
      <button
        type="button"
        data-dialog-close
        class="app-dialog-close"
        aria-label="Close end session dialog"
        :disabled="locked"
        @click="close"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6 18 18M18 6 6 18" />
        </svg>
      </button>
    </div>

    <div class="app-dialog-body space-y-4">
      <p v-if="title" class="text-sm font-semibold text-navy">{{ title }}</p>
      <p id="end-class-description" class="text-sm leading-6 text-gray-600">
        {{ confirmFinish ? 'Finishing marks this lesson complete. Its class history, analytics, and reports stay available.' : 'Save your progress to continue during another class, or finish the lesson when you are done.' }}
      </p>
      <p v-if="error" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{{ error }}</p>

      <div v-if="pending" class="space-y-3 border-t border-gray-200 pt-4" role="status">
        <p class="text-sm text-gray-700">The result is still unconfirmed. Reconnect and check the saved status.</p>
        <button type="button" class="btn-primary w-full justify-center" :disabled="Boolean(busyAction)" @click="emit('recover')">
          {{ busyAction ? 'Checking status…' : 'Check status' }}
        </button>
        <a href="/login" class="block text-center text-sm font-semibold text-brand">Sign in again</a>
      </div>
    </div>

    <div v-if="!pending" class="app-dialog-footer">
      <button type="button" class="btn-secondary justify-center" :disabled="locked" @click="close">
        {{ savedLesson ? 'Keep Saved' : 'Keep Teaching' }}
      </button>
      <button v-if="confirmFinish && !savedLesson" type="button" class="btn-secondary justify-center" :disabled="locked" @click="confirmFinish = false">
        Back
      </button>
      <button v-if="canSave && !confirmFinish" type="button" class="btn-primary justify-center" :disabled="locked" @click="emit('choose', 'save')">
        {{ busyAction === 'save' ? 'Saving…' : 'Save & Continue Later' }}
      </button>
      <button type="button" :class="confirmFinish ? 'btn-primary' : 'btn-secondary'" class="justify-center" :disabled="locked" @click="confirmFinish ? emit('choose', 'finish') : confirmFinish = true">
        {{ busyAction === 'finish' ? 'Finishing…' : 'Finish Lesson' }}
      </button>
    </div>
  </AppDialog>
</template>
