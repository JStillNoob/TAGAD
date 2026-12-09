export const GUIDE_SCROLL_DURATION_MS = 400

let activeScrollFrame = null

function findScrollContainer(element) {
  if (typeof window === 'undefined' || !element) return null
  let parent = element.parentElement
  while (parent && parent !== document.body && parent !== document.documentElement) {
    const style = window.getComputedStyle(parent)
    const overflowY = style.overflowY
    if ((overflowY === 'auto' || overflowY === 'scroll') && parent.scrollHeight > parent.clientHeight + 2) {
      return parent
    }
    parent = parent.parentElement
  }
  return window
}

function setScrollTop(container, top) {
  if (container === window) {
    try {
      window.scrollTo({ top, left: window.scrollX || 0, behavior: 'instant' })
    } catch {
      window.scrollTo(window.scrollX || 0, top)
    }
    return
  }
  container.scrollTop = top
}

export function smoothScrollToElement(element, { durationMs = GUIDE_SCROLL_DURATION_MS } = {}) {
  if (!element || typeof window === 'undefined') return Promise.resolve()

  if (activeScrollFrame !== null && typeof cancelAnimationFrame === 'function') {
    cancelAnimationFrame(activeScrollFrame)
    activeScrollFrame = null
  }

  if (durationMs <= 0 || typeof requestAnimationFrame !== 'function') {
    element.scrollIntoView?.({ block: 'center' })
    return Promise.resolve()
  }

  return new Promise((resolve) => {
    // Wait one animation frame so newly rendered sections finish laying out before measuring.
    activeScrollFrame = requestAnimationFrame(() => {
      const container = findScrollContainer(element)
      const rect = element.getBoundingClientRect()

      let startY = 0
      let targetY = 0
      if (container === window) {
        startY = window.scrollY || document.documentElement.scrollTop || 0
        const desiredOffset = Math.max(96, Math.round((window.innerHeight - rect.height) / 2))
        const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight)
        targetY = Math.min(maxScroll, Math.max(0, startY + rect.top - desiredOffset))
      } else {
        const containerRect = container.getBoundingClientRect()
        startY = container.scrollTop
        const desiredOffset = Math.max(56, Math.round((container.clientHeight - rect.height) / 2))
        const maxScroll = Math.max(0, container.scrollHeight - container.clientHeight)
        targetY = Math.min(maxScroll, Math.max(0, startY + (rect.top - containerRect.top) - desiredOffset))
      }

      const distance = targetY - startY
      if (Math.abs(distance) < 4) {
        activeScrollFrame = null
        resolve()
        return
      }

      const startTime = performance.now()
      const step = (now) => {
        const progress = Math.min(1, (now - startTime) / durationMs)
        const eased = progress < 0.5
          ? 4 * progress * progress * progress
          : 1 - Math.pow(-2 * progress + 2, 3) / 2
        setScrollTop(container, startY + distance * eased)
        if (progress < 1) {
          activeScrollFrame = requestAnimationFrame(step)
        } else {
          activeScrollFrame = null
          resolve()
        }
      }
      activeScrollFrame = requestAnimationFrame(step)
    })
  })
}

export function formatTodayClassTiming(row, nowMs = Date.now()) {
  if (!row || row.cancelled) return ''
  if (row.meeting_status === 'live') return 'Session live now'
  if (row.meeting_status === 'preparing') return 'Preparing now'
  if (row.meeting_status === 'ended') return 'Completed'

  const startMs = Date.parse(row.starts_at)
  const endMs = Date.parse(row.ends_at)
  if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || !Number.isFinite(nowMs)) {
    return ''
  }

  if (nowMs >= endMs) return 'Class time ended'

  if (nowMs < startMs) {
    const minutesUntil = Math.max(1, Math.ceil((startMs - nowMs) / 60000))
    if (minutesUntil < 60) return `Starts in ${minutesUntil} min`
    const hours = Math.floor(minutesUntil / 60)
    const mins = minutesUntil % 60
    return mins ? `Starts in ${hours}h ${mins}m` : `Starts in ${hours}h`
  }

  const minutesLeft = Math.max(1, Math.ceil((endMs - nowMs) / 60000))
  if (minutesLeft < 60) return `In progress · ${minutesLeft} min left`
  const hours = Math.floor(minutesLeft / 60)
  const mins = minutesLeft % 60
  return mins ? `In progress · ${hours}h ${mins}m left` : `In progress · ${hours}h left`
}

