<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { computePopoverPosition } from '../formControls'

const props = defineProps({
  modelValue: { type: [String, Number], default: '' },
  options: { type: Array, default: () => [] },
  id: { type: String, default: '' },
  placeholder: { type: String, default: 'Select an option' },
  searchPlaceholder: { type: String, default: '' },
  emptyLabel: { type: String, default: 'No matching options found.' },
  required: Boolean,
  disabled: Boolean,
  loading: Boolean,
  clearable: Boolean,
  remote: Boolean,
  search: { type: String, default: '' },
  selectedLabelFallback: { type: String, default: '' },
  invalid: Boolean,
  describedby: { type: String, default: '' },
  ariaLabel: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'update:search', 'change'])

const rootRef = ref(null)
const controlRef = ref(null)
const inputRef = ref(null)
const open = ref(false)
const localQuery = ref('')
const activeIndex = ref(0)
const popoverStyle = ref({})

const listboxId = computed(() => `${props.id || 'combobox'}-listbox`)

const normalizedOptions = computed(() => props.options.map((item) => (
  typeof item === 'string'
    ? { value: item, label: item, meta: '', disabled: false }
    : {
      value: item.value,
      label: item.label,
      meta: item.meta || '',
      disabled: Boolean(item.disabled),
    }
)))

const selectedOption = computed(() => (
  normalizedOptions.value.find((item) => String(item.value) === String(props.modelValue)) || null
))

const resolvedSelectedLabel = computed(() => (
  selectedOption.value?.label || props.selectedLabelFallback || ''
))

const activeQuery = computed(() => (props.remote ? props.search : localQuery.value))

const filteredOptions = computed(() => {
  if (props.remote) return normalizedOptions.value
  const q = localQuery.value.trim().toLowerCase()
  if (!q) return normalizedOptions.value
  return normalizedOptions.value.filter((item) => (
    `${item.label} ${item.value} ${item.meta}`.toLowerCase().includes(q)
  ))
})

const displayInputValue = computed(() => (
  open.value ? activeQuery.value : resolvedSelectedLabel.value
))

const effectivePlaceholder = computed(() => {
  if (open.value) {
    return resolvedSelectedLabel.value || props.searchPlaceholder || props.placeholder
  }
  return props.placeholder
})

const canClear = computed(() => (
  props.clearable
  && !props.disabled
  && props.modelValue !== ''
  && props.modelValue !== null
  && props.modelValue !== undefined
))

const activeOptionId = computed(() => (
  open.value && activeIndex.value >= 0 && filteredOptions.value[activeIndex.value]
    ? `${listboxId.value}-${activeIndex.value}`
    : undefined
))

function firstEnabledIndex(list, preferredValue = null) {
  if (preferredValue !== null && preferredValue !== '') {
    const selectedIdx = list.findIndex((item) => !item.disabled && String(item.value) === String(preferredValue))
    if (selectedIdx >= 0) return selectedIdx
  }
  return list.findIndex((item) => !item.disabled)
}

function updatePosition() {
  if (!controlRef.value) return
  const rect = controlRef.value.getBoundingClientRect()
  popoverStyle.value = computePopoverPosition(rect, {
    popoverHeight: 310,
    minWidth: 240,
    matchTriggerWidth: true,
  })
}

function setQuery(next) {
  if (props.remote) emit('update:search', next)
  else localQuery.value = next
}

async function openPopover() {
  if (props.disabled) return
  if (!open.value) {
    open.value = true
    setQuery('')
    activeIndex.value = firstEnabledIndex(filteredOptions.value, props.modelValue)
    await nextTick()
    updatePosition()
  }
}

