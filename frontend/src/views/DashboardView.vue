<script setup>
import { lessonState, meetingOutcome } from '../sessionLabels'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Chart, registerables } from 'chart.js'
import { currentUser } from '../auth'
import { formatPhp } from '../billing'
import { buildDashboardStatCards, fetchDashboardSummary } from '../dashboard'
import { currentTheme } from '../theme'
import AppLayout from '../layouts/AppLayout.vue'
import TeacherScheduleRail from '../components/TeacherScheduleRail.vue'

Chart.register(...registerables)

const dashboard = ref({
  platform: {
    organizations: 0,
    active_organizations: 0,
    organization_admins: 0,
    organizations_without_admin: 0,
  },
  billing: {
    active_subscriptions: 0,
    trial_subscriptions: 0,
    past_due_subscriptions: 0,
    suspended_subscriptions: 0,
    pending_invoices: 0,
    collected_this_month_php: '0.00',
  },
  counts: { classrooms: 0, subjects: 0, cameras: 0, sessions_today: 0 },
  it_summary: {
    classrooms: 0,
    rooms_with_cameras: 0,
    cameras: 0,
    cameras_with_ip: 0,
    edge_stations: 0,
    edge_stations_online: 0,
  },
  teacher_summary: { classes_today: 0, next_class: null, saved_lessons: 0 },
  recent_sessions: [],
  engagement: {
    has_data: false,
    total_detected: 0,
    average_score: null,
    distribution: { engaged: 0, attentive: 0, confused: 0, bored: 0, disengaged: 0 },
  },
  alerts_today: 0,
})
const loading = ref(true)
const error = ref('')
const donutCanvas = ref(null)
const trendCanvas = ref(null)
let donutChart = null
let trendChart = null

const displayName = computed(() => {
  const fullName = [currentUser.value?.first_name, currentUser.value?.last_name]
    .filter(Boolean)
    .join(' ')
  return fullName || currentUser.value?.username || 'User'
})
const isSystemAdmin = computed(() => currentUser.value?.role === 'system_admin')
const isItAdmin = computed(() => currentUser.value?.role === 'it_admin')
const isTeacherRole = computed(() => currentUser.value?.role === 'teacher')
const isTeacher = computed(() => ['org_admin', 'teacher'].includes(currentUser.value?.role))

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
})

const statCards = computed(() => buildDashboardStatCards({
  role: currentUser.value?.role,
  dashboard: dashboard.value,
}))

const platformBilling = computed(() => dashboard.value.billing || {
  active_subscriptions: 0,
  trial_subscriptions: 0,
  past_due_subscriptions: 0,
  suspended_subscriptions: 0,
  pending_invoices: 0,
  collected_this_month_php: '0.00',
})
const atRiskSubscriptions = computed(() => (
  (platformBilling.value.past_due_subscriptions || 0)
  + (platformBilling.value.suspended_subscriptions || 0)
))
const platformAttentionItems = computed(() => {
  const items = []
  if (platformBilling.value.pending_invoices > 0) {
    items.push({
      label: `${platformBilling.value.pending_invoices} pending invoice${platformBilling.value.pending_invoices === 1 ? '' : 's'}`,
      to: { path: '/plans', query: { tab: 'payments', status: 'pending' } },
    })
  }
  if (atRiskSubscriptions.value > 0) {
    items.push({
      label: `${atRiskSubscriptions.value} past due / suspended`,
      to: { path: '/plans', query: { tab: 'subscriptions', status: 'at_risk' } },
    })
  }
  if (dashboard.value.platform?.organizations_without_admin > 0) {
    items.push({
      label: `${dashboard.value.platform.organizations_without_admin} org${dashboard.value.platform.organizations_without_admin === 1 ? '' : 's'} without admin`,
      to: '/users',
    })
  }
  return items
})

const platformCards = computed(() => [
  { icon: 'building', label: 'Organizations', value: dashboard.value.platform.organizations, hint: `${dashboard.value.platform.active_organizations} active`, to: '/organizations' },
  { icon: 'users', label: 'Organization Admins', value: dashboard.value.platform.organization_admins, hint: `${dashboard.value.platform.organizations_without_admin} org(s) need an admin`, to: '/users' },
  { icon: 'invoice', label: 'Pending Invoices', value: platformBilling.value.pending_invoices, hint: 'Waiting for admin approval', to: { path: '/plans', query: { tab: 'payments', status: 'pending' } } },
  { icon: 'wallet', label: 'Collected This Month', value: formatPhp(platformBilling.value.collected_this_month_php), hint: `${platformBilling.value.active_subscriptions} active · ${atRiskSubscriptions.value} at risk`, to: '/plans', currency: true },
])

