import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { currentUser, fetchTurnstileSiteKey, login, logout } from '../src/auth.js'

test('login establishes frontend user state and logout clears it', async () => {
  globalThis.document = { cookie: 'csrftoken=smoke-token' }
  const requests = []
  globalThis.fetch = async (url, options = {}) => {
    requests.push({ url, options })
    if (url.endsWith('/login/')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ id: 1, username: 'demo.teacher', role: 'teacher' }),
      }
    }
    return { ok: true, status: 204, json: async () => null }
  }

  await login('demo.teacher', 'DemoPassword!19')
  assert.equal(currentUser.value?.username, 'demo.teacher')
  assert.equal(requests[0].url, '/api/auth/login/')
  assert.equal(requests[0].options.method, 'POST')
  assert.equal(JSON.parse(requests[0].options.body).turnstile_token, undefined)

  await logout()
  assert.equal(currentUser.value, null)
  assert.equal(requests[1].url, '/api/auth/logout/')
  assert.equal(requests[1].options.method, 'POST')
})

test('login forwards turnstile_token when supplied and fetches site key from csrf endpoint', async () => {
  globalThis.document = { cookie: 'csrftoken=smoke-token' }
  const requests = []
  globalThis.fetch = async (url, options = {}) => {
    requests.push({ url, options })
    if (url.endsWith('/csrf/')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ detail: 'CSRF cookie set.', turnstile_site_key: '0x4AAAAAA_demo' }),
      }
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({ id: 2, username: 'demo.admin', role: 'org_admin' }),
    }
  }

  const key = await fetchTurnstileSiteKey({ force: true })
  assert.equal(key, '0x4AAAAAA_demo')

  await login('demo.admin', 'DemoPassword!19', 'cf-token-123')
  assert.equal(JSON.parse(requests[1].options.body).turnstile_token, 'cf-token-123')
})

test('auth views mount TurnstileWidget cleanly', () => {
  for (const view of ['LoginView.vue', 'RegisterView.vue', 'ForgotPasswordView.vue']) {
    const source = readFileSync(resolve('src/views', view), 'utf8')
    assert.match(source, /TurnstileWidget/)
    assert.match(source, /turnstileRef\.value\?\.reset\(\)/)
  }
})
