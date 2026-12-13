import { onBeforeUnmount, onMounted } from 'vue'

export function splitDisplayWords(text) {
  return String(text || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
}

export function prefersReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return true
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function useLandingReveal(rootRef) {
  let observer = null

  onMounted(() => {
    const root = rootRef.value
    if (!root) return

    const targets = Array.from(root.querySelectorAll('[data-reveal]'))
    if (!targets.length) return

    if (prefersReducedMotion() || typeof IntersectionObserver === 'undefined') {
      targets.forEach((node) => node.classList.add('is-visible'))
      return
    }

    observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible')
            observer.unobserve(entry.target)
          }
        }
      },
      {
        rootMargin: '0px 0px -10% 0px',
        threshold: 0.12,
      },
    )

    targets.forEach((node) => {
      const rect = node.getBoundingClientRect()
      if (rect.top < window.innerHeight * 0.92) {
        node.classList.add('is-visible')
      } else {
        observer.observe(node)
      }
    })
  })

  onBeforeUnmount(() => {
    if (observer) {
      observer.disconnect()
      observer = null
    }
  })
}

export function useScrollScrub(targetRef, cssVar = '--cta-progress') {
  let rafId = 0

  const updateProgress = () => {
    rafId = 0
    const el = targetRef.value
    if (!el) return

    if (prefersReducedMotion()) {
      el.style.setProperty(cssVar, '1')
      return
    }

    const rect = el.getBoundingClientRect()
    const viewportHeight = window.innerHeight || 800
    const start = viewportHeight * 0.96
    const end = viewportHeight * 0.28
    const raw = (start - rect.top) / Math.max(1, start - end)
    const clamped = Math.min(1, Math.max(0, raw))
    el.style.setProperty(cssVar, clamped.toFixed(4))
  }

  const onScroll = () => {
    if (!rafId) {
      rafId = window.requestAnimationFrame(updateProgress)
    }
  }

  onMounted(() => {
    if (typeof window === 'undefined') return
    updateProgress()
    if (!prefersReducedMotion()) {
      window.addEventListener('scroll', onScroll, { passive: true })
      window.addEventListener('resize', onScroll, { passive: true })
    }
  })

  onBeforeUnmount(() => {
    if (typeof window === 'undefined') return
    window.removeEventListener('scroll', onScroll)
    window.removeEventListener('resize', onScroll)
    if (rafId) {
      window.cancelAnimationFrame(rafId)
      rafId = 0
    }
  })
}
