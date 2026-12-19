import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

/**
 * 列表页通用逻辑：加载、关键字搜索、自定义筛选、前端分页。
 *
 * @param {() => Promise<any[]>} fetcher 拉取数据
 * @param {object} options
 * @param {(row: any) => string} [options.searchText] 返回参与关键字匹配的文本
 * @param {number} [options.pageSize]
 */
export function useList(fetcher, { searchText, pageSize = 10 } = {}) {
  const rows = ref([])
  const loading = ref(false)
  const keyword = ref('')
  const filter = ref(null)
  const page = ref(1)

  const filtered = computed(() => {
    const kw = keyword.value.trim().toLowerCase()
    return rows.value.filter((row) => {
      if (filter.value && !filter.value(row)) return false
      if (!kw || !searchText) return true
      return searchText(row).toLowerCase().includes(kw)
    })
  })

  const paged = computed(() =>
    filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize),
  )

  watch([keyword, filter], () => {
    page.value = 1
  })

  async function load() {
    loading.value = true
    try {
      rows.value = await fetcher()
    } catch (error) {
      ElMessage.error(error.message)
    } finally {
      loading.value = false
    }
  }

  return { rows, loading, keyword, filter, page, pageSize, filtered, paged, load }
}