export function buildSessionSetupGuide({
  hasSubject = false,
  subjectLabel = '',
  scheduleEnabled = false,
  selectedOccurrence = null,
  hasReadyPresentation = false,
  presentationTitle = '',
  readyPresentationCount = 0,
  availableCameraCount = 0,
  selectedCameraCount = 0,
  selectedCamerasAvailable = true,
  subscriptionBlocked = false,
  subscriptionMessage = '',
  canPrepare = false,
} = {}) {
  const occurrenceBlocker = scheduleEnabled && selectedOccurrence?.blocker
    ? selectedOccurrence.blocker.detail
    : ''
  const subjectReady = Boolean(
    hasSubject
    && (!scheduleEnabled || (selectedOccurrence && !selectedOccurrence.cancelled && !selectedOccurrence.blocker)),
  )

  const presentationReady = Boolean(hasReadyPresentation)

  let camerasReady = true
  let camerasNote = 'Ready'
  if (availableCameraCount === 0) {
    camerasReady = !scheduleEnabled
    camerasNote = scheduleEnabled
      ? 'No active cameras in this room'
      : 'No cameras (camera-free mode)'
  } else if (selectedCameraCount === 0) {
    camerasReady = !scheduleEnabled
    camerasNote = scheduleEnabled
      ? 'Select at least 1 camera'
      : 'Camera-free mode selected'
  } else if (!selectedCamerasAvailable) {
    camerasReady = false
    camerasNote = 'Waiting for camera availability'
  } else {
    camerasReady = true
    camerasNote = `${selectedCameraCount} of ${availableCameraCount} available`
  }

  const steps = [
    {
      id: 'subject',
      step: 1,
      label: 'Class & Room',
      done: subjectReady,
      target: scheduleEnabled && !selectedOccurrence ? 'todays-classes' : 'subject',
      note: subjectReady
        ? (subjectLabel || 'Selected')
        : (occurrenceBlocker || (scheduleEnabled ? 'Pick a class above' : 'Select a subject')),
    },
    {
      id: 'presentation',
      step: 2,
      label: 'Presentation',
      done: presentationReady,
      target: readyPresentationCount > 0 ? 'presentation' : 'upload',
      note: presentationReady
        ? (presentationTitle || 'Ready deck selected')
        : (readyPresentationCount > 0 ? 'Select a ready deck' : 'Upload a PDF or PPTX'),
    },
    {
      id: 'cameras',
      step: 3,
      label: 'Cameras',
      done: Boolean(hasSubject && camerasReady),
      target: 'cameras',
      note: !hasSubject ? 'Loads after class' : camerasNote,
    },
  ]

  let nextTarget = 'prepare'
  let blockerMessage = ''

  if (subscriptionBlocked) {
    nextTarget = ''
    blockerMessage = subscriptionMessage || 'Subscription renewal is required before starting a session.'
  } else if (!subjectReady) {
    nextTarget = steps[0].target
    blockerMessage = occurrenceBlocker
      || (scheduleEnabled
        ? 'Select an eligible class from Today’s Classes to continue.'
        : 'Select a subject and classroom to continue.')
  } else if (!presentationReady) {
    nextTarget = steps[1].target
    blockerMessage = readyPresentationCount > 0
      ? 'Select a ready presentation to unlock Prepare Session.'
      : 'Upload a PDF or PPTX presentation first to unlock Prepare Session.'
  } else if (!camerasReady) {
    nextTarget = 'cameras'
    if (scheduleEnabled && selectedCameraCount === 0) {
      blockerMessage = 'Select at least one available camera for this scheduled class.'
    } else if (!selectedCamerasAvailable) {
      blockerMessage = scheduleEnabled
        ? 'Wait until every selected camera shows Available.'
        : 'Wait for selected cameras to show Available, or switch to camera-free mode.'
    } else {
      blockerMessage = 'This classroom needs an active camera before preparing a scheduled class.'
    }
  } else if (canPrepare) {
    nextTarget = 'prepare'
    blockerMessage = 'All required details are ready. Click Prepare Session to continue.'
  }

  return {
    steps,
    readyCount: steps.filter((step) => step.done).length,
    totalSteps: steps.length,
    nextTarget,
    blockerMessage,
    allStepsReady: steps.every((step) => step.done),
  }
}

export function formatSessionDuration(minutes) {
  if (minutes === null || minutes === undefined) return ''
  const value = Number(minutes)
  if (!Number.isFinite(value) || value < 0) return ''
  if (value < 1) return '< 1 min'
  if (value < 60) return `${Math.round(value)} min`
  const hours = Math.floor(value / 60)
  const mins = Math.round(value % 60)
  return mins ? `${hours}h ${mins}m` : `${hours}h`
}

export function formatSessionCameras(cameras) {
  const count = Array.isArray(cameras) ? cameras.length : 0
  if (count === 0) return 'Camera-free'
  return count === 1 ? '1 camera' : `${count} cameras`
}

export function engagementBadgeMeta(averageEngagement, status = 'completed') {
  if (status !== 'completed' && (averageEngagement === null || averageEngagement === undefined)) {
    return null
  }
  if (averageEngagement === null || averageEngagement === undefined) {
    return { label: 'No data', tone: 'muted' }
  }
  const value = Number(averageEngagement)
  if (!Number.isFinite(value)) return { label: 'No data', tone: 'muted' }
  const label = `${value}% engaged`
  if (value >= 60) return { label, tone: 'high' }
  if (value >= 35) return { label, tone: 'mid' }
  return { label, tone: 'low' }
}
