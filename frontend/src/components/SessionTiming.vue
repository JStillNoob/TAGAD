<script setup>
import { computed } from 'vue'

const props = defineProps({ session: { type: Object, required: true } })
const schedule = computed(() => props.session.schedule)
const formatter = computed(() => new Intl.DateTimeFormat('en-PH', {
  month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
  hour12: true, timeZone: schedule.value.timezone,
}))

function windowLabel(start, end) {
  if (!start) return 'Not started'
  if (!end) return `${formatter.value.format(new Date(start))} (in progress)`
  return formatter.value.formatRange(new Date(start), new Date(end))
}
</script>

<template>
  <dl v-if="schedule" class="mt-2 space-y-1 text-xs text-gray-500">
    <div><dt class="sr-only">Academic term and section</dt><dd>{{ schedule.academic_year }} · {{ schedule.term_name }} · Section {{ schedule.section }} · {{ schedule.timezone }}</dd></div>
    <div><dt class="mr-1 inline font-semibold">Planned</dt><dd class="inline">{{ windowLabel(schedule.starts_at, schedule.ends_at) }}</dd></div>
    <div><dt class="mr-1 inline font-semibold">Actual</dt><dd class="inline">{{ windowLabel(session.started_at, session.ended_at) }}</dd></div>
  </dl>
</template>
