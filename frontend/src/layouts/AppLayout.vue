<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { currentUser, logout } from "../auth";
import ThemeToggle from "../components/ThemeToggle.vue";

const props = defineProps({
  pageTitle: String,
  focusMode: { type: Boolean, default: false },
});

const route = useRoute();
const router = useRouter();
const sidebar = ref(null);
const sidebarToggle = ref(null);
const viewportWidth = ref(window.innerWidth);
const sidebarOpen = ref(window.innerWidth >= 1024);
const logoutPending = ref(false);
const logoutError = ref("");

const isPhone = computed(() => viewportWidth.value < 768);
const sidebarToggleLabel = computed(() => {
  if (isPhone.value) return sidebarOpen.value ? "Close navigation" : "Open navigation";
  return sidebarOpen.value ? "Collapse sidebar" : "Expand sidebar";
});

const displayName = computed(() => {
  const fullName = [currentUser.value?.first_name, currentUser.value?.last_name]
    .filter(Boolean)
    .join(" ");
  return fullName || currentUser.value?.username || "User";
});
const initials = computed(() =>
  displayName.value
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase(),
);
const roleLabel = computed(() => {
  const role = currentUser.value?.role || "";
  if (role === "it_admin") return "IT Administrator";
  return role
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
});
const canManageUsers = computed(() =>
  ["system_admin", "org_admin"].includes(currentUser.value?.role),
);
const isSystemAdmin = computed(() => currentUser.value?.role === "system_admin");
const isOrgAdmin = computed(() => currentUser.value?.role === "org_admin");
const isItAdmin = computed(() => currentUser.value?.role === "it_admin");
const subscriptionLocked = computed(() =>
  Boolean(currentUser.value?.subscription_locked && !isSystemAdmin.value),
);
const inGracePeriod = computed(() =>
  Boolean(currentUser.value?.in_grace_period && !subscriptionLocked.value && !isSystemAdmin.value),
);
const graceDaysRemaining = computed(() => Number(currentUser.value?.grace_days_remaining || 0));
const subscriptionReason = computed(() => currentUser.value?.subscription_reason || "");
const usePastelShell = computed(() =>
  ["system_admin", "org_admin", "it_admin", "teacher"].includes(currentUser.value?.role),
);

watch(
  () => props.focusMode,
  (val) => {
    sidebarOpen.value = !val && window.innerWidth >= 1024;
  },
);

watch(
  () => route.fullPath,
  () => {
    if (isPhone.value) sidebarOpen.value = false;
  },
);

function viewportBand(width) {
  if (width < 768) return "phone";
  if (width < 1024) return "tablet";
  return "desktop";
}

let activeViewportBand = viewportBand(window.innerWidth);

function handleViewportResize() {
  const width = window.innerWidth;
  const nextBand = viewportBand(width);
  viewportWidth.value = width;
  if (nextBand !== activeViewportBand) {
    sidebarOpen.value = !props.focusMode && nextBand === "desktop";
    activeViewportBand = nextBand;
  }
}

function focusFirstNavigationLink() {
  sidebar.value?.querySelector(".nav-link")?.focus();
}

async function toggleSidebar() {
  sidebarOpen.value = !sidebarOpen.value;
  if (isPhone.value && sidebarOpen.value) {
    await nextTick();
    focusFirstNavigationLink();
  }
}

function closeMobileSidebar({ restoreFocus = false } = {}) {
  if (!isPhone.value || !sidebarOpen.value) return;
  sidebarOpen.value = false;
  if (restoreFocus) nextTick(() => sidebarToggle.value?.focus());
}

function handleSidebarKeydown(event) {
  if (!isPhone.value || !sidebarOpen.value) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeMobileSidebar({ restoreFocus: true });
    return;
  }
  if (event.key !== "Tab") return;

  const focusable = Array.from(
    sidebar.value?.querySelectorAll('a[href], button:not([disabled]), summary, [tabindex]:not([tabindex="-1"])') || [],
  );
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

onMounted(() => window.addEventListener("resize", handleViewportResize));
onBeforeUnmount(() => window.removeEventListener("resize", handleViewportResize));

const isActive = (path) => route.path === path;

