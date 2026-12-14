<script setup>
import { computed, ref, watch } from 'vue'
import {
  COUNTRY_DIAL_CODES,
  combinePhoneNumber,
  splitPhoneNumber,
  validatePhoneNumber,
} from '../formControls'

const props = defineProps({
  modelValue: { type: String, default: '' },
  id: { type: String, default: '' },
  required: Boolean,
  disabled: Boolean,
  defaultDialCode: { type: String, default: '+63' },
  maxlength: { type: Number, default: 20 },
  invalid: Boolean,
  describedby: { type: String, default: '' },
  inputmode: { type: String, default: 'tel' },
})

const emit = defineEmits(['update:modelValue', 'validity'])

const initial = splitPhoneNumber(props.modelValue, props.defaultDialCode)
const dialCode = ref(initial.dialCode)
const localNumber = ref(initial.localNumber)
const touched = ref(false)

const activeCountry = computed(() => (
  COUNTRY_DIAL_CODES.find((country) => country.dialCode === dialCode.value) || COUNTRY_DIAL_CODES[0]
))

const dialCodeOptions = computed(() => {
  if (COUNTRY_DIAL_CODES.some((country) => country.dialCode === dialCode.value)) {
    return COUNTRY_DIAL_CODES
  }
  return [{ iso: 'INTL', name: 'International', dialCode: dialCode.value, sample: '123 456 7890' }, ...COUNTRY_DIAL_CODES]
})

const localValidationMessage = computed(() => {
  if (!touched.value && !localNumber.value) return ''
  const combined = combinePhoneNumber(dialCode.value, localNumber.value, props.maxlength)
  return validatePhoneNumber(combined, { required: props.required })
})

const isInvalid = computed(() => Boolean(props.invalid || localValidationMessage.value))

watch(
  () => props.modelValue,
  (nextValue) => {
    const currentCombined = combinePhoneNumber(dialCode.value, localNumber.value, props.maxlength)
    if (String(nextValue || '').trim() === currentCombined) return
    const parsed = splitPhoneNumber(nextValue, props.defaultDialCode)
    dialCode.value = parsed.dialCode
    localNumber.value = parsed.localNumber
  },
)

function emitUpdated() {
  const combined = combinePhoneNumber(dialCode.value, localNumber.value, props.maxlength)
  emit('update:modelValue', combined)
  emit('validity', validatePhoneNumber(combined, { required: props.required }))
}

function handleLocalInput(event) {
  localNumber.value = event.target.value
  emitUpdated()
}

function handleCodeChange() {
  if (localNumber.value.trim()) emitUpdated()
}

function handleBlur() {
  touched.value = true
  emitUpdated()
}
</script>

<template>
  <div class="app-phone-field">
    <div class="app-phone-group" :class="{ 'is-invalid': isInvalid, 'is-disabled': disabled }">
      <select
        v-model="dialCode"
        class="app-phone-code"
        :disabled="disabled"
        aria-label="Country calling code"
        @change="handleCodeChange"
      >
        <option v-for="country in dialCodeOptions" :key="`${country.iso}-${country.dialCode}`" :value="country.dialCode">
          {{ country.iso }} {{ country.dialCode }}
        </option>
      </select>
      <input
        :id="id || undefined"
        :value="localNumber"
        type="tel"
        :inputmode="inputmode"
        autocomplete="tel-national"
        :required="required"
        :disabled="disabled"
        :maxlength="maxlength"
        :placeholder="activeCountry.sample"
        :aria-invalid="isInvalid || undefined"
        :aria-describedby="describedby || (localValidationMessage && id ? `${id}-local-error` : undefined)"
        class="app-phone-input"
        @input="handleLocalInput"
        @blur="handleBlur"
      >
    </div>
    <span
      v-if="localValidationMessage && !invalid"
      :id="id ? `${id}-local-error` : undefined"
      class="mt-1 block text-xs text-red-600"
      role="alert"
    >
      {{ localValidationMessage }}
    </span>
  </div>
</template>
