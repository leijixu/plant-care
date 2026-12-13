<template>
  <div>
    <h1 class="page-title">周期任务</h1>
    <p class="page-subtitle">任务状态、逾期和补做来源</p>
    <div class="toolbar">
      <el-button type="primary" @click="load">刷新</el-button>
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
    rows.value = await apiRequest('/tasks')
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>