function closePopover({ returnFocus = false } = {}) {
  if (!open.value) return
  open.value = false
  setQuery('')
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

function choose(option) {
  if (!option || option.disabled) return
  emit('update:modelValue', option.value)
  emit('change', option.value)
  closePopover({ returnFocus: true })
}

function highlightOption(option, index) {
  if (!option?.disabled) activeIndex.value = index
}

function clearSelection() {
  if (!canClear.value) return
  emit('update:modelValue', '')
  emit('change', '')
  setQuery('')
  nextTick(() => inputRef.value?.focus())
}

function handleInput(event) {
  if (!open.value) {
    open.value = true
    nextTick(updatePosition)
  }
  setQuery(event.target.value)
  activeIndex.value = firstEnabledIndex(filteredOptions.value)
}

function stepActive(delta) {
  const list = filteredOptions.value
  if (!list.length) return
  const total = list.length
  let cursor = activeIndex.value
  for (let step = 0; step < total; step += 1) {
    cursor = cursor < 0
      ? (delta > 0 ? 0 : total - 1)
      : (cursor + delta + total) % total
    if (!list[cursor].disabled) {
      activeIndex.value = cursor
      return
    }
  }
}

function handleKeydown(event) {
  if (props.disabled) return
  if (event.key === 'Escape') {
    if (open.value) {
      event.preventDefault()
      event.stopPropagation()
      closePopover({ returnFocus: true })
    }
    return
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (!open.value) openPopover()
    else stepActive(1)
    return
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (!open.value) openPopover()
    else stepActive(-1)
    return
  }
  if (event.key === 'Enter' && open.value) {
    const candidate = filteredOptions.value[activeIndex.value]
    if (candidate && !candidate.disabled) {
      event.preventDefault()
      choose(candidate)
    }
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

watch(filteredOptions, (list) => {
  if (!open.value) return
  if (activeIndex.value < 0 || activeIndex.value >= list.length || list[activeIndex.value]?.disabled) {
    activeIndex.value = firstEnabledIndex(list, props.modelValue)
  }
  nextTick(updatePosition)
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

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
  window.removeEventListener('resize', handleViewportChange)
  window.removeEventListener('scroll', handleViewportChange, true)
})

function focus(options) {
  inputRef.value?.focus(options)
}

function getBoundingClientRect() {
  return controlRef.value?.getBoundingClientRect()
}

defineExpose({ focus, getBoundingClientRect, triggerEl: inputRef })
</script>

<template>
  <div ref="rootRef" class="app-picker-root">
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
        @focus="focus()"
      >
      <svg class="app-combobox-search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="m16 16 4 4" />
      </svg>
      <input
        :id="id || undefined"
        ref="inputRef"
        type="text"
        role="combobox"
        autocomplete="off"
        :value="displayInputValue"
        :placeholder="effectivePlaceholder"
        :disabled="disabled"
        :aria-label="ariaLabel || undefined"
        aria-autocomplete="list"
        :aria-expanded="open"
        :aria-controls="listboxId"
        :aria-activedescendant="activeOptionId"
        :aria-invalid="invalid || undefined"
        :aria-describedby="describedby || undefined"
        class="app-combobox-input"
        :class="{ 'has-value': !open && Boolean(resolvedSelectedLabel) }"
        @click="openPopover"
        @input="handleInput"
        @keydown="handleKeydown"
      >
      <button
        v-if="canClear"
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
      <div :id="listboxId" class="app-select-list" role="listbox" :aria-label="ariaLabel || placeholder">
        <p v-if="loading" class="app-popover-state" role="status">Loading options…</p>
        <p v-else-if="!filteredOptions.length" class="app-popover-state">{{ emptyLabel }}</p>
        <template v-else>
          <button
            v-for="(option, index) in filteredOptions"
            :id="`${listboxId}-${index}`"
            :key="String(option.value)"
            type="button"
            role="option"
            :disabled="option.disabled"
            :aria-selected="String(option.value) === String(modelValue)"
            class="app-popover-option"
            :class="{
              'is-highlighted': index === activeIndex && !option.disabled,
              'is-selected': String(option.value) === String(modelValue),
              'is-disabled': option.disabled,
            }"
            @mousedown.prevent="choose(option)"
            @mouseenter="highlightOption(option, index)"
          >
            <span class="app-popover-option-primary">{{ option.label }}</span>
            <span v-if="option.meta" class="app-popover-option-secondary">{{ option.meta }}</span>
          </button>
        </template>
      </div>
      <div v-if="$slots.footer" class="app-combobox-footer">
        <slot name="footer" />
      </div>
    </div>
  </div>
</template>
