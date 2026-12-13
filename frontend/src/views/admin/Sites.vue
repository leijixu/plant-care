<template>
  <div>
    <h1 class="page-title">点位</h1>
    <p class="page-subtitle">客户名下的养护点位和默认负责人</p>
    <div class="toolbar">
      <el-button type="primary" @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 个点位</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="customer_id" label="客户 ID" width="100" />
        <el-table-column prop="name" label="点位名称" />
        <el-table-column prop="assignee_id" label="默认负责人" width="120" />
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
    rows.value = await apiRequest('/sites')
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>
