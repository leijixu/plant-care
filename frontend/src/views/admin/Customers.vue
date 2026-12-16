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
      <el-table :data="pagedRows" size="small">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="客户名称" />
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="rows.length"
        layout="total, prev, pager, next"
        style="margin-top: 12px; display: flex; justify-content: flex-end"
      />
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑客户' : '新增客户'" width="420px">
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiRequest } from '../../api/client'

const rows = ref([])
const page = ref(1)
const pageSize = 10
const editingId = ref(null)
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '' })
const pagedRows = computed(() =>
  rows.value.slice((page.value - 1) * pageSize, page.value * pageSize),
)

async function load() {
  try {
    rows.value = await apiRequest('/customers')
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  editingId.value = null
  form.name = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请输入客户名称')
    return
  }
  saving.value = true
  try {
    await apiRequest(editingId.value ? `/customers/${editingId.value}` : '/customers', {
      method: editingId.value ? 'PUT' : 'POST',
      body: { name: form.name.trim() },
    })
    ElMessage.success(editingId.value ? '客户已更新' : '客户已创建')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除客户「${row.name}」？有点位时会被拒绝。`, '删除确认', {
      type: 'warning',
    })
    await apiRequest(`/customers/${row.id}`, { method: 'DELETE' })
    ElMessage.success('客户已删除')
    await load()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error(error.message || '删除失败')
  }
}

onMounted(load)
</script>
