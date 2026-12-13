<template>
  <div v-if="siteKey" class="turnstile-wrap">
    <div ref="containerRef" class="turnstile-slot" />
    <p v-if="loadError" class="mt-2 text-xs text-red-600" role="alert">
      {{ loadError }}
      <button type="button" class="ml-1 font-semibold underline" @click="retry">
        Retry
      </button>
    </p>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { fetchTurnstileSiteKey } from '../auth'
import { currentTheme } from '../theme'

const TURNSTILE_SCRIPT_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'

const props = defineProps({
  modelValue: {
    type: String,
    default: '',
  },
  enabled: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['update:modelValue', 'update:enabled'])

const siteKey = ref('')
const containerRef = ref(null)
const loadError = ref('')
let widgetId = null
let unmounted = false

function loadTurnstileScript() {
  if (typeof window === 'undefined') return Promise.reject(new Error('No window'))
  if (window.turnstile && typeof window.turnstile.render === 'function') {
    return Promise.resolve(window.turnstile)
  }
  if (window.__tagadTurnstilePromise) {
    return window.__tagadTurnstilePromise
  }
  window.__tagadTurnstilePromise = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${TURNSTILE_SCRIPT_SRC}"]`)
    if (existing) {
      existing.addEventListener('load', () => resolve(window.turnstile), { once: true })
      existing.addEventListener('error', () => {
        window.__tagadTurnstilePromise = null
        reject(new Error('Unable to load human verification check.'))
      }, { once: true })
      return
    }
    const script = document.createElement('script')
    script.src = TURNSTILE_SCRIPT_SRC
    script.async = true
    script.defer = true
    script.onload = () => {
      if (window.turnstile && typeof window.turnstile.render === 'function') {
        resolve(window.turnstile)
      } else {
        window.__tagadTurnstilePromise = null
        reject(new Error('Human verification widget did not initialize.'))
      }
    }
    script.onerror = () => {
      window.__tagadTurnstilePromise = null
      script.remove()
      reject(new Error('Unable to load human verification check.'))
    }
    document.head.appendChild(script)
  })
  return window.__tagadTurnstilePromise
}

function removeWidget() {
  if (widgetId !== null && typeof window !== 'undefined' && window.turnstile?.remove) {
    try {
      window.turnstile.remove(widgetId)
    } catch {
      // Ignore cleanup errors if Cloudflare already disposed the widget.
    }
  }
  widgetId = null
}

async function renderWidget() {
  if (unmounted || !siteKey.value) return
  loadError.value = ''
  emit('update:modelValue', '')
  try {
    const turnstile = await loadTurnstileScript()
    if (unmounted) return
    await nextTick()
    if (unmounted || !containerRef.value) return
    removeWidget()
    widgetId = turnstile.render(containerRef.value, {
      sitekey: siteKey.value,
      theme: currentTheme.value === 'dark' ? 'dark' : 'light',
      size: 'flexible',
      callback(token) {
        loadError.value = ''
        emit('update:modelValue', token || '')
      },
      'expired-callback'() {
        emit('update:modelValue', '')
      },
      'error-callback'() {
        emit('update:modelValue', '')
        loadError.value = 'Human verification could not complete. Please retry.'
      },
    })
  } catch (error) {
    loadError.value = error?.message || 'Unable to load human verification check.'
  }
}

function reset() {
  emit('update:modelValue', '')
  if (widgetId !== null && typeof window !== 'undefined' && window.turnstile?.reset) {
    try {
      window.turnstile.reset(widgetId)
      return
    } catch {
      // Fall back to full re-render below.
    }
  }
  if (siteKey.value) {
    renderWidget()
  }
}

function retry() {
  renderWidget()
}

defineExpose({ reset })

watch(currentTheme, () => {
  if (siteKey.value) {
    renderWidget()
  }
})

onMounted(async () => {
  const key = await fetchTurnstileSiteKey()
  if (unmounted) return
  siteKey.value = key
  emit('update:enabled', Boolean(key))
  if (key) {
    await renderWidget()
  }
})

onBeforeUnmount(() => {
  unmounted = true
  removeWidget()
})
</script>

<style scoped>
.turnstile-wrap {
  margin-top: 1rem;
  margin-bottom: 1rem;
}

.turnstile-slot {
  min-height: 65px;
}
</style>