const itSummary = computed(() => dashboard.value.it_summary || {
  classrooms: 0,
  rooms_with_cameras: 0,
  cameras: 0,
  cameras_with_ip: 0,
  edge_stations: 0,
  edge_stations_online: 0,
})
const itAttentionItems = computed(() => {
  const items = []
  const missingCameraRooms = Math.max(0, (itSummary.value.classrooms || 0) - (itSummary.value.rooms_with_cameras || 0))
  const missingIpCameras = Math.max(0, (itSummary.value.cameras || 0) - (itSummary.value.cameras_with_ip || 0))
  if (missingCameraRooms > 0) {
    items.push({
      label: `${missingCameraRooms} classroom${missingCameraRooms === 1 ? '' : 's'} without cameras`,
      to: { path: '/classes', query: { section: 'classrooms' } },
    })
  }
  if (missingIpCameras > 0) {
    items.push({
      label: `${missingIpCameras} camera${missingIpCameras === 1 ? '' : 's'} missing IP`,
      to: { path: '/classes', query: { section: 'cameras' } },
    })
  }
  if ((itSummary.value.edge_stations || 0) === 0) {
    items.push({
      label: 'No edge stations registered',
      to: { path: '/classes', query: { section: 'stations' } },
    })
  } else if ((itSummary.value.edge_stations_online || 0) === 0) {
    items.push({
      label: 'All edge stations offline',
      to: { path: '/classes', query: { section: 'stations' } },
    })
  }
  return items
})

const engagementBars = computed(() => {
  const distribution = dashboard.value.engagement.distribution
  return [
    { key: 'engaged', label: 'Engaged', color: 'var(--state-engaged)', textColor: 'var(--primary-dark)' },
    { key: 'attentive', label: 'Attentive', color: 'var(--state-attentive)', textColor: 'var(--primary-dark)' },
    { key: 'confused', label: 'Confused', color: 'var(--state-confused)', textColor: 'var(--text-muted)' },
    { key: 'bored', label: 'Bored', color: 'var(--state-bored)', textColor: 'var(--text-muted)' },
    { key: 'disengaged', label: 'Disengaged', color: 'var(--state-disengaged)', textColor: 'var(--text)' },
  ].map((item) => ({ ...item, percentage: distribution[item.key] }))
})

const scoredRecentSessions = computed(() => (
  [...(dashboard.value.recent_sessions || [])]
    .filter((session) => session.average_engagement !== null && session.average_engagement !== undefined)
    .reverse()
))

function resolvedColor(value) {
  const styles = getComputedStyle(document.documentElement)
  const match = value.match(/^var\((--[^)]+)\)$/)
  return match ? styles.getPropertyValue(match[1]).trim() : value
}

function destroyCharts() {
  donutChart?.destroy()
  donutChart = null
  trendChart?.destroy()
  trendChart = null
}

async function renderTeacherCharts() {
  destroyCharts()
  if (!isTeacherRole.value || loading.value) return
  await nextTick()

  if (donutCanvas.value && dashboard.value.engagement?.has_data) {
    donutChart = new Chart(donutCanvas.value, {
      type: 'doughnut',
      data: {
        labels: engagementBars.value.map((item) => item.label),
        datasets: [{
          data: engagementBars.value.map((item) => item.percentage),
          backgroundColor: engagementBars.value.map((item) => resolvedColor(item.color)),
          borderWidth: 2,
          borderColor: resolvedColor('var(--card)'),
          hoverOffset: 4,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '70%',
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (context) => `${context.label}: ${context.parsed}%`,
            },
          },
        },
      },
    })
  }

  if (trendCanvas.value && scoredRecentSessions.value.length) {
    const items = scoredRecentSessions.value
    trendChart = new Chart(trendCanvas.value, {
      type: 'bar',
      data: {
        labels: items.map((session) => session.subject_code),
        datasets: [{
          label: 'Positive engagement',
          data: items.map((session) => session.average_engagement),
          backgroundColor: resolvedColor('var(--primary)'),
          hoverBackgroundColor: resolvedColor('var(--primary-dark)'),
          borderRadius: 8,
          maxBarThickness: 36,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (entries) => {
                const session = items[entries[0]?.dataIndex]
                return session ? `${session.subject_code} · ${session.classroom}` : ''
              },
              label: (context) => `Avg. engagement: ${context.parsed.y}%`,
              afterLabel: (context) => {
                const session = items[context.dataIndex]
                return session?.date ? formatDate(session.date) : ''
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: resolvedColor('var(--text-muted)') },
          },
          y: {
            beginAtZero: true,
            max: 100,
            grid: { color: resolvedColor('var(--border)') },
            ticks: {
              color: resolvedColor('var(--text-muted)'),
              stepSize: 25,
              callback: (value) => `${value}%`,
            },
          },
        },
      },
    })
  }
}

