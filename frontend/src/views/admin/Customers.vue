<template>
  <div>
    <h1 class="page-title">客户</h1>
    <p class="page-subtitle">客户是点位、植株和结算的数据范围根节点</p>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新增客户</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 个客户</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="客户名称" />
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="新增客户" width="420px">
      <el-form label-position="top">
        <el-form-item label="客户名称">
          <el-input v-model="form.name" placeholder="例如：宁波某某物业" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest } from '../../api/client'

const rows = ref([])
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '' })

async function load() {
  try {
    rows.value = await apiRequest('/customers')
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  form.name = ''
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请输入客户名称')
    return
  }
  saving.value = true
  try {
    await apiRequest('/customers', {
      method: 'POST',
      body: { name: form.name.trim() },
    })
    ElMessage.success('客户已创建')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