async function handleLogout() {
  logoutPending.value = true;
  logoutError.value = "";
  try {
    await logout();
    await router.replace("/login");
  } catch (error) {
    logoutError.value = error.message;
  } finally {
    logoutPending.value = false;
  }
}
</script>

<template>
  <div class="app-shell min-h-screen flex bg-bg-main" :class="usePastelShell ? 'platform-shell' : ''">
    <!-- ── Sidebar: expanded or icon rail, hidden only in focus mode ── -->
    <div
      v-if="isPhone && sidebarOpen && !focusMode"
      class="app-sidebar-backdrop"
      aria-hidden="true"
      @click="closeMobileSidebar({ restoreFocus: true })"
    ></div>

    <aside
      v-if="!focusMode"
      id="app-navigation"
      ref="sidebar"
      class="app-sidebar fixed top-0 left-0 h-full w-64 flex flex-col z-30 bg-white border-r border-gray-200 transition-transform duration-500 ease-in-out"
      :class="[
        isPhone && !sidebarOpen ? '-translate-x-full' : 'translate-x-0',
        sidebarOpen ? 'app-sidebar-expanded' : 'app-sidebar-collapsed',
        isPhone ? 'app-sidebar-mobile' : '',
      ]"
      :role="isPhone && sidebarOpen ? 'dialog' : undefined"
      :aria-modal="isPhone && sidebarOpen ? 'true' : undefined"
      :aria-label="isPhone && sidebarOpen ? 'Main navigation' : undefined"
      :aria-hidden="isPhone && !sidebarOpen ? 'true' : undefined"
      :inert="isPhone && !sidebarOpen"
      @keydown="handleSidebarKeydown"
    >
      <!-- Logo -->
      <div
        class="app-sidebar-brand flex items-center justify-center gap-3 px-5 h-16 border-b border-gray-100 flex-shrink-0"
      >
        <img
          src="/tagad_logo.svg"
          alt="TAGAD Logo"
          class="w-20 h-25 object-contain flex-shrink-0"
        />
        <div class="font-bold text-gray-900 text-base leading-none">TAGAD</div>
      </div>

      <!-- Nav -->
      <nav class="app-sidebar-nav flex-1 px-4 py-5 overflow-y-auto space-y-0.5">
        <p
          class="text-xs font-semibold text-gray-400 uppercase tracking-widest px-2 mb-3"
        >
          {{ isSystemAdmin ? "PLATFORM" : "MENU" }}
        </p>

        <template v-if="!subscriptionLocked">
        <RouterLink
          to="/dashboard"
          title="Dashboard"
          :aria-current="isActive('/dashboard') ? 'page' : undefined"
          :class="['nav-link', isActive('/dashboard') ? 'active' : '']"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M3.75 6A2.25 2.25 0 0 1 6 3.75h2.25A2.25 2.25 0 0 1 10.5 6v2.25a2.25 2.25 0 0 1-2.25 2.25H6a2.25 2.25 0 0 1-2.25-2.25V6ZM3.75 15.75A2.25 2.25 0 0 1 6 13.5h2.25a2.25 2.25 0 0 1 2.25 2.25V18a2.25 2.25 0 0 1-2.25 2.25H6A2.25 2.25 0 0 1 3.75 18v-2.25ZM13.5 6a2.25 2.25 0 0 1 2.25-2.25H18A2.25 2.25 0 0 1 20.25 6v2.25A2.25 2.25 0 0 1 18 10.5h-2.25a2.25 2.25 0 0 1-2.25-2.25V6ZM13.5 15.75a2.25 2.25 0 0 1 2.25-2.25H18a2.25 2.25 0 0 1 2.25 2.25V18A2.25 2.25 0 0 1 18 20.25h-2.25A2.25 2.25 0 0 1 13.5 18v-2.25Z"
            />
          </svg>
          Dashboard
        </RouterLink>

        <RouterLink
          v-if="!isSystemAdmin && !isItAdmin"
          to="/session"
          title="Live Session"
          :aria-current="isActive('/session') ? 'page' : undefined"
          :class="['nav-link', isActive('/session') ? 'active' : '']"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M15.75 10.5l4.72-4.72a.75.75 0 0 1 1.28.53v11.38a.75.75 0 0 1-1.28.53l-4.72-4.72M4.5 18.75h9a2.25 2.25 0 0 0 2.25-2.25v-9a2.25 2.25 0 0 0-2.25-2.25h-9A2.25 2.25 0 0 0 2.25 7.5v9a2.25 2.25 0 0 0 2.25 2.25Z"
            />
          </svg>
          Live Session
        </RouterLink>

        <RouterLink
          v-if="isSystemAdmin"
          to="/organizations"
          title="Organizations"
          :aria-current="isActive('/organizations') ? 'page' : undefined"
          :class="['nav-link', isActive('/organizations') ? 'active' : '']"
        >
          <svg xmlns="http://www.w3.org/2000/svg" class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
            <path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15l-.75 18H5.25L4.5 3Zm3.75 4.5h.008v.008H8.25V7.5Zm0 4.5h.008v.008H8.25V12Zm3.75-4.5h.008v.008H12V7.5Zm0 4.5h.008v.008H12V12Zm3.75-4.5h.008v.008h-.008V7.5Zm0 4.5h.008v.008h-.008V12ZM9.75 21v-4.5h4.5V21" />
          </svg>
          Organizations
        </RouterLink>

        <RouterLink
          v-if="isSystemAdmin"
          to="/plans"
          title="Plans & Billing"
          :aria-current="isActive('/plans') ? 'page' : undefined"
          :class="['nav-link', isActive('/plans') ? 'active' : '']"
        >
          <svg xmlns="http://www.w3.org/2000/svg" class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
            <path stroke-linecap="round" stroke-linejoin="round" d="M2.25 8.25h19.5M2.25 9h19.5m-16.5 5.25h6m-6 2.25h3m-3.75 3h15a2.25 2.25 0 0 0 2.25-2.25V6.75A2.25 2.25 0 0 0 19.5 4.5h-15a2.25 2.25 0 0 0-2.25 2.25v10.5A2.25 2.25 0 0 0 4.5 19.5Z" />
          </svg>
          Plans &amp; Billing
        </RouterLink>

        <RouterLink
          v-if="!isSystemAdmin && !isItAdmin"
          to="/analytics"
          title="Analytics"
          :aria-current="isActive('/analytics') ? 'page' : undefined"
          :class="['nav-link', isActive('/analytics') ? 'active' : '']"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 0 1 3 19.875v-6.75ZM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V8.625ZM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V4.125Z"
            />
          </svg>
          Analytics
        </RouterLink>

        <RouterLink
          v-if="!isSystemAdmin"
          to="/classes"
          :title="isItAdmin ? 'Infrastructure' : 'Classes'"
          :aria-current="isActive('/classes') ? 'page' : undefined"
          :class="['nav-link', isActive('/classes') ? 'active' : '']"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M18 18.72a9.094 9.094 0 0 0 3.741-.479 3 3 0 0 0-4.682-2.72m.94 3.198.001.031c0 .225-.012.447-.037.666A11.944 11.944 0 0 1 12 21c-2.17 0-4.207-.576-5.963-1.584A6.062 6.062 0 0 1 6 18.719m12 0a5.971 5.971 0 0 0-.941-3.197m0 0A5.995 5.995 0 0 0 12 12.75a5.995 5.995 0 0 0-5.058 2.772m0 0a3 3 0 0 0-4.681 2.72 8.986 8.986 0 0 0 3.74.477m.94-3.197a5.971 5.971 0 0 0-.94 3.197M15 6.75a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm6 3a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0Zm-13.5 0a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0Z"
            />
          </svg>
          {{ isItAdmin ? "Infrastructure" : "Classes" }}
        </RouterLink>

        <RouterLink
          v-if="canManageUsers"
          to="/users"
          :title="isSystemAdmin ? 'Organization Admins' : 'User Management'"
          :aria-current="isActive('/users') ? 'page' : undefined"
          :class="['nav-link', isActive('/users') ? 'active' : '']"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M18 7.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM9 8.25a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0ZM3.75 18a5.25 5.25 0 0 1 10.5 0v.75h-10.5V18ZM14.25 18a5.23 5.23 0 0 0-1.086-3.2A4.5 4.5 0 0 1 21 17.85v.9h-6.75V18Z"
            />
          </svg>
          {{ isSystemAdmin ? "Organization Admins" : "User Management" }}
        </RouterLink>
        </template>

        <RouterLink
          v-if="isOrgAdmin"
          to="/billing"
          title="Billing & Plan"
          :aria-current="isActive('/billing') ? 'page' : undefined"
          :class="['nav-link', isActive('/billing') ? 'active' : '']"
        >
          <svg xmlns="http://www.w3.org/2000/svg" class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
            <path stroke-linecap="round" stroke-linejoin="round" d="M2.25 8.25h19.5M2.25 9h19.5m-16.5 5.25h6m-6 2.25h3m-3.75 3h15a2.25 2.25 0 0 0 2.25-2.25V6.75A2.25 2.25 0 0 0 19.5 4.5h-15a2.25 2.25 0 0 0-2.25 2.25v10.5A2.25 2.25 0 0 0 4.5 19.5Z" />
          </svg>
          Billing &amp; Plan
        </RouterLink>

        <div class="pt-4 mt-3 border-t border-gray-100 space-y-0.5">
          <p
            class="text-xs font-semibold text-gray-400 uppercase tracking-widest px-2 mb-3"
          >
            OTHERS
          </p>

          <RouterLink
            v-if="!subscriptionLocked && !isSystemAdmin && !isItAdmin"
            to="/reports"
            title="Reports"
            :aria-current="isActive('/reports') ? 'page' : undefined"
            :class="['nav-link', isActive('/reports') ? 'active' : '']"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              class="w-5 h-5 flex-shrink-0"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="1.8"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z"
              />
            </svg>
            Reports
          </RouterLink>

          <RouterLink
            v-if="!subscriptionLocked && !isSystemAdmin"
            to="/logs"
            title="System Logs"
            :aria-current="isActive('/logs') ? 'page' : undefined"
            :class="['nav-link', isActive('/logs') ? 'active' : '']"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              class="w-5 h-5 flex-shrink-0"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="1.8"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"
              />
            </svg>
            System Logs
          </RouterLink>

          <RouterLink
            to="/settings"
            title="Settings"
            :aria-current="isActive('/settings') ? 'page' : undefined"
            :class="['nav-link', isActive('/settings') ? 'active' : '']"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              class="w-5 h-5 flex-shrink-0"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="1.8"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.325.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 0 1 1.37.49l1.296 2.247a1.125 1.125 0 0 1-.26 1.431l-1.003.827c-.293.241-.438.613-.43.992a7.723 7.723 0 0 1 0 .255c-.008.378.137.75.43.991l1.004.827c.424.35.534.955.26 1.43l-1.298 2.247a1.125 1.125 0 0 1-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.47 6.47 0 0 1-.22.128c-.331.183-.581.495-.644.869l-.213 1.281c-.09.543-.56.94-1.11.94h-2.594c-.55 0-1.019-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 0 1-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 0 1-1.369-.49l-1.297-2.247a1.125 1.125 0 0 1 .26-1.431l1.004-.827c.292-.24.437-.613.43-.991a6.932 6.932 0 0 1 0-.255c.007-.38-.138-.751-.43-.992l-1.004-.827a1.125 1.125 0 0 1-.26-1.43l1.297-2.247a1.125 1.125 0 0 1 1.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.086.22-.128.332-.183.582-.495.644-.869l.214-1.28Z"
              />
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z"
              />
            </svg>
            Settings
          </RouterLink>
        </div>
      </nav>
    </aside>

    <!-- ── Main area ── -->
    <div
      class="flex-1 flex flex-col min-w-0 min-h-screen transition-all duration-500 ease-in-out"
      :class="focusMode ? 'ml-0' : sidebarOpen ? 'ml-64' : 'app-with-rail'"
    >
      <header
        v-if="!focusMode"
        class="app-topbar bg-white border-b border-gray-200 flex items-center px-6 gap-4 sticky top-0 z-20 flex-shrink-0 overflow-visible transition-all duration-500 ease-in-out h-16"
      >
        <!-- Hamburger -->
        <button
          ref="sidebarToggle"
          class="app-sidebar-toggle p-1.5 rounded-lg hover:bg-gray-100 transition-colors text-gray-500 flex-shrink-0"
          @click="toggleSidebar"
          :title="sidebarToggleLabel"
          :aria-label="sidebarToggleLabel"
          :aria-expanded="sidebarOpen"
          aria-controls="app-navigation"
        >
          <svg
            v-if="!sidebarOpen"
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="2"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5"
            />
          </svg>
          <svg
            v-else
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="2"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M15.75 19.5 8.25 12l7.5-7.5"
            />
          </svg>
        </button>

        <span class="app-page-indicator">
          <span class="sr-only">Current page:</span>
          {{ pageTitle || 'Current page' }}
        </span>

        <div class="flex-1"></div>

        <!-- Right actions -->
        <div class="flex items-center gap-1">
          <ThemeToggle />

          <div class="w-px h-6 bg-gray-200 mx-2"></div>

          <details class="relative">
            <summary class="flex cursor-pointer list-none items-center gap-2.5 rounded-lg p-1.5 hover:bg-gray-100 [&::-webkit-details-marker]:hidden" aria-label="Open account menu">
              <div class="app-account-avatar w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold flex-shrink-0">
                {{ initials }}
              </div>
              <div class="hidden md:block text-left">
                <div class="text-sm font-semibold text-gray-800 leading-none">{{ displayName }}</div>
                <div class="text-xs text-gray-400 mt-0.5">{{ roleLabel }}</div>
              </div>
              <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="m19.5 8.25-7.5 7.5-7.5-7.5" /></svg>
            </summary>
            <div class="absolute right-0 top-full mt-2 w-52 rounded-xl border border-gray-200 bg-white p-2 shadow-lg">
              <RouterLink to="/settings" class="block rounded-lg px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">Account settings</RouterLink>
              <button type="button" class="mt-1 w-full rounded-lg px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50 disabled:opacity-50" :disabled="logoutPending" @click="handleLogout">
                {{ logoutPending ? "Signing out…" : "Sign out" }}
              </button>
              <p v-if="logoutError" class="px-3 py-2 text-xs text-red-600" role="alert">{{ logoutError }}</p>
            </div>
          </details>
        </div>
      </header>

      <!-- Page content — no padding in focus mode so session fills the screen -->
      <main
        :class="
          focusMode
            ? 'flex-1 bg-bg-main p-6 lg:p-8 flex flex-col'
            : 'flex-1 p-6 lg:p-8 bg-bg-main'
        "
        class="app-main"
      >
        <div
          v-if="subscriptionLocked"
          class="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-5 py-3.5 text-sm text-red-800"
          role="alert"
        >
          <div>
            <p class="font-semibold">
              {{ isOrgAdmin ? "Subscription payment required" : "Organization access paused" }}
            </p>
            <p class="mt-0.5 text-xs text-red-700">
              <template v-if="isOrgAdmin">
                {{ subscriptionReason || "Complete your subscription payment in Billing & Plan to unlock TAGAD for your organization." }}
              </template>
              <template v-else>
                Your organization’s TAGAD subscription is currently paused pending payment. Please contact your Organization Administrator to restore access.
              </template>
            </p>
          </div>
          <RouterLink
            v-if="isOrgAdmin && !isActive('/billing')"
            to="/billing"
            class="btn-primary text-xs"
          >
            Go to Billing &amp; Plan
          </RouterLink>
        </div>

        <div
          v-else-if="inGracePeriod"
          class="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3.5 text-sm text-amber-900"
          role="status"
          aria-live="polite"
        >
          <div>
            <p class="font-semibold">Subscription grace period active</p>
            <p class="mt-0.5 text-xs text-amber-800">
              <template v-if="isOrgAdmin">
                Your monthly plan is past due with {{ graceDaysRemaining }} {{ graceDaysRemaining === 1 ? "day" : "days" }} remaining in your grace period. Renew now to avoid service interruption.
              </template>
              <template v-else>
                Your organization’s subscription is in its grace period ({{ graceDaysRemaining }} {{ graceDaysRemaining === 1 ? "day" : "days" }} left). Please remind your Organization Administrator to renew.
              </template>
            </p>
          </div>
          <RouterLink
            v-if="isOrgAdmin && !isActive('/billing')"
            to="/billing"
            class="btn-secondary text-xs"
          >
            Renew in Billing &amp; Plan
          </RouterLink>
        </div>

        <slot />
      </main>
    </div>
  </div>
</template>
