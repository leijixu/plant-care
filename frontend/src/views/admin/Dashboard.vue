<template>
  <div>
    <h1 class="page-title">运营概览</h1>
    <p class="page-subtitle">当前客户、点位、任务和植物存活情况</p>

    <div class="stat-grid">
      <el-card shadow="never" class="stat-card">
        <div class="stat-label">客户数</div>
        <div class="stat-value">{{ stats.customer_count ?? '-' }}</div>
      </el-card>
      <el-card shadow="never" class="stat-card">
        <div class="stat-label">点位数</div>
        <div class="stat-value">{{ stats.site_count ?? '-' }}</div>
      </el-card>
      <el-card shadow="never" class="stat-card">
        <div class="stat-label">任务完成率</div>
        <div class="stat-value">{{ stats.task_completion_rate ?? '-' }}%</div>
        <div class="stat-note">{{ stats.task_completed ?? 0 }} / {{ stats.task_total ?? 0 }} 条任务</div>
      </el-card>
      <el-card shadow="never" class="stat-card">
        <div class="stat-label">植物存活率</div>
        <div class="stat-value">{{ stats.plant_survival_rate ?? '-' }}%</div>
        <div class="stat-note">{{ stats.plant_alive ?? 0 }} / {{ stats.plant_total ?? 0 }} 株</div>
      </el-card>
    </div>

    <div class="two-column">
      <el-card shadow="never">
        <template #header>最近任务</template>
        <el-table :data="tasks.slice(0, 8)" size="small">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="plant_id" label="植株" width="70" />
          <el-table-column prop="plan_date" label="计划日期" width="110" />
          <el-table-column prop="operation" label="作业" />
          <el-table-column prop="status" label="状态" width="90" />
        </el-table>
      </el-card>
      <el-card shadow="never">
        <template #header>最近工单</template>
        <el-table :data="orders.slice(0, 8)" size="small">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="task_id" label="任务" width="70" />
          <el-table-column prop="operation" label="作业" />
          <el-table-column prop="status" label="状态" width="90" />
        </el-table>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest } from '../../api/client'

const stats = ref({})
const tasks = ref([])
const orders = ref([])

async function load() {
  try {
    const [s, t, o] = await Promise.all([
      apiRequest('/statistics/summary'),
      apiRequest('/tasks'),
      apiRequest('/work-orders'),
    ])
    stats.value = s
    tasks.value = t
    orders.value = o
  } catch (error) {
    ElMessage.error(error.message)
  }
}

onMounted(load)
</script>

<style scoped>
.stat-card {
  border-radius: 12px;
}

.stat-label {
  color: #7a8798;
  font-size: 13px;
}

.stat-value {
  margin-top: 10px;
  font-size: 30px;
  font-weight: 700;
  color: #245c44;
}

.stat-note {
  margin-top: 6px;
  color: #8a97a8;
  font-size: 12px;
}

.two-column {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 18px;
}

@media (max-width: 1000px) {
  .two-column {
    grid-template-columns: 1fr;
  }
}
</style>
