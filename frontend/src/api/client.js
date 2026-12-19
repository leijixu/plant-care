// 相对于页面所在目录解析：根路径部署时是 /api，代理前缀下是 /proxy/4173/api。
// 路由使用 hash 模式，所以页面路径始终是应用根目录。
const API_BASE = new URL('api', window.location.href.split('#')[0]).pathname.replace(/\/$/, '')

export async function apiRequest(path, options = {}) {
  const token = localStorage.getItem('plant_token')
  const headers = new Headers(options.headers || {})
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let body = options.body
  if (body && !(body instanceof FormData) && typeof body !== 'string') {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(body)
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    body,
    headers,
  })

  if (response.status === 401 && token) {
    // 登录态过期：清掉本地凭证并回到登录页，避免每个页面都弹一次错误。
    localStorage.removeItem('plant_token')
    localStorage.removeItem('plant_user')
    const current = window.location.hash.slice(1) || '/'
    window.location.hash = `#/login?redirect=${encodeURIComponent(current)}&expired=1`
    window.location.reload()
    throw new Error('登录已过期，请重新登录')
  }

  if (!response.ok) {
    let message = `请求失败（${response.status}）`
    try {
      const data = await response.json()
      if (typeof data.detail === 'string') message = data.detail
      else if (Array.isArray(data.detail)) message = data.detail[0]?.msg || message
    } catch {
      // keep default message
    }
    throw new Error(message)
  }

  if (response.status === 204) return null
  const text = await response.text()
  if (!text) return null
  return JSON.parse(text)
}

export async function apiBlob(path) {
  const token = localStorage.getItem('plant_token')
  const response = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!response.ok) throw new Error(`文件下载失败（${response.status}）`)
  return response.blob()
}
