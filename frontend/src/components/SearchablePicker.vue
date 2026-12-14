<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { computePopoverPosition } from '../formControls'

const props = defineProps({
  modelValue: { type: [String, Number], default: '' },
  loader: { type: Function, required: true },
  placeholder: { type: String, default: 'Select an option' },
  selectLabel: { type: String, default: 'Options' },
  searchLabel: { type: String, default: 'Search options' },
  searchPlaceholder: { type: String, default: 'Search…' },
  required: Boolean,
  disabled: Boolean,
  refreshKey: { type: [String, Number, Boolean], default: '' },
  controlId: { type: String, default: '' },
  invalid: Boolean,
  describedby: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'selected'])

const rootRef = ref(null)
const controlRef = ref(null)
const inputRef = ref(null)
const open = ref(false)
const options = ref([])
const selectedOption = ref(null)
const search = ref('')
const page = ref(1)
const count = ref(0)
const loading = ref(false)
const error = ref('')
const activeIndex = ref(0)
const popoverStyle = ref({})
const pageSize = 20
let searchTimer = null
let requestNumber = 0

const listboxId = computed(() => `${props.controlId || 'searchable-picker'}-listbox`)
const pages = computed(() => Math.max(1, Math.ceil(count.value / pageSize)))

const displayedOptions = computed(() => {
  if (!selectedOption.value || search.value.trim() || options.value.some((item) => item.id === selectedOption.value.id)) {
    return options.value
  }
  return [selectedOption.value, ...options.value]
})

const displayValue = computed(() => (
  open.value ? search.value : (selectedOption.value?.label || '')
))

const effectivePlaceholder = computed(() => {
  if (open.value) {
    return selectedOption.value?.label || props.searchPlaceholder || props.placeholder
  }
  return loading.value && props.modelValue ? 'Loading…' : props.placeholder
})

const activeOptionId = computed(() => (
  open.value && activeIndex.value >= 0 && displayedOptions.value[activeIndex.value]
    ? `${listboxId.value}-${activeIndex.value}`
    : undefined
))

function updatePosition() {
  if (!controlRef.value) return
  const rect = controlRef.value.getBoundingClientRect()
  popoverStyle.value = computePopoverPosition(rect, {
    popoverHeight: 320,
    minWidth: 240,
    matchTriggerWidth: true,
  })
}

async function loadOptions() {
  const currentRequest = ++requestNumber
  loading.value = true
  error.value = ''
  try {
    const response = await props.loader({
      page: page.value,
      search: search.value.trim(),
      selected: search.value.trim() ? '' : props.modelValue,
    })
    if (currentRequest !== requestNumber) return
    options.value = response.results
    count.value = response.count
    const match = response.results.find((item) => item.id === Number(props.modelValue))
    if (match) {
      selectedOption.value = match
      emit('selected', match)
    }
    if (open.value) nextTick(updatePosition)
  } catch (requestError) {
    if (currentRequest === requestNumber) error.value = requestError.message
  } finally {
    if (currentRequest === requestNumber) loading.value = false
  }
}

async function openPopover() {
  if (props.disabled) return
  if (!open.value) {
    open.value = true
    const idx = displayedOptions.value.findIndex((item) => item.id === Number(props.modelValue))
    activeIndex.value = idx >= 0 ? idx : 0
    await nextTick()
    updatePosition()
  }
}

function closePopover({ returnFocus = false } = {}) {
  if (!open.value) return
  open.value = false
  if (search.value) {
    search.value = ''
  }
  if (returnFocus) nextTick(() => inputRef.value?.focus())
}

function togglePopover() {
  if (props.disabled) return
  if (open.value) closePopover({ returnFocus: true })
  else {
    openPopover()
    nextTick(() => inputRef.value?.focus())
  }
}

function chooseOption(option) {
  if (!option) return
  selectedOption.value = option
  emit('update:modelValue', option.id)
  emit('selected', option)
  closePopover({ returnFocus: true })
}

function clearSelection() {
  if (props.disabled) return
  selectedOption.value = null
  emit('update:modelValue', '')
  emit('selected', null)
  search.value = ''
  nextTick(() => inputRef.value?.focus())
}

function changePage(nextPage) {
  page.value = nextPage
  loadOptions()
}

function handleInput(event) {
  if (!open.value) {
    open.value = true
    nextTick(updatePosition)
  }
  search.value = event.target.value
}

