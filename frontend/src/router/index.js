import { createRouter, createWebHistory } from 'vue-router'
import { fetchCurrentUser } from '../auth'

const LandingView = () => import('../views/LandingView.vue')
const LoginView = () => import('../views/LoginView.vue')
const RegisterView = () => import('../views/RegisterView.vue')
const DashboardView = () => import('../views/DashboardView.vue')
const SessionView = () => import('../views/SessionView.vue')
const AnalyticsView = () => import('../views/AnalyticsView.vue')
const ClassesView = () => import('../views/StudentsView.vue')
const ReportsView = () => import('../views/ReportsView.vue')
const SystemLogsView = () => import('../views/SystemLogsView.vue')
const SettingsView = () => import('../views/SettingsView.vue')
const UserManagementView = () => import('../views/UserManagementView.vue')
const OrganizationsView = () => import('../views/OrganizationsView.vue')
const OrgBillingView = () => import('../views/OrgBillingView.vue')
const PlatformBillingView = () => import('../views/PlatformBillingView.vue')
const ForgotPasswordView = () => import('../views/ForgotPasswordView.vue')
const ResetPasswordView = () => import('../views/ResetPasswordView.vue')
const PrivacyPolicyView = () => import('../views/PrivacyPolicyView.vue')
const TermsView = () => import('../views/TermsView.vue')
const NotFoundView = () => import('../views/NotFoundView.vue')

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/',           component: LandingView, meta: { public: true, allowAuthenticated: true } },
    { path: '/login',      component: LoginView, meta: { public: true } },
    { path: '/register',   component: RegisterView, meta: { public: true } },
    { path: '/forgot-password', component: ForgotPasswordView, meta: { public: true } },
    { path: '/reset-password/:uid/:token', component: ResetPasswordView, meta: { public: true, allowAuthenticated: true } },
    { path: '/privacy', component: PrivacyPolicyView, meta: { public: true, allowAuthenticated: true } },
    { path: '/terms', component: TermsView, meta: { public: true, allowAuthenticated: true } },
    { path: '/dashboard',  component: DashboardView },
    { path: '/session',    component: SessionView, meta: { roles: ['org_admin', 'teacher'] } },
    { path: '/analytics',  component: AnalyticsView, meta: { roles: ['org_admin', 'teacher'] } },
    { path: '/classes',    component: ClassesView, meta: { roles: ['org_admin', 'it_admin', 'teacher'] } },
    { path: '/students',   redirect: '/classes' },
    { path: '/reports',    component: ReportsView, meta: { roles: ['org_admin', 'teacher'] } },
    { path: '/logs',       component: SystemLogsView, meta: { roles: ['org_admin', 'it_admin', 'teacher'] } },
    { path: '/settings',   component: SettingsView },
    {
      path: '/users',
      component: UserManagementView,
      meta: { roles: ['system_admin', 'org_admin'] },
    },
    {
      path: '/organizations',
      component: OrganizationsView,
      meta: { roles: ['system_admin'] },
    },
    {
      path: '/plans',
      component: PlatformBillingView,
      meta: { roles: ['system_admin'] },
    },
    {
      path: '/billing',
      component: OrgBillingView,
      meta: { roles: ['org_admin'] },
    },
    { path: '/:pathMatch(.*)*', component: NotFoundView, meta: { public: true, allowAuthenticated: true } },
  ],
})

function safeRedirect(value) {
  return typeof value === 'string'
    && value.startsWith('/')
    && !value.startsWith('//')
    ? value
    : '/dashboard'
}

function subscriptionLockRedirect(user, to) {
  if (!user?.subscription_locked) return null
  if (user.role === 'system_admin') return null
  if (to.meta.allowAuthenticated) return null
  if (user.role === 'org_admin') {
    if (['/billing', '/settings'].includes(to.path)) return null
    return { path: '/billing' }
  }
  if (to.path === '/settings') return null
  return { path: '/settings' }
}

router.beforeEach(async (to) => {
  let user
  try {
    user = await fetchCurrentUser()
  } catch {
    if (to.meta.public) return true
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  if (to.meta.public) {
    if (user && !to.meta.allowAuthenticated) {
      if (user.subscription_locked && user.role !== 'system_admin') {
        return { path: user.role === 'org_admin' ? '/billing' : '/settings' }
      }
      return safeRedirect(to.query.redirect)
    }
    return true
  }

  if (!user) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  const lockRedirect = subscriptionLockRedirect(user, to)
  if (lockRedirect) {
    return lockRedirect
  }

  if (to.meta.roles && !to.meta.roles.includes(user.role)) {
    return { path: '/dashboard' }
  }

  return true
})
