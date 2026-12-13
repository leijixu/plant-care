<template>
  <div>
    <h1 class="page-title">工单 / 验收</h1>
    <p class="page-subtitle">验收通过或退回，退回后自动生成补做任务</p>
    <div class="toolbar">
      <el-button type="primary" @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 条工单</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="task_id" label="任务" width="70" />
        <el-table-column prop="worker_id" label="养护人员" width="100" />
        <el-table-column prop="operation" label="作业" />
        <el-table-column prop="remark" label="备注" min-width="160" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'passed' ? 'success' : row.status === 'rejected' ? 'danger' : 'warning'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180">
          <template #default="{ row }">
            <template v-if="row.status === 'submitted'">
              <el-button size="small" type="success" @click="accept(row, 'passed')">通过</el-button>
              <el-button size="small" type="danger" @click="accept(row, 'rejected')">退回</el-button>
            </template>
            <span v-else class="muted">已处理</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest } from '../../api/client'

const rows = ref([])
async function load() {
  try {
    rows.value = await apiRequest('/work-orders')
  } catch (error) {
    ElMessage.error(error.message)
  }
}
async function accept(order, result) {
  try {
    await apiRequest(`/work-orders/${order.id}/accept`, {
      method: 'POST',
      body: {
        result,
        comment: result === 'passed' ? '验收通过' : '退回整改',
      },
    })
    ElMessage.success(result === 'passed' ? '已通过验收' : '已退回并生成补做任务')
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>

<style scoped>
.muted {
  color: #9aa6b2;
  font-size: 12px;
}
</style>
