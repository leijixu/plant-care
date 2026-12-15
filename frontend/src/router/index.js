import { createRouter, createWebHistory } from 'vue-router'
import { homeForRole, useAuthStore } from '../stores/auth'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/Login.vue'),
    meta: { public: true },
  },
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    meta: { roles: ['admin', 'dispatcher'] },
    children: [
      { path: '', redirect: '/admin/dashboard' },
      { path: 'dashboard', component: () => import('../views/admin/Dashboard.vue') },
      { path: 'customers', component: () => import('../views/admin/Customers.vue') },
      { path: 'sites', component: () => import('../views/admin/Sites.vue') },
      { path: 'plants', component: () => import('../views/admin/Plants.vue') },
      { path: 'plans', component: () => import('../views/admin/Plans.vue') },
      { path: 'tasks', component: () => import('../views/admin/Tasks.vue') },
      { path: 'work-orders', component: () => import('../views/admin/WorkOrders.vue') },
      { path: 'knowledge', component: () => import('../views/admin/Knowledge.vue') },
    ],
  },
  {
    path: '/worker',
    component: () => import('../layouts/WorkerLayout.vue'),
    meta: { roles: ['worker'] },
    children: [
      { path: '', redirect: '/worker/tasks' },
      { path: 'tasks', component: () => import('../views/worker/Tasks.vue') },
      { path: 'submit/:taskId', component: () => import('../views/worker/Submit.vue') },
      { path: 'ask', component: () => import('../views/DiseaseAsk.vue') },
    ],
  },
  {
    path: '/portal',
    component: () => import('../layouts/PortalLayout.vue'),
    meta: { roles: ['customer'] },
    children: [
      { path: '', redirect: '/portal/home' },
      { path: 'home', component: () => import('../views/portal/Home.vue') },
      { path: 'records', component: () => import('../views/portal/Records.vue') },
      { path: 'ask', component: () => import('../views/DiseaseAsk.vue') },
    ],
  },
  { path: '/', redirect: '/login' },
  { path: '/:pathMatch(.*)*', redirect: '/login' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.public) {
    if (auth.isAuthenticated) return auth.homePath
    return true
  }
  if (!auth.isAuthenticated) return { path: '/login', query: { redirect: to.fullPath } }
  const roles = to.matched.flatMap((record) => record.meta.roles || [])
  if (roles.length && !roles.includes(auth.user.role)) return auth.homePath
  return true
})

export { homeForRole }
export default router
