<template>
  <div>
    <PageHeader title="工单验收" subtitle="查看现场填报与照片后验收；退回会自动生成补做任务" />

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-radio-group v-model="statusFilter">
            <el-radio-button v-for="(meta, key) in ORDER_STATUS" :key="key" :value="key">
              {{ meta.label }} {{ countByStatus(key) }}
            </el-radio-button>
            <el-radio-button value="">全部 {{ list.rows.value.length }}</el-radio-button>
          </el-radio-group>
        </div>
        <div class="pc-toolbar__right">
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value" @row-click="openDetail">
        <el-table-column label="工单" width="110">
          <template #default="{ row }">
            <strong>#{{ row.id }}</strong>
            <span class="pc-sub">任务 #{{ row.task_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="作业内容" min-width="200">
          <template #default="{ row }">
            {{ operationIcon(row.operation) }} <strong>{{ taskMap.get(row.task_id)?.species || '' }}</strong>
            {{ row.operation }} · {{ row.dosage }}
            <span class="pc-sub ellipsis">{{ row.remark || '无备注' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="养护人员" width="130">
          <template #default="{ row }">{{ workerMap.get(row.worker_id)?.username || `#${row.worker_id}` }}</template>
        </el-table-column>
        <el-table-column label="作业时间" width="160">
          <template #default="{ row }">{{ formatDateTime(row.work_time) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><StatusTag kind="order" :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="操作" width="110" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="openDetail(row)">
              {{ row.status === 'submitted' ? '去验收' : '查看' }}
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty :description="statusFilter === 'submitted' ? '没有待验收的工单 🎉' : '暂无工单'" :image-size="80" />
        </template>
      </el-table>

      <el-pagination
        v-if="list.filtered.value.length > list.pageSize"
        v-model:current-page="list.page.value"
        :page-size="list.pageSize"
        :total="list.filtered.value.length"
        layout="prev, pager, next"
        class="pc-pagination"
      />
    </el-card>

    <el-drawer v-model="detailVisible" :title="current ? `工单 #${current.id}` : ''" size="min(520px, 100%)">
      <template v-if="current">
        <div class="detail-status">
          <StatusTag kind="order" :value="current.status" />
          <span class="pc-muted">{{ formatDateTime(current.work_time) }}</span>
        </div>

        <el-descriptions :column="1" border class="detail-desc">
          <el-descriptions-item label="植株">
            {{ taskMap.get(current.task_id)?.species || '-' }}（任务 #{{ current.task_id }}）
          </el-descriptions-item>
          <el-descriptions-item label="作业">{{ operationIcon(current.operation) }} {{ current.operation }}</el-descriptions-item>
          <el-descriptions-item label="用量">{{ current.dosage }}</el-descriptions-item>
          <el-descriptions-item label="养护人员">{{ workerMap.get(current.worker_id)?.username || '-' }}</el-descriptions-item>
          <el-descriptions-item label="关联病害">{{ current.disease_id ? `知识库 #${current.disease_id}` : '无' }}</el-descriptions-item>
          <el-descriptions-item label="备注">{{ current.remark || '—' }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="detail-title">现场照片</h4>
        <OrderPhotos :order-id="current.id" />

        <template v-if="current.status === 'submitted'">
          <h4 class="detail-title">验收意见</h4>
          <el-input v-model="comment" type="textarea" :rows="3" placeholder="通过可不填；退回请写明需要整改的内容" />
        </template>
      </template>

      <template v-if="current?.status === 'submitted'" #footer>
        <el-button type="danger" plain :loading="accepting === 'rejected'" @click="accept('rejected')">退回补做</el-button>
        <el-button type="primary" :loading="accepting === 'passed'" @click="accept('passed')">验收通过</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import OrderPhotos from '../../components/OrderPhotos.vue'
import PageHeader from '../../components/PageHeader.vue'
import StatusTag from '../../components/StatusTag.vue'
import { tasksApi, usersApi, workOrdersApi } from '../../api'
import { useList } from '../../composables/useList'
import { ORDER_STATUS, operationIcon } from '../../constants/status'
import { byId, formatDateTime } from '../../utils/format'

const list = useList(async () => (await workOrdersApi.list()).sort((a, b) => b.id - a.id))
const tasks = ref([])
const workers = ref([])
const taskMap = computed(() => byId(tasks.value))
const workerMap = computed(() => byId(workers.value))
const statusFilter = ref('submitted')

watch(
  statusFilter,
  (status) => {
    list.filter.value = status ? (row) => row.status === status : null
  },
  { immediate: true },
)

function countByStatus(status) {
  return list.rows.value.filter((row) => row.status === status).length
}

async function load() {
  await list.load()
  try {
    ;[tasks.value, workers.value] = await Promise.all([tasksApi.list(), usersApi.list('worker')])
  } catch (error) {
    ElMessage.error(error.message)
  }
}

const detailVisible = ref(false)
const current = ref(null)
const comment = ref('')
const accepting = ref('')

function openDetail(row) {
  current.value = row
  comment.value = ''
  detailVisible.value = true
}

async function accept(result) {
  const text = comment.value.trim() || (result === 'passed' ? '验收通过' : '退回整改')
  accepting.value = result
  try {
    await workOrdersApi.accept(current.value.id, result, text)
    ElMessage.success(result === 'passed' ? '已通过验收' : '已退回，并生成了补做任务')
    detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    accepting.value = ''
  }
}

onMounted(load)
</script>

<style scoped>
:deep(.el-table__row) {
  cursor: pointer;
}

.ellipsis {
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.detail-desc :deep(.el-descriptions__label) {
  width: 96px;
}

.detail-title {
  margin: 22px 0 10px;
  font-size: 14px;
  font-weight: 600;
}
</style>
