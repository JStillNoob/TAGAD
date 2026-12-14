<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { buildCalendarMonthGrid, computePopoverPosition, formatReadableDate } from '../formControls'

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']
const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

const props = defineProps({
  modelValue: { type: String, default: '' },
  id: { type: String, default: '' },
  min: { type: String, default: '' },
  max: { type: String, default: '' },
  required: Boolean,
  disabled: Boolean,
  placeholder: { type: String, default: 'Select date' },
  invalid: Boolean,
  describedby: { type: String, default: '' },
  ariaLabel: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'change'])

const rootRef = ref(null)
const triggerRef = ref(null)
const popoverRef = ref(null)
const open = ref(false)
const popoverStyle = ref({})
const focusedIso = ref('')

const todayIso = computed(() => {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
})

function initialDate() {
  const candidate = props.modelValue || props.min || todayIso.value
  if (/^\d{4}-\d{2}-\d{2}$/.test(candidate)) {
    const [y, m] = candidate.split('-').map(Number)
    return { year: y, month: m - 1 }
  }
  const now = new Date()
  return { year: now.getFullYear(), month: now.getMonth() }
}

const viewYear = ref(initialDate().year)
const viewMonth = ref(initialDate().month)

const yearOptions = computed(() => {
  const baseYear = new Date().getFullYear()
  const minYear = props.min ? Number(props.min.slice(0, 4)) : baseYear - 10
  const maxYear = props.max ? Number(props.max.slice(0, 4)) : baseYear + 10
  const start = Math.min(minYear, viewYear.value - 2, baseYear - 5)
  const end = Math.max(maxYear, viewYear.value + 2, baseYear + 10)
  const list = []
  for (let y = start; y <= end; y += 1) list.push(y)
  return list
})

const cells = computed(() => buildCalendarMonthGrid(viewYear.value, viewMonth.value, todayIso.value))
const displayValue = computed(() => formatReadableDate(props.modelValue))
const canClear = computed(() => Boolean(props.modelValue) && !props.required && !props.disabled)

function isDateDisabled(iso) {
  if (props.min && iso < props.min) return true
  if (props.max && iso > props.max) return true
  return false
}

function updatePosition() {
  if (!triggerRef.value) return
  const rect = triggerRef.value.getBoundingClientRect()
  popoverStyle.value = computePopoverPosition(rect, {
    popoverHeight: 356,
    minWidth: 292,
    maxWidth: 320,
  })
}

function syncViewToDate(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return
  viewYear.value = Number(iso.slice(0, 4))
  viewMonth.value = Number(iso.slice(5, 7)) - 1
}

async function openPopover() {
  if (props.disabled) return
  const anchor = props.modelValue || (props.min && props.min > todayIso.value ? props.min : todayIso.value)
  syncViewToDate(anchor)
  focusedIso.value = anchor
  open.value = true
  await nextTick()
  updatePosition()
  focusDateButton(focusedIso.value)
}

function closePopover({ returnFocus = false } = {}) {
  if (!open.value) return
  open.value = false
  if (returnFocus) nextTick(() => triggerRef.value?.focus())
}

function togglePopover() {
  if (open.value) closePopover({ returnFocus: true })
  else openPopover()
}

function selectDate(iso) {
  if (isDateDisabled(iso)) return
  emit('update:modelValue', iso)
  emit('change', iso)
  closePopover({ returnFocus: true })
}

function clearDate() {
  if (!canClear.value) return
  emit('update:modelValue', '')
  emit('change', '')
  closePopover({ returnFocus: true })
}

function selectToday() {
  if (isDateDisabled(todayIso.value)) {
    syncViewToDate(todayIso.value)
    return
  }
  selectDate(todayIso.value)
}

function stepMonth(delta) {
  const next = new Date(Date.UTC(viewYear.value, viewMonth.value + delta, 1))
  viewYear.value = next.getUTCFullYear()
  viewMonth.value = next.getUTCMonth()
}

function focusDateButton(iso) {
  nextTick(() => {
    const button = popoverRef.value?.querySelector(`[data-date="${iso}"]`)
    if (button) button.focus()
  })
}

