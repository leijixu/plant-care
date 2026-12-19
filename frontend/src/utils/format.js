// 注意：不要用 new Date().toISOString().slice(0, 10) 取“今天”，
// 那是 UTC 日期，在东八区凌晨 0–8 点会得到前一天。
export function todayISO() {
  return toLocalISODate(new Date())
}

export function toLocalISODate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function formatDateTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  return `${toLocalISODate(date)} ${hh}:${mm}`
}

export function relativeDay(isoDate) {
  if (!isoDate) return ''
  const today = new Date(`${todayISO()}T00:00:00`)
  const target = new Date(`${isoDate}T00:00:00`)
  const diff = Math.round((target - today) / 86400000)
  if (diff === 0) return '今天'
  if (diff === 1) return '明天'
  if (diff === -1) return '昨天'
  if (diff < 0) return `${-diff} 天前`
  return `${diff} 天后`
}

export function greeting() {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
}

export function formatMoney(value) {
  const num = Number(value)
  if (Number.isNaN(num)) return '-'
  return `¥${num.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function byId(list) {
  return new Map((list || []).map((item) => [item.id, item]))
}
