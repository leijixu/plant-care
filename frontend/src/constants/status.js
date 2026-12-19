// 后端状态码 → 中文文案与标签颜色。后端字段不变，只在展示层翻译。
// type 对应 Element Plus el-tag 的 type；vant 对应 van-tag 的 type。

export const TASK_STATUS = {
  pending: { label: '待执行', type: 'info', vant: 'primary' },
  overdue: { label: '已逾期', type: 'warning', vant: 'warning' },
  submitted: { label: '待验收', type: 'primary', vant: 'primary' },
  completed: { label: '已完成', type: 'success', vant: 'success' },
  rejected: { label: '已退回', type: 'danger', vant: 'danger' },
}

export const ORDER_STATUS = {
  submitted: { label: '待验收', type: 'warning', vant: 'warning' },
  passed: { label: '已通过', type: 'success', vant: 'success' },
  rejected: { label: '已退回', type: 'danger', vant: 'danger' },
}

export const PLANT_STATUS = {
  alive: { label: '存活', type: 'success', vant: 'success' },
  dead: { label: '死亡', type: 'danger', vant: 'danger' },
  removed: { label: '已移除', type: 'info', vant: 'default' },
}

export const KB_STATUS = {
  enabled: { label: '启用', type: 'success', vant: 'success' },
  disabled: { label: '停用', type: 'info', vant: 'default' },
}

export const SETTLEMENT_STATUS = {
  draft: { label: '草稿', type: 'info', vant: 'default' },
  confirmed: { label: '已确认', type: 'success', vant: 'success' },
}

export const EVIDENCE_STATUS = {
  confirmed: { label: '已确认', type: 'success' },
  pending: { label: '待确认', type: 'warning' },
  failed: { label: '写入失败待重试', type: 'danger' },
  manual: { label: '需人工处理', type: 'danger' },
}

export const STATUS_MAPS = {
  task: TASK_STATUS,
  order: ORDER_STATUS,
  plant: PLANT_STATUS,
  kb: KB_STATUS,
  settlement: SETTLEMENT_STATUS,
  evidence: EVIDENCE_STATUS,
}

export function statusMeta(kind, value) {
  return STATUS_MAPS[kind]?.[value] || { label: value ?? '-', type: 'info', vant: 'default' }
}

export const ROLE_LABELS = {
  admin: '管理员',
  dispatcher: '调度员',
  worker: '养护人员',
  customer: '客户',
}

export const OPERATIONS = [
  { value: '浇水', icon: '💧' },
  { value: '施肥', icon: '🌱' },
  { value: '修剪', icon: '✂️' },
  { value: '除虫', icon: '🐛' },
]

export function operationIcon(operation) {
  return OPERATIONS.find((item) => item.value === operation)?.icon || '🌿'
}

export const RETRIEVAL_MODE_LABELS = {
  hybrid: '双路召回（向量 + BM25）',
  vector_only: '仅向量召回',
  bm25_only: '仅 BM25 召回',
  none: '无命中',
}
