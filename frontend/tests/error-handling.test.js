import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

import { apiRequest } from '../src/api.js'
import { currentUser, login, setSessionExpiredHandler } from '../src/auth.js'
import { captureFatalError, clearFatalError, fatalError } from '../src/errorBoundary.js'

const appSource = await readFile(new URL('../src/App.vue', import.meta.url), 'utf8')
const mainSource = await readFile(new URL('../src/main.js', import.meta.url), 'utf8')
const loginSource = await readFile(new URL('../src/views/LoginView.vue', import.meta.url), 'utf8')

test('apiRequest turns 401 responses into a clear session-expired message, clears auth state, and notifies handler', async () => {
  globalThis.document = { cookie: 'csrftoken=test-csrf' }
  globalThis.fetch = async (url) => {
    if (url.endsWith('/login/')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ id: 7, username: 'teacher.one', role: 'teacher' }),
      }
    }
    return {
      ok: false,
      status: 401,
      headers: { get: () => null },
      json: async () => ({ detail: 'Authentication credentials were not provided.' }),
    }
  }

  await login('teacher.one', 'DemoPassword!19')
  assert.equal(currentUser.value?.username, 'teacher.one')

  let expiredCalls = 0
  setSessionExpiredHandler(() => {
    expiredCalls += 1
  })

  try {
    await assert.rejects(
      apiRequest('/api/auth/dashboard/'),
      (error) => {
        assert.equal(error.status, 401)
        assert.match(error.message, /session has expired/i)
        return true
      },
    )
    assert.equal(currentUser.value, null)
    assert.equal(expiredCalls, 1)
  } finally {
    setSessionExpiredHandler(null)
  }
})

test('errorBoundary captures unexpected runtime errors with a safe user message and resets cleanly', () => {
  const originalConsoleError = console.error
  console.error = () => {}
  try {
    clearFatalError()
    assert.equal(fatalError.value, null)

    captureFatalError(new TypeError('Cannot read properties of undefined (reading secretToken)'), 'render')
    assert.ok(fatalError.value)
    assert.match(fatalError.value.message, /unexpected display error/i)
    assert.doesNotMatch(fatalError.value.message, /secretToken|TypeError/)

    clearFatalError()
    assert.equal(fatalError.value, null)
  } finally {
    console.error = originalConsoleError
  }
})

test('App, main, and LoginView wire the global error fallback and expired-session notice without gradients', () => {
  assert.match(appSource, /onErrorCaptured\(/)
  assert.match(appSource, /fatalError/)
  assert.match(appSource, /role="alert"/)
  assert.match(appSource, /Try again/)
  assert.match(appSource, /Reload page/)
  assert.doesNotMatch(appSource, /linear-gradient|radial-gradient|bg-gradient-/)

  assert.match(mainSource, /setSessionExpiredHandler\(/)
  assert.match(mainSource, /expired: '1'/)
  assert.match(mainSource, /app\.config\.errorHandler/)
  assert.match(mainSource, /clearFatalError\(\)/)

  assert.match(loginSource, /route\.query\.expired === '1'/)
  assert.match(loginSource, /Your session expired/)
})