function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  }).format(new Date(`${value}T00:00:00`))
}

function formatDuration(minutes) {
  if (minutes === null) return '-'
  const hours = Math.floor(minutes / 60)
  const remainder = minutes % 60
  return hours ? `${hours}h ${String(remainder).padStart(2, '0')}m` : `${remainder}m`
}

async function loadDashboard() {
  loading.value = true
  error.value = ''
  try {
    dashboard.value = await fetchDashboardSummary()
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    loading.value = false
  }
  await renderTeacherCharts()
}

watch(currentTheme, () => {
  if (isTeacherRole.value && !loading.value) renderTeacherCharts()
})

onMounted(loadDashboard)
onBeforeUnmount(destroyCharts)
</script>

<template>
  <AppLayout page-title="Dashboard">
    <template v-if="isTeacherRole">
      <div class="teacher-dashboard teacher-workspace-grid">
        <div class="teacher-workspace-main space-y-5">
          <div class="app-page-hero teacher-dashboard-hero page-card">
            <div class="teacher-dashboard-hero-copy">
              <h1>{{ greeting }}, {{ displayName }}!</h1>
              <p>Track your daily classes, saved lessons, and live classroom engagement.</p>
              <RouterLink to="/session" class="btn-primary"><span class="text-xl leading-none" aria-hidden="true">+</span> Start New Session</RouterLink>
            </div>
            <img class="teacher-dashboard-hero-art" src="/illustrations/teacher-hero.webp" width="960" height="640" alt="" aria-hidden="true">
          </div>

          <div v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
            {{ error }}
            <button type="button" class="ml-2 font-semibold underline" @click="loadDashboard">Try again</button>
          </div>

          <div v-if="loading" class="page-card p-10 text-center text-sm text-gray-500">
            Loading dashboard…
          </div>

          <template v-else>
            <div class="grid grid-cols-1 sm:grid-cols-2 2xl:grid-cols-4 gap-4 teacher-stats">
              <RouterLink
                v-for="card in statCards"
                :key="card.label"
                :to="card.to"
                :aria-label="`Open ${card.label}`"
                class="stat-card teacher-stat-card teacher-stat-link"
                :class="[`teacher-stat-${card.icon}`, { 'kpi-is-warning': card.icon === 'spark' && dashboard.alerts_today > 0 }]"
              >
                <span class="teacher-stat-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                    <template v-if="card.icon === 'book'"><path d="M12 6C9.5 4.5 6.5 4 3 4v14c3.5 0 6.5.5 9 2 2.5-1.5 5.5-2 9-2V4c-3.5 0-6.5.5-9 2Zm0 0v14" /></template>
                    <template v-else-if="card.icon === 'bookmark'"><path d="M6 4h12a1 1 0 0 1 1 1v16l-7-4-7 4V5a1 1 0 0 1 1-1Z" /></template>
                    <template v-else-if="card.icon === 'spark'"><path d="m13 2-8 11h6l-1 9 9-12h-6V2Z" /></template>
                    <template v-else><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M7 3v4m10-4v4M3 10h18m-13 4h4" /></template>
                  </svg>
                </span>
                <div class="teacher-stat-copy">
                  <p class="text-sm font-medium text-gray-500 mb-5">{{ card.label }}</p>
                  <h3 class="text-3xl font-bold text-navy mb-1 text-right">{{ card.value }}</h3>
                  <p class="text-xs text-gray-400">{{ card.hint }}</p>
                </div>
              </RouterLink>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 teacher-charts-grid">
              <section class="lg:col-span-5 page-card p-5 flex flex-col justify-between" aria-label="Today's engagement distribution">
                <div class="flex items-start justify-between gap-2 mb-4">
                  <div class="teacher-panel-heading">
                    <span class="teacher-panel-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m13 2-8 11h6l-1 9 9-12h-6V2Z" /></svg></span>
                    <div>
                      <h3 class="text-sm font-semibold text-navy">Today’s Engagement</h3>
                      <p class="text-xs text-gray-400 mt-0.5">
                        {{ dashboard.engagement.has_data ? `${dashboard.engagement.total_detected} detections today` : 'Class engagement snapshot' }}
                      </p>
                    </div>
                  </div>
                  <span
                    class="rounded-full px-2.5 py-1 text-xs font-semibold flex-shrink-0"
                    :class="dashboard.alerts_today > 0 ? 'teacher-alert-badge bg-red-50 text-danger' : 'bg-gray-100 text-gray-600'"
                  >
                    {{ dashboard.alerts_today }} {{ dashboard.alerts_today === 1 ? 'alert' : 'alerts' }}
                  </span>
                </div>

                <div v-if="dashboard.engagement.has_data" class="flex flex-col items-center">
                  <div class="teacher-donut-wrap">
                    <canvas ref="donutCanvas" aria-label="Today's engagement breakdown chart"></canvas>
                    <div class="teacher-donut-center" aria-hidden="true">
                      <strong>{{ dashboard.engagement.average_score }}%</strong>
                      <span>Engaged</span>
                    </div>
                  </div>
                  <div class="mt-4 grid w-full grid-cols-2 gap-x-4 gap-y-2 text-xs">
                    <div v-for="item in engagementBars" :key="item.key" class="flex items-center justify-between gap-2">
                      <span class="flex items-center gap-1.5 text-gray-600 truncate">
                        <span class="w-2.5 h-2.5 rounded-full flex-shrink-0" :style="{ background: item.color }"></span>
                        {{ item.label }}
                      </span>
                      <span class="font-semibold tabular-nums" :style="{ color: item.textColor }">{{ item.percentage }}%</span>
                    </div>
                  </div>
                </div>

                <div v-else class="teacher-engagement-empty py-6 text-center text-sm text-gray-500">
                  <img src="/illustrations/teacher-engagement-empty.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
                  <p>No engagement data has been recorded today.</p>
                </div>
              </section>

              <section class="lg:col-span-7 page-card p-5 flex flex-col justify-between" aria-label="Recent session engagement">
                <div class="flex items-start justify-between gap-2 mb-4">
                  <div class="teacher-panel-heading">
                    <span class="teacher-panel-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h3v-6H4v6Zm6 0h3V9h-3v11Zm6 0h3V4h-3v16Z" /></svg></span>
                    <div>
                      <h3 class="text-sm font-semibold text-navy">Session Engagement</h3>
                      <p class="text-xs text-gray-400 mt-0.5">Average positive engagement across recent sessions</p>
                    </div>
                  </div>
                  <RouterLink to="/analytics" class="app-action-link text-xs font-semibold text-brand flex-shrink-0">Analytics →</RouterLink>
                </div>

                <div v-if="scoredRecentSessions.length" class="teacher-trend-wrap">
                  <canvas ref="trendCanvas" aria-label="Recent sessions average engagement chart"></canvas>
                </div>
                <div v-else class="py-10 text-center text-sm text-gray-500">
                  <p class="font-medium text-navy">No scored sessions yet</p>
                  <p class="mt-1 text-xs text-gray-400">Completed sessions with engagement readings will appear here.</p>
                </div>
              </section>
            </div>

            <div class="page-card overflow-hidden teacher-recent-sessions">
              <div class="flex items-center justify-between px-6 py-4 border-b border-gray-100">
                <div class="teacher-panel-heading">
                  <span class="teacher-panel-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg></span>
                  <div>
                    <h3 class="text-sm font-semibold text-navy">Recent Sessions</h3>
                    <p class="text-xs text-gray-400 mt-0.5">Your five most recent accessible sessions</p>
                  </div>
                </div>
                <RouterLink to="/analytics" class="app-action-link text-xs font-semibold text-brand">View all →</RouterLink>
              </div>
              <div v-if="!dashboard.recent_sessions.length" class="px-6 py-12 text-center text-sm text-gray-500">
                <img class="teacher-sessions-empty-art" src="/illustrations/teacher-sessions-empty.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
                <p>No classroom sessions have been recorded yet.</p>
              </div>
              <div v-else class="responsive-data-scroll overflow-x-auto">
                <table class="app-data-table responsive-data-table w-full min-w-[680px] text-sm teacher-sessions-table">
                  <thead>
                    <tr>
                      <th class="text-left px-6 py-3">Subject</th>
                      <th class="text-left px-6 py-3">Class</th>
                      <th class="text-left px-6 py-3">Date</th>
                      <th class="text-left px-6 py-3">Duration</th>
                      <th class="text-left px-6 py-3">Avg. Eng.</th>
                      <th class="text-left px-6 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="session in dashboard.recent_sessions" :key="session.id">
                      <td class="px-6 py-3.5 font-medium text-navy" data-label="Subject" data-primary>
                        {{ session.subject_name }}
                        <span class="block text-xs font-normal text-gray-400">{{ session.subject_code }}</span>
                      </td>
                      <td class="px-6 py-3.5 text-gray-500" data-label="Class">{{ session.classroom }}</td>
                      <td class="px-6 py-3.5 text-gray-500" data-label="Date">{{ formatDate(session.date) }}</td>
                      <td class="px-6 py-3.5 text-gray-500" data-label="Duration">{{ formatDuration(session.duration_minutes) }}</td>
                      <td class="px-6 py-3.5 font-semibold text-brand" data-label="Average engagement">
                        {{ session.average_engagement === null ? '-' : `${session.average_engagement}%` }}
                      </td>
                      <td class="px-6 py-3.5" data-label="Status">
                        <span :class="session.status === 'completed' ? 'badge-engaged' : 'badge-attentive'">
                          {{ meetingOutcome(session) }}
                        </span>
                        <p v-if="session.lesson_id" class="mt-1 text-xs text-gray-500">Lesson {{ lessonState(session) }}</p>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </div>

        <TeacherScheduleRail />
      </div>
    </template>

    <template v-else>
    <div v-if="isTeacher" class="app-page-hero teacher-dashboard-hero page-card mb-6">
      <div class="teacher-dashboard-hero-copy">
        <h1>{{ greeting }}, {{ displayName }}!</h1>
        <p>Here is the latest data available to your account.</p>
        <RouterLink to="/session" class="btn-primary"><span class="text-xl leading-none" aria-hidden="true">+</span> Start New Session</RouterLink>
      </div>
      <img class="teacher-dashboard-hero-art" src="/illustrations/teacher-hero.webp" width="960" height="640" alt="" aria-hidden="true">
    </div>
    <div v-else class="app-page-hero flex items-center justify-between gap-4 mb-6" :class="(isSystemAdmin || isItAdmin) ? 'platform-hero' : 'dashboard-hero'">
      <div>
        <h1 class="text-xl font-bold text-navy">{{ isSystemAdmin ? 'Platform overview' : `${greeting}, ${displayName}` }}</h1>
        <p class="text-sm text-gray-400 mt-0.5">{{ isSystemAdmin ? 'Create organizations and assign their administrators, monthly plans, and billing.' : isItAdmin ? 'Manage classrooms, camera IP addresses, and edge stations for your organization.' : 'Here is the latest data available to your account.' }}</p>
      </div>
      <img v-if="isSystemAdmin || isItAdmin" class="platform-hero-art" :src="isItAdmin ? '/illustrations/classes-hero.webp' : '/illustrations/platform-hero.webp'" width="960" height="640" alt="" aria-hidden="true">
      <RouterLink :to="isSystemAdmin ? '/organizations' : isItAdmin ? '/classes' : '/session'" class="btn-primary">{{ isSystemAdmin ? 'Manage Organizations' : isItAdmin ? 'Open Infrastructure' : 'Start New Session' }}</RouterLink>
    </div>

    <div v-if="error" class="mb-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
      {{ error }}
      <button type="button" class="ml-2 font-semibold underline" @click="loadDashboard">Try again</button>
    </div>

    <div v-if="loading" class="page-card p-10 text-center text-sm text-gray-500">
      Loading dashboard…
    </div>

    <template v-else-if="isSystemAdmin">
      <div v-if="platformAttentionItems.length" class="platform-attention-bar mb-6" role="status">
        <div>
          <p class="text-sm font-semibold">Needs attention</p>
          <p class="text-xs text-gray-600">Review pending billing approvals or incomplete school setups.</p>
        </div>
        <div class="platform-attention-links">
          <RouterLink v-for="item in platformAttentionItems" :key="item.label" :to="item.to" class="btn-secondary">
            {{ item.label }} →
          </RouterLink>
        </div>
      </div>

      <div class="platform-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <RouterLink
          v-for="card in platformCards"
          :key="card.label"
          :to="card.to"
          :aria-label="`View ${card.label}`"
          class="platform-stat-card stat-card"
          :class="{ 'platform-stat-card-currency': card.currency, 'kpi-is-warning': card.attention }"
        >
          <span class="platform-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <template v-if="card.icon === 'building'">
                <path d="M4 21V4.5A1.5 1.5 0 0 1 5.5 3h13A1.5 1.5 0 0 1 20 4.5V21M2.5 21h19M8 7h2m4 0h2M8 11h2m4 0h2M8 15h2m4 0h2M10 21v-3h4v3" />
              </template>
              <template v-else-if="card.icon === 'invoice'">
                <path d="M6 3h9l4 4v14H6zM15 3v4h4M9 12h6M9 16h4" />
              </template>
              <template v-else-if="card.icon === 'users'">
                <circle cx="9" cy="8" r="3" /><path d="M2.5 20v-1a5.5 5.5 0 0 1 11 0v1h-11Z" /><circle cx="17.5" cy="8" r="2.5" /><path d="M15.5 15a5 5 0 0 1 6 4.9V20h-6" />
              </template>
              <template v-else-if="card.icon === 'wallet'">
                <rect x="2.5" y="5.5" width="19" height="13" rx="2.5" /><path d="M2.5 10.5h19M7 15h4" />
              </template>
              <template v-else>
                <circle cx="9" cy="8" r="3" /><path d="M2.5 20v-1a5.5 5.5 0 0 1 11 0v1h-11ZM18 5v7m-3.5-3.5h7" />
              </template>
            </svg>
          </span>
          <div class="platform-stat-copy">
            <p class="text-sm font-medium text-gray-500">{{ card.label }}</p>
            <h3 class="text-3xl font-bold text-navy text-right">{{ card.value }}</h3>
            <p class="text-xs text-gray-400">{{ card.hint }}</p>
          </div>
        </RouterLink>
      </div>

      <div class="platform-links platform-links-three grid gap-5 lg:grid-cols-3">
        <RouterLink to="/organizations" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Organizations</h3>
          <p class="mt-2 text-sm text-gray-500">Add, update, archive, or restore schools on TAGAD.</p>
          <div class="platform-link-body">
            <img src="/illustrations/organizations.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in ['Create new organizations', 'Update organization details', 'Archive or restore organizations']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Open organizations <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
        <RouterLink to="/users" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Organization Administrators</h3>
          <p class="mt-2 text-sm text-gray-500">Create the administrator account responsible for each school’s setup.</p>
          <div class="platform-link-body">
            <img src="/illustrations/administrators.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in ['Assign organization admins', 'Manage administrator access', 'Maintain setup and permissions']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Open administrators <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
        <RouterLink to="/plans" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Plans &amp; Subscriptions</h3>
          <p class="mt-2 text-sm text-gray-500">Manage monthly tiers, approve institutional invoices, and review renewals.</p>
          <div class="platform-link-body">
            <img src="/illustrations/platform-hero.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in [`${platformBilling.active_subscriptions} active · ${platformBilling.trial_subscriptions} trial`, `${platformBilling.pending_invoices} pending invoice approval(s)`, 'Configure monthly plan quotas']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Open plans &amp; billing <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
      </div>
    </template>

    <template v-else-if="isItAdmin">
      <div v-if="itAttentionItems.length" class="platform-attention-bar mb-6" role="status">
        <div>
          <p class="text-sm font-semibold">Needs attention</p>
          <p class="text-xs text-gray-600">Complete classroom camera IP setup or bring an edge station online.</p>
        </div>
        <div class="platform-attention-links">
          <RouterLink v-for="item in itAttentionItems" :key="item.label" :to="item.to" class="btn-secondary">
            {{ item.label }} →
          </RouterLink>
        </div>
      </div>

      <div class="platform-stats grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <RouterLink
          v-for="card in statCards"
          :key="card.label"
          :to="card.to"
          :aria-label="`Open ${card.label}`"
          class="platform-stat-card stat-card"
          :class="{ 'kpi-is-warning': card.icon === 'alert' && Number(card.value) > 0 }"
        >
          <span class="platform-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <template v-if="card.icon === 'classroom'">
                <path d="M3 21h18M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16M9 7h2m2 0h2M9 11h2m2 0h2M9 15h6" />
              </template>
              <template v-else-if="card.icon === 'camera'">
                <rect x="3" y="6" width="13" height="12" rx="2" /><path d="m16 10 5-3v10l-5-3" />
              </template>
              <template v-else-if="card.icon === 'station'">
                <rect x="3" y="4" width="18" height="7" rx="2" /><rect x="3" y="13" width="18" height="7" rx="2" /><path d="M7 7.5h.01M7 16.5h.01M11 7.5h6M11 16.5h6" />
              </template>
              <template v-else>
                <path d="M12 9v4m0 4h.01M10.3 3.9 2.6 17.3A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.7L13.7 3.9a2 2 0 0 0-3.4 0Z" />
              </template>
            </svg>
          </span>
          <div class="platform-stat-copy">
            <p class="text-sm font-medium text-gray-500">{{ card.label }}</p>
            <h3 class="text-3xl font-bold text-navy text-right">{{ card.value }}</h3>
            <p class="text-xs text-gray-400">{{ card.hint }}</p>
          </div>
        </RouterLink>
      </div>

      <div class="platform-links platform-links-three grid gap-5 lg:grid-cols-3">
        <RouterLink :to="{ path: '/classes', query: { section: 'classrooms' } }" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Classrooms</h3>
          <p class="mt-2 text-sm text-gray-500">Create rooms, set room capacity, and track camera readiness.</p>
          <div class="platform-link-body">
            <img src="/illustrations/classes-hero.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in ['Add and edit classrooms', 'Set building and seat capacity', 'Track camera readiness per room']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Manage classrooms <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
        <RouterLink :to="{ path: '/classes', query: { section: 'cameras' } }" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Cameras</h3>
          <p class="mt-2 text-sm text-gray-500">Assign front, left, and right IP cameras and manage device status.</p>
          <div class="platform-link-body">
            <img src="/illustrations/organizations.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in ['Assign front, left, and right positions', 'Edit camera IP addresses inline', 'Toggle active or disabled status']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Configure cameras <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
        <RouterLink :to="{ path: '/classes', query: { section: 'stations' } }" class="platform-link-card page-card p-6 hover:border-brand transition-colors">
          <h3 class="text-base font-semibold text-navy">Edge Stations</h3>
          <p class="mt-2 text-sm text-gray-500">Register classroom processing nodes, rotate keys, and check status.</p>
          <div class="platform-link-body">
            <img src="/illustrations/platform-hero.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <ul>
              <li v-for="item in [`${itSummary.edge_stations} registered · ${itSummary.edge_stations_online} online`, 'Copy setup command & rotate keys', 'Assign stations to classrooms']" :key="item">
                <span class="platform-check-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg></span>
                <span>{{ item }}</span>
              </li>
            </ul>
          </div>
          <span class="platform-link-indicator">Open edge stations <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg></span>
        </RouterLink>
      </div>
    </template>

    <template v-else>
      <div :class="isTeacher ? 'teacher-dashboard' : ''">
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6" :class="isTeacher ? 'teacher-stats' : ''">
        <RouterLink
          v-for="card in statCards"
          :key="card.label"
          :to="card.to"
          :aria-label="`Open ${card.label}`"
          class="stat-card"
          :class="isTeacher ? `teacher-stat-card teacher-stat-link teacher-stat-${card.icon}` : ''"
        >
          <span v-if="isTeacher" class="teacher-stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <template v-if="card.icon === 'classroom'"><path d="M3 4h18v13H3zM8 21l4-4 4 4M8 9h8M8 12h5" /></template>
              <template v-else-if="card.icon === 'book'"><path d="M12 6C9.5 4.5 6.5 4 3 4v14c3.5 0 6.5.5 9 2 2.5-1.5 5.5-2 9-2V4c-3.5 0-6.5.5-9 2Zm0 0v14" /></template>
              <template v-else-if="card.icon === 'camera'"><rect x="3" y="6" width="13" height="12" rx="2" /><path d="m16 10 5-3v10l-5-3" /></template>
              <template v-else-if="card.icon === 'bookmark'"><path d="M6 4h12a1 1 0 0 1 1 1v16l-7-4-7 4V5a1 1 0 0 1 1-1Z" /></template>
              <template v-else-if="card.icon === 'spark'"><path d="m13 2-8 11h6l-1 9 9-12h-6V2Z" /></template>
              <template v-else><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M7 3v4m10-4v4M3 10h18m-13 4h4" /></template>
            </svg>
          </span>
          <div :class="isTeacher ? 'teacher-stat-copy' : ''">
            <p class="text-sm font-medium text-gray-500 mb-5">{{ card.label }}</p>
            <h3 class="text-3xl font-bold text-navy mb-1 text-right">{{ card.value }}</h3>
            <p class="text-xs text-gray-400">{{ card.hint }}</p>
          </div>
        </RouterLink>
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-3 gap-6" :class="isTeacher ? 'teacher-dashboard-grid' : ''">
        <div class="xl:col-span-2 page-card overflow-hidden" :class="isTeacher ? 'teacher-recent-sessions' : ''">
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-100">
            <div class="teacher-panel-heading">
              <span v-if="isTeacher" class="teacher-panel-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg></span>
              <div>
              <h3 class="text-sm font-semibold text-navy">Recent Sessions</h3>
              <p class="text-xs text-gray-400 mt-0.5">Your five most recent accessible sessions</p>
              </div>
            </div>
            <RouterLink to="/analytics" class="app-action-link text-xs font-semibold text-brand">View all →</RouterLink>
          </div>
          <div v-if="!dashboard.recent_sessions.length" class="px-6 py-12 text-center text-sm text-gray-500">
            <img v-if="isTeacher" class="teacher-sessions-empty-art" src="/illustrations/teacher-sessions-empty.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
            <p>No classroom sessions have been recorded yet.</p>
          </div>
          <div v-else class="responsive-data-scroll overflow-x-auto">
            <table class="app-data-table responsive-data-table w-full min-w-[760px] text-sm" :class="isTeacher ? 'teacher-sessions-table' : ''">
              <thead>
                <tr>
                  <th class="text-left px-6 py-3">Subject</th>
                  <th class="text-left px-6 py-3">Class</th>
                  <th class="text-left px-6 py-3">Date</th>
                  <th class="text-left px-6 py-3">Duration</th>
                  <th class="text-left px-6 py-3">Avg. Eng.</th>
                  <th class="text-left px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="session in dashboard.recent_sessions" :key="session.id">
                  <td class="px-6 py-3.5 font-medium text-navy" data-label="Subject" data-primary>
                    {{ session.subject_name }}
                    <span class="block text-xs font-normal text-gray-400">{{ session.subject_code }}</span>
                  </td>
                  <td class="px-6 py-3.5 text-gray-500" data-label="Class">{{ session.classroom }}</td>
                  <td class="px-6 py-3.5 text-gray-500" data-label="Date">{{ formatDate(session.date) }}</td>
                  <td class="px-6 py-3.5 text-gray-500" data-label="Duration">{{ formatDuration(session.duration_minutes) }}</td>
                  <td class="px-6 py-3.5 font-semibold text-brand" data-label="Average engagement">
                    {{ session.average_engagement === null ? '—' : `${session.average_engagement}%` }}
                  </td>
                  <td class="px-6 py-3.5" data-label="Status">
                    <span :class="session.status === 'completed' ? 'badge-engaged' : 'badge-attentive'">
                      {{ meetingOutcome(session) }}
                    </span>
                    <p v-if="session.lesson_id" class="mt-1 text-xs text-gray-500">Lesson {{ lessonState(session) }}</p>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <aside class="page-card p-5 flex flex-col justify-between" :class="isTeacher ? 'teacher-side-panels' : ''">
          <div :class="isTeacher ? 'teacher-engagement-panel' : ''">
            <div class="flex items-start justify-between mb-4">
              <div class="teacher-panel-heading">
                <span v-if="isTeacher" class="teacher-panel-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m13 2-8 11h6l-1 9 9-12h-6V2Z" /></svg></span>
                <div>
                <h3 class="text-sm font-semibold text-navy">Today's Engagement</h3>
                <p v-if="dashboard.engagement.has_data" class="text-xs text-gray-400 mt-1">
                  {{ dashboard.engagement.total_detected }} detections · {{ dashboard.engagement.average_score }}% engaged
                </p>
                </div>
              </div>
              <span class="teacher-alert-badge rounded-full bg-red-50 px-2.5 py-1 text-xs font-semibold text-danger">
                {{ dashboard.alerts_today }} alerts
              </span>
            </div>
            <div v-if="dashboard.engagement.has_data" class="space-y-3.5">
              <div v-for="item in engagementBars" :key="item.key">
                <div class="flex justify-between text-xs mb-1.5">
                  <span class="font-medium text-gray-600">{{ item.label }}</span>
                  <span class="font-semibold" :style="{ color: item.textColor }">{{ item.percentage }}%</span>
                </div>
                <div class="h-1.5 rounded-full bg-gray-100 overflow-hidden">
                  <div class="h-full rounded-full" :style="{ width: `${item.percentage}%`, background: item.color }"></div>
                </div>
              </div>
            </div>
            <div v-else class="teacher-engagement-empty py-6 text-center text-sm text-gray-500">
              <img v-if="isTeacher" src="/illustrations/teacher-engagement-empty.webp" width="960" height="640" loading="lazy" alt="" aria-hidden="true">
              <p>No engagement data has been recorded today.</p>
            </div>
          </div>

          <div class="mt-5 border-t border-gray-200 pt-5" :class="isTeacher ? 'teacher-actions-panel' : ''">
            <h3 class="text-xs font-semibold uppercase tracking-wide text-gray-400 mb-3">Quick Actions</h3>
            <div class="space-y-1 text-sm teacher-action-list">
              <RouterLink to="/session" class="block rounded-lg px-3 py-2.5 text-gray-600 hover:bg-gray-50">Start Monitoring<span v-if="isTeacher" class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="m7 4 13 8-13 8V4Z" /></svg></span><span v-if="isTeacher" class="teacher-action-arrow" aria-hidden="true">→</span></RouterLink>
              <RouterLink to="/reports" class="block rounded-lg px-3 py-2.5 text-gray-600 hover:bg-gray-50">View Reports<span v-if="isTeacher" class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h3v-6H4v6Zm6 0h3V9h-3v11Zm6 0h3V4h-3v16Z" /></svg></span><span v-if="isTeacher" class="teacher-action-arrow" aria-hidden="true">→</span></RouterLink>
              <RouterLink :to="isTeacherRole ? { path: '/classes', query: { section: 'my_schedule' } } : '/classes'" class="block rounded-lg px-3 py-2.5 text-gray-600 hover:bg-gray-50">{{ isTeacherRole ? 'My Schedule' : 'View Classes' }}<span v-if="isTeacher" class="teacher-action-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18v13H3zM8 21l4-4 4 4" /></svg></span><span v-if="isTeacher" class="teacher-action-arrow" aria-hidden="true">→</span></RouterLink>
            </div>
          </div>
        </aside>
      </div>
      </div>
    </template>
    </template>
  </AppLayout>
</template>
