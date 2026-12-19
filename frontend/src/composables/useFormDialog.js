import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

/**
 * 新增 / 编辑共用一个弹窗的通用逻辑。
 *
 * @param {() => object} defaults 返回表单默认值（每次打开都会重新取，避免日期等值过期）
 */
export function useFormDialog(defaults) {
  const visible = ref(false)
  const saving = ref(false)
  const editingId = ref(null)
  const form = reactive(defaults())

  function openCreate(overrides = {}) {
    editingId.value = null
    Object.assign(form, defaults(), overrides)
    visible.value = true
  }

  function openEdit(row, pick = (r) => r) {
    editingId.value = row.id
    const values = pick(row)
    const base = defaults()
    for (const key of Object.keys(base)) {
      form[key] = values[key] ?? base[key]
    }
    visible.value = true
  }

  /**
   * @param {() => Promise<void>} action 实际提交
   * @param {string} successText
   */
  async function submit(action, successText) {
    saving.value = true
    try {
      await action()
      ElMessage.success(successText)
      visible.value = false
      return true
    } catch (error) {
      ElMessage.error(error.message)
      return false
    } finally {
      saving.value = false
    }
  }

  return { visible, saving, editingId, form, openCreate, openEdit, submit }
}

/** 删除前确认；用户取消时静默返回 false。 */
export async function confirmAndRun(message, action, successText) {
  try {
    await ElMessageBox.confirm(message, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return false
  }
  try {
    await action()
    ElMessage.success(successText)
    return true
  } catch (error) {
    ElMessage.error(error.message)
    return false
  }
}
