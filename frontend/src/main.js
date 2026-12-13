import { createApp } from 'vue'
import { router } from './router'
import App from './App.vue'
import './assets/main.css'
import { setSessionExpiredHandler } from './auth'
import { captureFatalError, clearFatalError } from './errorBoundary'
import { initializeTheme } from './theme'

initializeTheme()

let redirectingExpired = false
setSessionExpiredHandler(() => {
  const current = router.currentRoute.value
  if (redirectingExpired || current?.meta?.public) return
  redirectingExpired = true
  const redirect = current?.fullPath && current.fullPath !== '/' && current.fullPath !== '/login' ? current.fullPath : undefined
  router.replace({
    path: '/login',
    query: redirect ? { expired: '1', redirect } : { expired: '1' },
  }).finally(() => {
    redirectingExpired = false
  })
})

router.afterEach(() => {
  clearFatalError()
})

const app = createApp(App)
app.config.errorHandler = (error, _instance, info) => {
  captureFatalError(error, info)
}
app.use(router).mount('#app')
