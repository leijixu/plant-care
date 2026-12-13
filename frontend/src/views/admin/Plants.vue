<template>
  <div>
    <h1 class="page-title">植株</h1>
    <p class="page-subtitle">植株台账、数量和存活状态</p>
    <div class="toolbar">
      <el-button type="primary" @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 条台账</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="site_id" label="点位 ID" width="90" />
        <el-table-column prop="species" label="品种" />
        <el-table-column prop="quantity" label="数量" width="80" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'alive' ? 'success' : row.status === 'dead' ? 'danger' : 'info'">
              {{ row.status }}
            </el-tag>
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
    rows.value = await apiRequest('/plants')
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>
