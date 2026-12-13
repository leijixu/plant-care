import { defineStore } from 'pinia'
import { apiRequest } from '../api/client'

function readUser() {
  try {
    return JSON.parse(localStorage.getItem('plant_user') || 'null')
  } catch {
    return null
  }
}

export function homeForRole(role) {
  if (role === 'worker') return '/worker/tasks'
  if (role === 'customer') return '/portal/home'
  return '/admin/dashboard'
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('plant_token') || '',
    user: readUser(),
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token && state.user),
    homePath: (state) => homeForRole(state.user?.role),
  },
  actions: {
    async login(username, password) {
      const data = await apiRequest('/auth/login', {
        method: 'POST',
        body: { username, password },
      })
      this.token = data.access_token
      this.user = data.user
      localStorage.setItem('plant_token', data.access_token)
      localStorage.setItem('plant_user', JSON.stringify(data.user))
      return data.user
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('plant_token')
      localStorage.removeItem('plant_user')
    },
  },
})
