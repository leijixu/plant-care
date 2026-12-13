<template>
  <div>
    <h1 class="page-title">客户</h1>
    <p class="page-subtitle">客户是点位、植株和结算的数据范围根节点</p>
    <div class="toolbar">
      <el-button type="primary" @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 个客户</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="客户名称" />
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
    rows.value = await apiRequest('/customers')
  } catch (error) {
    ElMessage.error(error.message)
  }
}
onMounted(load)
</script>
