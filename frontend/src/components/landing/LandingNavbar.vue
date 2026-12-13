<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import ThemeToggle from '../ThemeToggle.vue'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false,
  },
})

const navItems = [
  { label: 'How It Works', href: '#workflow' },
  { label: 'What It Notices', href: '#states' },
  { label: 'Student Privacy', href: '#architecture' },
  { label: 'Get TAGAD', href: '#get-tagad' },
  { label: 'Questions', href: '#faq' },
]

const menuOpen = ref(false)
const triggerRef = ref(null)

function toggleMenu() {
  menuOpen.value = !menuOpen.value
}

async function closeMenu({ restoreFocus = false } = {}) {
  if (!menuOpen.value) return
  menuOpen.value = false
  if (restoreFocus) {
    await nextTick()
    triggerRef.value?.focus()
  }
}

function handleKeydown(event) {
  if (event.key === 'Escape' && menuOpen.value) {
    closeMenu({ restoreFocus: true })
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <header class="lp-header">
    <div class="lp-container lp-nav-inner">
      <a href="#top" class="lp-brand" @click="closeMenu()">
        <img src="/tagad_logo.svg" width="36" height="36" alt="TAGAD logo">
        <span class="lp-brand-name">TAGAD</span>
      </a>

      <nav class="lp-nav-links" aria-label="Primary navigation">
        <a
          v-for="item in navItems"
          :key="item.href"
          :href="item.href"
          class="lp-nav-link"
        >
          <span class="lp-roll">
            <span class="lp-roll-primary">{{ item.label }}</span>
            <span class="lp-roll-clone" aria-hidden="true">{{ item.label }}</span>
          </span>
        </a>
      </nav>

      <div class="lp-nav-actions">
        <div class="lp-theme-wrap">
          <ThemeToggle />
        </div>

        <template v-if="isAuthenticated">
          <RouterLink to="/dashboard" class="lp-btn lp-btn-primary">
            <span class="lp-roll">
              <span class="lp-roll-primary">Open Dashboard</span>
              <span class="lp-roll-clone" aria-hidden="true">Open Dashboard</span>
            </span>
          </RouterLink>
        </template>
        <template v-else>
          <RouterLink to="/login" class="lp-btn lp-btn-secondary">
            <span class="lp-roll">
              <span class="lp-roll-primary">Sign In</span>
              <span class="lp-roll-clone" aria-hidden="true">Sign In</span>
            </span>
          </RouterLink>
          <RouterLink to="/register" class="lp-btn lp-btn-primary">
            <span class="lp-roll">
              <span class="lp-roll-primary">Register Account</span>
              <span class="lp-roll-clone" aria-hidden="true">Register Account</span>
            </span>
          </RouterLink>
        </template>

        <button
          ref="triggerRef"
          type="button"
          class="lp-mobile-trigger"
          :aria-expanded="String(menuOpen)"
          aria-controls="landing-mobile-drawer"
          @click="toggleMenu"
        >
          <span>{{ menuOpen ? 'Close' : 'Menu' }}</span>
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            aria-hidden="true"
          >
            <path v-if="menuOpen" d="M6 6l12 12M18 6L6 18" />
            <path v-else d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>
      </div>
    </div>

    <div
      v-if="menuOpen"
      id="landing-mobile-drawer"
      class="lp-mobile-drawer"
      role="region"
      aria-label="Mobile navigation"
    >
      <nav class="lp-mobile-drawer-links" aria-label="Mobile sections">
        <a
          v-for="item in navItems"
          :key="item.href"
          :href="item.href"
          @click="closeMenu()"
        >
          {{ item.label }}
        </a>
      </nav>
      <div class="lp-mobile-drawer-actions">
        <RouterLink
          v-if="isAuthenticated"
          to="/dashboard"
          class="lp-btn lp-btn-primary"
          @click="closeMenu()"
        >
          Open Dashboard
        </RouterLink>
        <template v-else>
          <RouterLink to="/login" class="lp-btn lp-btn-secondary" @click="closeMenu()">
            Sign In
          </RouterLink>
          <RouterLink to="/register" class="lp-btn lp-btn-primary" @click="closeMenu()">
            Register Account
          </RouterLink>
        </template>
      </div>
    </div>
  </header>
</template>
