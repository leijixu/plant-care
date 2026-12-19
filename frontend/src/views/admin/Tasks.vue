<template>
  <div>
    <PageHeader title="周期任务" subtitle="由养护方案按周期生成；可改派、扫描逾期，退回的工单会生成补做任务">
      <el-button :icon="Warning" :loading="marking" @click="markOverdue">扫描逾期</el-button>
      <el-button type="primary" :icon="MagicStick" :loading="generating" @click="generate">生成今日任务</el-button>
    </PageHeader>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-radio-group v-model="statusFilter">
            <el-radio-button value="">全部 {{ list.rows.value.length }}</el-radio-button>
            <el-radio-button v-for="(meta, key) in TASK_STATUS" :key="key" :value="key">
              {{ meta.label }} {{ countByStatus(key) }}
            </el-radio-button>
          </el-radio-group>
        </div>
        <div class="pc-toolbar__right">
          <el-input v-model="list.keyword.value" placeholder="搜索品种 / 作业" :prefix-icon="Search" clearable style="width: 200px" />
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value" :row-class-name="rowClass">
        <el-table-column label="计划日期" width="140">
          <template #default="{ row }">
            <strong>{{ row.plan_date }}</strong>
            <span class="pc-sub">{{ relativeDay(row.plan_date) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="植株 / 作业" min-width="200">
          <template #default="{ row }">
            <span class="op-icon">{{ operationIcon(row.operation) }}</span>
            <strong>{{ row.species || `植株 #${row.plant_id}` }}</strong> · {{ row.operation }}
            <span class="pc-sub">任务 #{{ row.id }} · 植株 #{{ row.plant_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="负责人" width="140">
          <template #default="{ row }">{{ workerMap.get(row.assignee_id)?.username || `#${row.assignee_id}` }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }"><StatusTag kind="task" :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="来源" width="130">
          <template #default="{ row }">
            <el-tag v-if="row.rework_of_task_id" type="danger" effect="plain" size="small">
              补做 ← #{{ row.rework_of_task_id }}
            </el-tag>
            <span v-else class="pc-muted">周期生成</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" align="right">
          <template #default="{ row }">
            <el-button v-if="['pending', 'overdue'].includes(row.status)" link type="primary" @click="openDispatch(row)">
              改派
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有符合条件的任务" :image-size="80" />
        </template>
      </el-table>

      <el-pagination
        v-if="list.filtered.value.length > list.pageSize"
        v-model:current-page="list.page.value"
        :page-size="list.pageSize"
        :total="list.filtered.value.length"
        layout="total, prev, pager, next"
        class="pc-pagination"
      />
    </el-card>

    <el-dialog v-model="dispatchVisible" title="改派任务" width="440px">
      <div v-if="dispatchTask" class="dispatch-summary">
        <span class="op-icon">{{ operationIcon(dispatchTask.operation) }}</span>
        <div>
          <strong>{{ dispatchTask.species }} · {{ dispatchTask.operation }}</strong>
          <span class="pc-sub">
            {{ dispatchTask.plan_date }} · 当前负责人 {{ workerMap.get(dispatchTask.assignee_id)?.username || '-' }}
          </span>
        </div>
      </div>
      <el-form label-position="top">
        <el-form-item label="改派给" required>
          <el-select v-model="dispatchAssignee" placeholder="选择养护人员" style="width: 100%">
            <el-option
              v-for="w in workers"
              :key="w.id"
              :label="w.username"
              :value="w.id"
              :disabled="w.id === dispatchTask?.assignee_id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dispatchVisible = false">取消</el-button>
        <el-button type="primary" :loading="dispatching" @click="dispatch">确认改派</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MagicStick, Refresh, Search, Warning } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import StatusTag from '../../components/StatusTag.vue'
import { tasksApi, usersApi } from '../../api'
import { useList } from '../../composables/useList'
import { TASK_STATUS, operationIcon } from '../../constants/status'
import { byId, relativeDay, todayISO } from '../../utils/format'

const route = useRoute()
const list = useList(
  async () => {
    const rows = await tasksApi.list()
    return rows.sort((a, b) => b.plan_date.localeCompare(a.plan_date) || b.id - a.id)
  },
  { searchText: (row) => `${row.species} ${row.operation}`, pageSize: 15 },
)
const workers = ref([])
const workerMap = computed(() => byId(workers.value))
const statusFilter = ref(typeof route.query.status === 'string' ? route.query.status : '')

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

function rowClass({ row }) {
  return row.status === 'overdue' ? 'is-overdue' : ''
}

async function load() {
  await list.load()
  try {
    workers.value = await usersApi.list('worker')
  } catch (error) {
    ElMessage.error(error.message)
  }
}

const generating = ref(false)
async function generate() {
  generating.value = true
  try {
    const result = await tasksApi.generate(todayISO())
    ElMessage.success(`新生成 ${result.created} 条任务，推进 ${result.advanced} 个方案项`)
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    generating.value = false
  }
}

const marking = ref(false)
async function markOverdue() {
  marking.value = true
  try {
    const result = await tasksApi.markOverdue()
    ElMessage.success(result.marked ? `已标记 ${result.marked} 条逾期任务` : '没有新的逾期任务')
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    marking.value = false
  }
}

const dispatchVisible = ref(false)
const dispatchTask = ref(null)
const dispatchAssignee = ref(null)
const dispatching = ref(false)

function openDispatch(task) {
  dispatchTask.value = task
  dispatchAssignee.value = workers.value.find((w) => w.id !== task.assignee_id)?.id ?? null
  dispatchVisible.value = true
}

async function dispatch() {
  if (!dispatchAssignee.value) {
    ElMessage.warning('请选择养护人员')
    return
  }
  dispatching.value = true
  try {
    await tasksApi.dispatch(dispatchTask.value.id, dispatchAssignee.value)
    ElMessage.success('任务已改派')
    dispatchVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    dispatching.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.op-icon {
  margin-right: 6px;
}

:deep(.is-overdue td.el-table__cell:first-child) {
  box-shadow: inset 3px 0 0 var(--pc-amber);
}

.dispatch-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
  padding: 12px 14px;
  border-radius: var(--pc-radius);
  background: var(--pc-green-50);
}

.dispatch-summary .op-icon {
  font-size: 22px;
}
</style>