function handleKeydown(event) {
  if (props.disabled) return
  if (event.key === 'Escape') {
    if (open.value) {
      event.preventDefault()
      event.stopPropagation()
      closePopover({ returnFocus: true })
    } else {
      event.preventDefault()
      const parentDialog = rootRef.value?.closest('dialog')
      if (parentDialog?.open) {
        parentDialog.dispatchEvent(new Event('cancel', { cancelable: true }))
      }
    }
    return
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (!open.value) openPopover()
    else if (displayedOptions.value.length) {
      activeIndex.value = (activeIndex.value + 1) % displayedOptions.value.length
    }
    return
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (!open.value) openPopover()
    else if (displayedOptions.value.length) {
      activeIndex.value = activeIndex.value <= 0 ? displayedOptions.value.length - 1 : activeIndex.value - 1
    }
    return
  }
  if (event.key === 'Enter' && open.value && displayedOptions.value[activeIndex.value]) {
    event.preventDefault()
    chooseOption(displayedOptions.value[activeIndex.value])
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

watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    activeIndex.value = 0
    loadOptions()
  }, 250)
})

watch(() => props.modelValue, (value) => {
  if (!value) {
    selectedOption.value = null
    return
  }
  const existing = displayedOptions.value.find((item) => item.id === Number(value))
  if (existing) {
    selectedOption.value = existing
  } else {
    page.value = 1
    loadOptions()
  }
})

watch(() => props.refreshKey, () => {
  search.value = ''
  page.value = 1
  selectedOption.value = null
  loadOptions()
})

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

onMounted(loadOptions)
onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  requestNumber += 1
  document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
  window.removeEventListener('resize', handleViewportChange)
  window.removeEventListener('scroll', handleViewportChange, true)
})
</script>

<template>
  <div ref="rootRef" class="app-picker-root mt-1">
    <div
      ref="controlRef"
      class="app-combobox-control"
      :class="{ 'is-open': open, 'is-invalid': invalid, 'is-disabled': disabled }"
    >
      <input
        v-if="required"
        :value="modelValue"
        required
        tabindex="-1"
        aria-hidden="true"
        class="app-picker-proxy-input"
        @focus="inputRef?.focus()"
      >
      <svg class="app-combobox-search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="m16 16 4 4" />
      </svg>
      <input
        :id="controlId || undefined"
        ref="inputRef"
        type="search"
        role="combobox"
        autocomplete="off"
        :value="displayValue"
        :aria-label="selectLabel || searchLabel"
        :placeholder="effectivePlaceholder"
        :disabled="disabled"
        aria-autocomplete="list"
        :aria-expanded="open"
        :aria-controls="listboxId"
        :aria-activedescendant="activeOptionId"
        :aria-invalid="invalid || undefined"
        :aria-describedby="describedby || undefined"
        class="app-combobox-input"
        :class="{ 'has-value': !open && Boolean(selectedOption) }"
        @click="openPopover"
        @input="handleInput"
        @keydown="handleKeydown"
      >
      <button
        v-if="!required && !disabled && selectedOption"
        type="button"
        class="app-picker-clear"
        aria-label="Clear selection"
        @mousedown.prevent
        @click.stop="clearSelection"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6 18 18M18 6 6 18" />
        </svg>
      </button>
      <button
        type="button"
        tabindex="-1"
        class="app-combobox-toggle"
        :disabled="disabled"
        :aria-label="open ? 'Close options' : 'Open options'"
        @mousedown.prevent
        @click.stop="togglePopover"
      >
        <svg class="app-select-chevron" :class="{ 'is-rotated': open }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
    </div>

    <div
      v-if="open"
      class="app-picker-popover app-select-popover"
      :style="popoverStyle"
    >
      <div :id="listboxId" class="app-select-list" role="listbox" :aria-label="selectLabel">
        <p v-if="loading" class="app-popover-state" role="status">Loading…</p>
        <p v-else-if="error" class="app-popover-state text-red-600" role="alert">{{ error }}</p>
        <p v-else-if="!displayedOptions.length" class="app-popover-state">No matching options found.</p>
        <template v-else>
          <button
            v-for="(option, index) in displayedOptions"
            :id="`${listboxId}-${index}`"
            :key="option.id"
            type="button"
            role="option"
            :aria-selected="option.id === Number(modelValue)"
            class="app-popover-option"
            :class="{
              'is-highlighted': index === activeIndex,
              'is-selected': option.id === Number(modelValue),
            }"
            @mousedown.prevent="chooseOption(option)"
            @mouseenter="activeIndex = index"
          >
            <span class="app-popover-option-primary">{{ option.label }}</span>
          </button>
        </template>
      </div>
      <div v-if="!error && (count > pageSize || pages > 1)" class="app-combobox-footer">
        <span>{{ count }} result{{ count === 1 ? '' : 's' }} · Page {{ page }} of {{ pages }}</span>
        <span class="flex gap-1.5">
          <button type="button" class="app-picker-page-btn" :disabled="loading || page <= 1" @mousedown.prevent @click="changePage(page - 1)">Previous</button>
          <button type="button" class="app-picker-page-btn" :disabled="loading || page >= pages" @mousedown.prevent @click="changePage(page + 1)">Next</button>
        </span>
      </div>
    </div>
  </div>
</template>