function shiftFocusedDate(deltaDays) {
  const base = focusedIso.value || props.modelValue || todayIso.value
  const d = new Date(`${base}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + deltaDays)
  const nextIso = d.toISOString().slice(0, 10)
  focusedIso.value = nextIso
  syncViewToDate(nextIso)
  focusDateButton(nextIso)
}

function handleGridKeydown(event) {
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    closePopover({ returnFocus: true })
    return
  }
  const offsets = {
    ArrowLeft: -1,
    ArrowRight: 1,
    ArrowUp: -7,
    ArrowDown: 7,
  }
  if (offsets[event.key]) {
    event.preventDefault()
    shiftFocusedDate(offsets[event.key])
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
  document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
  window.removeEventListener('resize', handleViewportChange)
  window.removeEventListener('scroll', handleViewportChange, true)
})
</script>

<template>
  <div ref="rootRef" class="app-picker-root">
    <div class="app-date-control" :class="{ 'is-invalid': invalid, 'is-disabled': disabled }">
      <input
        v-if="required"
        :value="modelValue"
        required
        tabindex="-1"
        aria-hidden="true"
        class="app-picker-proxy-input"
        @focus="openPopover"
      >
      <button
        :id="id || undefined"
        ref="triggerRef"
        type="button"
        class="app-date-trigger"
        :disabled="disabled"
        :aria-label="ariaLabel || undefined"
        :aria-expanded="open"
        aria-haspopup="dialog"
        :aria-invalid="invalid || undefined"
        :aria-describedby="describedby || undefined"
        @click="togglePopover"
        @keydown.down.prevent="openPopover"
      >
        <svg class="app-date-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M8 3v4M16 3v4M3 10h18" />
        </svg>
        <span :class="displayValue ? 'app-date-value' : 'app-date-placeholder'">
          {{ displayValue || placeholder }}
        </span>
      </button>
      <button
        v-if="canClear"
        type="button"
        class="app-picker-clear"
        aria-label="Clear date"
        @click.stop="clearDate"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6 18 18M18 6 6 18" />
        </svg>
      </button>
    </div>

    <div
      v-if="open"
      ref="popoverRef"
      class="app-picker-popover app-date-popover"
      role="dialog"
      aria-label="Choose date"
      :style="popoverStyle"
      @keydown="handleGridKeydown"
    >
      <div class="app-calendar-header">
        <button type="button" class="app-calendar-nav" aria-label="Previous month" @click="stepMonth(-1)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="m15 18-6-6 6-6" />
          </svg>
        </button>
        <div class="app-calendar-selects">
          <select v-model.number="viewMonth" aria-label="Month" class="app-calendar-select">
            <option v-for="(name, index) in MONTHS" :key="name" :value="index">{{ name }}</option>
          </select>
          <select v-model.number="viewYear" aria-label="Year" class="app-calendar-select">
            <option v-for="year in yearOptions" :key="year" :value="year">{{ year }}</option>
          </select>
        </div>
        <button type="button" class="app-calendar-nav" aria-label="Next month" @click="stepMonth(1)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="m9 18 6-6-6-6" />
          </svg>
        </button>
      </div>

      <div class="app-calendar-weekdays" aria-hidden="true">
        <span v-for="day in WEEKDAYS" :key="day">{{ day }}</span>
      </div>

      <div class="app-calendar-grid" role="grid">
        <button
          v-for="cell in cells"
          :key="cell.iso"
          type="button"
          :data-date="cell.iso"
          class="app-calendar-day"
          :class="{
            'is-outside': !cell.inMonth,
            'is-today': cell.isToday,
            'is-selected': cell.iso === modelValue,
          }"
          :disabled="isDateDisabled(cell.iso)"
          :aria-pressed="cell.iso === modelValue"
          :aria-label="formatReadableDate(cell.iso)"
          @click="selectDate(cell.iso)"
        >
          {{ cell.day }}
        </button>
      </div>

      <div class="app-calendar-footer">
        <button type="button" class="app-calendar-action" :disabled="isDateDisabled(todayIso)" @click="selectToday">Today</button>
        <button v-if="canClear" type="button" class="app-calendar-action" @click="clearDate">Clear</button>
      </div>
    </div>
  </div>
</template>
