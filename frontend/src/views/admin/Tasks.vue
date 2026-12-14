<template>
  <div>
    <h1 class="page-title">周期任务</h1>
    <p class="page-subtitle">任务状态、逾期、补做来源和改派</p>
    <div class="toolbar">
      <el-button type="primary" @click="generate">生成今日任务</el-button>
      <el-button type="warning" plain @click="markOverdue">扫描逾期</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 条任务</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="plant_id" label="植株" width="70" />
        <el-table-column prop="plan_date" label="计划日期" width="110" />
        <el-table-column prop="assignee_id" label="负责人" width="90" />
        <el-table-column prop="operation" label="作业" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'completed' ? 'success' : row.status === 'overdue' ? 'warning' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="rework_of_task_id" label="补做来源" width="100" />
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button
              v-if="['pending', 'overdue'].includes(row.status)"
              size="small"
              @click="openDispatch(row)"
            >
              改派
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dispatchVisible" title="改派任务" width="420px">
      <el-form label-position="top">
        <el-form-item label="任务">
          <el-input :model-value="`#${dispatchTask?.id} · ${dispatchTask?.operation}`" disabled />
        </el-form-item>
        <el-form-item label="新养护人员">
          <el-select v-model="dispatchAssignee" placeholder="选择养护人员" style="width: 100%">
            <el-option v-for="worker in workers" :key="worker.id" :label="`${worker.username}（#${worker.id}）`" :value="worker.id" />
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
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest } from '../../api/client'

const rows = ref([])
const workers = ref([])
const dispatchVisible = ref(false)
const dispatchTask = ref(null)
const dispatchAssignee = ref(null)
const dispatching = ref(false)

async function load() {
  try {
    const [tasks, workerRows] = await Promise.all([
      apiRequest('/tasks'),
      apiRequest('/users?role=worker'),
    ])
    rows.value = tasks
    workers.value = workerRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function generate() {
  try {
    const result = await apiRequest('/tasks/generate', {
      method: 'POST',
      body: { target_date: new Date().toISOString().slice(0, 10) },
    })
    ElMessage.success(`生成 ${result.created} 条，前进 ${result.advanced} 个方案项`)
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function markOverdue() {
  try {
    const result = await apiRequest('/tasks/overdue', { method: 'POST' })
    ElMessage.success(`标记 ${result.marked} 条逾期`)
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openDispatch(task) {
  dispatchTask.value = task
  dispatchAssignee.value = workers.value[0]?.id ?? null
  dispatchVisible.value = true
}

async function dispatch() {
  if (!dispatchAssignee.value) {
    ElMessage.warning('请选择养护人员')
    return
  }
  dispatching.value = true
  try {
    await apiRequest(`/tasks/${dispatchTask.value.id}/dispatch`, {
      method: 'PUT',
      body: { assignee_id: dispatchAssignee.value },
    })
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
