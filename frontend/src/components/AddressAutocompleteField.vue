<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { computePopoverPosition, formatNominatimSuggestion } from '../formControls'

const props = defineProps({
  modelValue: { type: String, default: '' },
  id: { type: String, default: '' },
  required: Boolean,
  disabled: Boolean,
  maxlength: { type: Number, default: 255 },
  placeholder: { type: String, default: 'Start typing street, city, or campus address' },
  invalid: Boolean,
  describedby: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue'])

const rootRef = ref(null)
const inputRef = ref(null)
const open = ref(false)
const loading = ref(false)
const lookupError = ref('')
const suggestions = ref([])
const activeIndex = ref(-1)
const popoverStyle = ref({})
let debounceTimer = null
let abortController = null
let suppressNextLookup = false

const listboxId = computed(() => `${props.id || 'address-field'}-suggestions`)
const activeOptionId = computed(() => (
  activeIndex.value >= 0 && suggestions.value[activeIndex.value]
    ? `${listboxId.value}-${activeIndex.value}`
    : undefined
))

function updatePosition() {
  if (!inputRef.value) return
  const rect = inputRef.value.getBoundingClientRect()
  popoverStyle.value = computePopoverPosition(rect, {
    popoverHeight: 280,
    minWidth: 260,
    matchTriggerWidth: true,
  })
}

function closePopover() {
  open.value = false
  activeIndex.value = -1
}

async function fetchSuggestions(query) {
  if (abortController) abortController.abort()
  abortController = new AbortController()
  loading.value = true
  lookupError.value = ''
  try {
    const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=5&q=${encodeURIComponent(query)}`
    const response = await fetch(url, {
      signal: abortController.signal,
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) throw new Error('lookup_failed')
    const data = await response.json()
    suggestions.value = Array.isArray(data)
      ? data.map((item) => formatNominatimSuggestion(item, props.maxlength))
      : []
    activeIndex.value = suggestions.value.length ? 0 : -1
  } catch (error) {
    if (error?.name === 'AbortError') return
    suggestions.value = []
    lookupError.value = 'Address suggestions are unavailable right now. You can enter the full address manually.'
  } finally {
    loading.value = false
  }
}

function scheduleLookup(query) {
  clearTimeout(debounceTimer)
  const trimmed = query.trim()
  if (trimmed.length < 3) {
    if (abortController) abortController.abort()
    suggestions.value = []
    lookupError.value = ''
    loading.value = false
    closePopover()
    return
  }
  open.value = true
  nextTick(updatePosition)
  debounceTimer = setTimeout(() => fetchSuggestions(trimmed), 350)
}

function handleInput(event) {
  const nextValue = event.target.value
  emit('update:modelValue', nextValue)
  if (suppressNextLookup) {
    suppressNextLookup = false
    return
  }
  scheduleLookup(nextValue)
}

function selectSuggestion(item) {
  suppressNextLookup = true
  emit('update:modelValue', item.full)
  closePopover()
  nextTick(() => inputRef.value?.focus())
}

function clearValue() {
  emit('update:modelValue', '')
  suggestions.value = []
  lookupError.value = ''
  closePopover()
  nextTick(() => inputRef.value?.focus())
}

function handleKeydown(event) {
  if (!open.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    closePopover()
    return
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (!suggestions.value.length) return
    activeIndex.value = (activeIndex.value + 1) % suggestions.value.length
    return
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (!suggestions.value.length) return
    activeIndex.value = activeIndex.value <= 0 ? suggestions.value.length - 1 : activeIndex.value - 1
    return
  }
  if (event.key === 'Enter' && activeIndex.value >= 0 && suggestions.value[activeIndex.value]) {
    event.preventDefault()
    selectSuggestion(suggestions.value[activeIndex.value])
  }
}

function handleDocumentPointerDown(event) {
  if (!open.value) return
  if (rootRef.value?.contains(event.target)) return
  closePopover()
}

function handleViewportChange() {
  if (open.value) updatePosition()
}

watch(open, (isOpen) => {
  if (isOpen) {
    document.addEventListener('pointerdown', handleDocumentPointerDown, true)
    window.addEventListener('resize', handleViewportChange)
    window.addEventListener('scroll', handleViewportChange, true)
  } else {
    document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
    window.removeEventListener('resize', handleViewportChange)
    window.removeEventListener('scroll', handleViewportChange, true)
  }
})

onBeforeUnmount(() => {
  clearTimeout(debounceTimer)
  if (abortController) abortController.abort()
  document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
  window.removeEventListener('resize', handleViewportChange)
  window.removeEventListener('scroll', handleViewportChange, true)
})
</script>

<template>
  <div ref="rootRef" class="app-picker-root">
    <div class="app-address-control" :class="{ 'is-invalid': invalid, 'is-disabled': disabled }">
      <svg class="app-address-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 21s7-5.7 7-11a7 7 0 1 0-14 0c0 5.3 7 11 7 11Z" />
        <circle cx="12" cy="10" r="2.5" />
      </svg>
      <input
        :id="id || undefined"
        ref="inputRef"
        :value="modelValue"
        type="text"
        role="combobox"
        autocomplete="street-address"
        :required="required"
        :disabled="disabled"
        :maxlength="maxlength"
        :placeholder="placeholder"
        aria-autocomplete="list"
        :aria-expanded="open"
        :aria-controls="listboxId"
        :aria-activedescendant="activeOptionId"
        :aria-invalid="invalid || undefined"
        :aria-describedby="describedby || undefined"
        class="app-address-input"
        @input="handleInput"
        @keydown="handleKeydown"
      >
      <button
        v-if="modelValue && !disabled"
        type="button"
        class="app-picker-clear"
        aria-label="Clear address"
        @click.stop="clearValue"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6 18 18M18 6 6 18" />
        </svg>
      </button>
    </div>

    <div
      v-if="open"
      :id="listboxId"
      class="app-picker-popover app-address-popover"
      role="listbox"
      aria-label="Address suggestions"
      :style="popoverStyle"
    >
      <p v-if="loading" class="app-popover-state" role="status">Searching addresses…</p>
      <p v-else-if="lookupError" class="app-popover-state">{{ lookupError }}</p>
      <p v-else-if="!suggestions.length" class="app-popover-state">No matching addresses found. Keep typing to enter the address manually.</p>
      <template v-else>
        <button
          v-for="(item, index) in suggestions"
          :id="`${listboxId}-${index}`"
          :key="item.id"
          type="button"
          role="option"
          :aria-selected="index === activeIndex"
          class="app-popover-option"
          :class="{ 'is-highlighted': index === activeIndex }"
          @mousedown.prevent="selectSuggestion(item)"
          @mouseenter="activeIndex = index"
        >
          <span class="app-popover-option-primary">{{ item.primary }}</span>
          <span v-if="item.secondary" class="app-popover-option-secondary">{{ item.secondary }}</span>
        </button>
      </template>
    </div>
  </div>
</template>
