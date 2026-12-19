import { createRouter, createWebHashHistory } from 'vue-router'
import {
  Calendar,
  Collection,
  DataAnalysis,
  Document,
  Finished,
  Location,
  OfficeBuilding,
  Sunny,
} from '@element-plus/icons-vue'
import { homeForRole, useAuthStore } from '../stores/auth'

// 运营端菜单直接由这里的 meta 生成：title 用于菜单和浏览器标题，group 用于分组。
export const adminRoutes = [
  {
    path: 'dashboard',
    component: () => import('../views/admin/Dashboard.vue'),
    meta: { title: '运营概览', icon: DataAnalysis, group: '总览' },
  },
  {
    path: 'customers',
    component: () => import('../views/admin/Customers.vue'),
    meta: { title: '客户', icon: OfficeBuilding, group: '基础档案' },
  },
  {
    path: 'sites',
    component: () => import('../views/admin/Sites.vue'),
    meta: { title: '点位', icon: Location, group: '基础档案' },
  },
  {
    path: 'plants',
    component: () => import('../views/admin/Plants.vue'),
    meta: { title: '植株台账', icon: Sunny, group: '基础档案' },
  },
  {
    path: 'plans',
    component: () => import('../views/admin/Plans.vue'),
    meta: { title: '养护方案', icon: Document, group: '养护作业' },
  },
  {
    path: 'tasks',
    component: () => import('../views/admin/Tasks.vue'),
    meta: { title: '周期任务', icon: Calendar, group: '养护作业' },
  },
  {
    path: 'work-orders',
    component: () => import('../views/admin/WorkOrders.vue'),
    meta: { title: '工单验收', icon: Finished, group: '养护作业' },
  },
  {
    path: 'knowledge',
    component: () => import('../views/admin/Knowledge.vue'),
    meta: { title: '病害知识库', icon: Collection, group: '知识服务' },
  },
]

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/Login.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    meta: { roles: ['admin', 'dispatcher'] },
    children: [{ path: '', redirect: '/admin/dashboard' }, ...adminRoutes],
  },
  {
    path: '/worker',
    component: () => import('../layouts/WorkerLayout.vue'),
    meta: { roles: ['worker'] },
    children: [
      { path: '', redirect: '/worker/tasks' },
      {
        path: 'tasks',
        component: () => import('../views/worker/Tasks.vue'),
        meta: { title: '我的任务', tab: true },
      },
      {
        path: 'submit/:taskId',
        component: () => import('../views/worker/Submit.vue'),
        meta: { title: '作业填报' },
      },
      {
        path: 'ask',
        component: () => import('../views/DiseaseAsk.vue'),
        meta: { title: '病害问答', tab: true },
      },
    ],
  },
  {
    path: '/portal',
    component: () => import('../layouts/PortalLayout.vue'),
    meta: { roles: ['customer'] },
    children: [
      { path: '', redirect: '/portal/home' },
      {
        path: 'home',
        component: () => import('../views/portal/Home.vue'),
        meta: { title: '我的概览' },
      },
      {
        path: 'records',
        component: () => import('../views/portal/Records.vue'),
        meta: { title: '养护记录' },
      },
      {
        path: 'ask',
        component: () => import('../views/DiseaseAsk.vue'),
        meta: { title: '病害问答' },
      },
    ],
  },
  { path: '/', redirect: '/login' },
  { path: '/:pathMatch(.*)*', redirect: '/login' },
]

const router = createRouter({
  // hash 模式：页面路径始终是应用根目录，适配代理前缀，也无需服务器配置路由回退。
  history: createWebHashHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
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

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · 植物养护管理系统` : '植物养护管理系统'
})

export { homeForRole }
export default router
