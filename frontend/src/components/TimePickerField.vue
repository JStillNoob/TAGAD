<script setup>
import { computed, ref, watch } from 'vue'
import { formatTimeParts, parseTimeParts } from '../formControls'

const HOURS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12']
const MINUTES = Array.from({ length: 60 }, (_, index) => String(index).padStart(2, '0'))

const props = defineProps({
  modelValue: { type: String, default: '' },
  id: { type: String, default: '' },
  required: Boolean,
  disabled: Boolean,
  invalid: Boolean,
  describedby: { type: String, default: '' },
  labelPrefix: { type: String, default: 'Time' },
})

const emit = defineEmits(['update:modelValue', 'change'])

const parsed = parseTimeParts(props.modelValue)
const hour = ref(parsed.hour)
const minute = ref(parsed.minute)
const period = ref(parsed.period)

watch(
  () => props.modelValue,
  (nextValue) => {
    const next = parseTimeParts(nextValue)
    if (next.hour !== hour.value || next.minute !== minute.value || (next.hour && next.period !== period.value)) {
      hour.value = next.hour
      minute.value = next.minute
      if (next.hour) period.value = next.period
    }
  },
)

const formatted = computed(() => formatTimeParts({
  hour: hour.value,
  minute: minute.value || (hour.value ? '00' : ''),
  period: period.value,
}))

function commit() {
  if (hour.value && !minute.value) minute.value = '00'
  const value = formatTimeParts({
    hour: hour.value,
    minute: minute.value,
    period: period.value,
  })
  emit('update:modelValue', value)
  emit('change', value)
}

function setPeriod(nextPeriod) {
  if (props.disabled) return
  period.value = nextPeriod
  if (hour.value) commit()
}
</script>

<template>
  <div
    class="app-time-picker"
    :class="{ 'is-invalid': invalid, 'is-disabled': disabled }"
    role="group"
    :aria-label="labelPrefix"
  >
    <select
      :id="id || undefined"
      v-model="hour"
      class="app-time-select"
      :required="required"
      :disabled="disabled"
      :aria-label="`${labelPrefix} hour`"
      :aria-invalid="invalid || undefined"
      :aria-describedby="describedby || undefined"
      @change="commit"
    >
      <option value="">Hr</option>
      <option v-for="item in HOURS" :key="item" :value="item">{{ item }}</option>
    </select>

    <span class="app-time-sep" aria-hidden="true">:</span>

    <select
      v-model="minute"
      class="app-time-select"
      :required="required"
      :disabled="disabled"
      :aria-label="`${labelPrefix} minute`"
      :aria-invalid="invalid || undefined"
      :aria-describedby="describedby || undefined"
      @change="commit"
    >
      <option value="">Min</option>
      <option v-for="item in MINUTES" :key="item" :value="item">{{ item }}</option>
    </select>

    <div class="app-time-period" role="group" :aria-label="`${labelPrefix} AM or PM`">
      <button
        type="button"
        class="app-time-period-btn"
        :class="{ 'is-active': period === 'AM' }"
        :aria-pressed="period === 'AM'"
        :disabled="disabled"
        @click="setPeriod('AM')"
      >
        AM
      </button>
      <button
        type="button"
        class="app-time-period-btn"
        :class="{ 'is-active': period === 'PM' }"
        :aria-pressed="period === 'PM'"
        :disabled="disabled"
        @click="setPeriod('PM')"
      >
        PM
      </button>
    </div>
    <span class="sr-only" aria-live="polite">{{ formatted }}</span>
  </div>
</template>
