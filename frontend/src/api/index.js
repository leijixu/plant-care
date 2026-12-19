// 按业务域封装后端接口。页面只调用这里的函数，不直接拼 URL。
// 路径与请求体和后端保持一一对应，后端接口未做任何改动。
import { apiBlob, apiRequest } from './client'

function crud(base) {
  return {
    list: () => apiRequest(base),
    create: (body) => apiRequest(base, { method: 'POST', body }),
    update: (id, body) => apiRequest(`${base}/${id}`, { method: 'PUT', body }),
    remove: (id) => apiRequest(`${base}/${id}`, { method: 'DELETE' }),
  }
}

export const authApi = {
  login: (username, password) =>
    apiRequest('/auth/login', { method: 'POST', body: { username, password } }),
}

export const usersApi = {
  list: (role) => apiRequest(role ? `/users?role=${encodeURIComponent(role)}` : '/users'),
}

export const customersApi = crud('/customers')
export const sitesApi = crud('/sites')
export const plantsApi = crud('/plants')

export const plansApi = {
  ...crud('/plans'),
  apply: (planId, body) => apiRequest(`/plans/${planId}/apply`, { method: 'POST', body }),
}

export const tasksApi = {
  list: () => apiRequest('/tasks'),
  generate: (targetDate) =>
    apiRequest('/tasks/generate', { method: 'POST', body: { target_date: targetDate } }),
  markOverdue: () => apiRequest('/tasks/overdue', { method: 'POST' }),
  dispatch: (taskId, assigneeId) =>
    apiRequest(`/tasks/${taskId}/dispatch`, { method: 'PUT', body: { assignee_id: assigneeId } }),
}

export const workOrdersApi = {
  list: () => apiRequest('/work-orders'),
  create: (body) => apiRequest('/work-orders', { method: 'POST', body }),
  accept: (orderId, result, comment) =>
    apiRequest(`/work-orders/${orderId}/accept`, { method: 'POST', body: { result, comment } }),
  listPhotos: (orderId) => apiRequest(`/work-orders/${orderId}/photos`),
  uploadPhotos: (orderId, files) => {
    const data = new FormData()
    for (const file of files) data.append('photos', file)
    return apiRequest(`/work-orders/${orderId}/photos`, { method: 'POST', body: data })
  },
  photoBlob: (orderId, photoId) => apiBlob(`/work-orders/${orderId}/photos/${photoId}`),
}

export const evidenceApi = {
  verify: (bizType, bizId) => apiRequest(`/evidence/${bizType}/${bizId}/verify`, { method: 'POST' }),
}

export const statisticsApi = {
  summary: () => apiRequest('/statistics/summary'),
}

export const settlementsApi = {
  list: () => apiRequest('/settlements'),
}

export const diseaseKbApi = {
  list: (statusValue) =>
    apiRequest(statusValue ? `/disease-kb?status_value=${encodeURIComponent(statusValue)}` : '/disease-kb'),
  create: (body) => apiRequest('/disease-kb', { method: 'POST', body }),
  update: (id, body) => apiRequest(`/disease-kb/${id}`, { method: 'PUT', body }),
  rebuild: () => apiRequest('/disease-kb/rebuild', { method: 'POST' }),
}

export const diseaseApi = {
  answer: (query, species, topK = 3) =>
    apiRequest('/disease/answer', {
      method: 'POST',
      body: { query, species: species || null, top_k: topK },
    }),
}
