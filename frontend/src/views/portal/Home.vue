<template>
  <div>
    <h1 class="page-title">我的养护概览</h1>
    <p class="page-subtitle">只展示本客户点位和植株</p>

    <div class="stat-grid">
      <el-card shadow="never">
        <div class="stat-label">点位数</div>
        <div class="stat-value">{{ stats.site_count ?? '-' }}</div>
      </el-card>
      <el-card shadow="never">
        <div class="stat-label">任务完成率</div>
        <div class="stat-value">{{ stats.task_completion_rate ?? '-' }}%</div>
      </el-card>
      <el-card shadow="never">
        <div class="stat-label">植物存活率</div>
        <div class="stat-value">{{ stats.plant_survival_rate ?? '-' }}%</div>
      </el-card>
      <el-card shadow="never">
        <div class="stat-label">植株总量</div>
        <div class="stat-value">{{ stats.plant_total ?? '-' }}</div>
      </el-card>
    </div>

    <div class="two-column">
      <el-card shadow="never">
        <template #header>我的点位</template>
        <el-table :data="sites" size="small">
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column prop="name" label="点位" />
        </el-table>
      </el-card>
      <el-card shadow="never">
        <template #header>我的植株</template>
        <el-table :data="plants" size="small">
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column prop="species" label="品种" />
          <el-table-column prop="quantity" label="数量" width="70" />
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
const sites = ref([])
const plants = ref([])

async function load() {
  try {
    const [s, siteRows, plantRows] = await Promise.all([
      apiRequest('/statistics/summary'),
      apiRequest('/sites'),
      apiRequest('/plants'),
    ])
    stats.value = s
    sites.value = siteRows
    plants.value = plantRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>

<style scoped>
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

.two-column {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 18px;
}

@media (max-width: 900px) {
  .two-column {
    grid-template-columns: 1fr;
  }
}
</style>
