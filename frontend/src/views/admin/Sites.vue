<template>
  <div>
    <h1 class="page-title">点位</h1>
    <p class="page-subtitle">客户名下的养护点位和默认负责人</p>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新增点位</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 个点位</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="pagedRows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="customer_id" label="客户 ID" width="100" />
        <el-table-column prop="name" label="点位名称" />
        <el-table-column prop="assignee_id" label="默认负责人" width="120" />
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

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑点位' : '新增点位'" width="460px">
      <el-form label-position="top">
        <el-form-item label="客户">
          <el-select v-model="form.customer_id" placeholder="选择客户" style="width: 100%">
            <el-option v-for="item in customers" :key="item.id" :label="`${item.name}（#${item.id}）`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="点位名称">
          <el-input v-model="form.name" placeholder="例如：前台 / 3F 办公区" />
        </el-form-item>
        <el-form-item label="默认负责人">
          <el-select v-model="form.assignee_id" placeholder="选择养护人员" style="width: 100%">
            <el-option v-for="item in workers" :key="item.id" :label="`${item.username}（#${item.id}）`" :value="item.id" />
          </el-select>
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
const customers = ref([])
const workers = ref([])
const page = ref(1)
const pageSize = 10
const editingId = ref(null)
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ customer_id: null, name: '', assignee_id: null })
const pagedRows = computed(() =>
  rows.value.slice((page.value - 1) * pageSize, page.value * pageSize),
)

async function load() {
  try {
    const [siteRows, customerRows, workerRows] = await Promise.all([
      apiRequest('/sites'),
      apiRequest('/customers'),
      apiRequest('/users?role=worker'),
    ])
    rows.value = siteRows
    customers.value = customerRows
    workers.value = workerRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  editingId.value = null
  form.customer_id = customers.value[0]?.id ?? null
  form.assignee_id = workers.value[0]?.id ?? null
  form.name = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.customer_id = row.customer_id
  form.name = row.name
  form.assignee_id = row.assignee_id
  dialogVisible.value = true
}

async function save() {
  if (!form.customer_id || !form.name.trim() || !form.assignee_id) {
    ElMessage.warning('请选择客户、填写点位并选择负责人')
    return
  }
  saving.value = true
  try {
    await apiRequest(editingId.value ? `/sites/${editingId.value}` : '/sites', {
      method: editingId.value ? 'PUT' : 'POST',
      body: {
        customer_id: form.customer_id,
        name: form.name.trim(),
        assignee_id: form.assignee_id,
      },
    })
    ElMessage.success(editingId.value ? '点位已更新' : '点位已创建')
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
    await ElMessageBox.confirm(`确定删除点位「${row.name}」？有植株时会被拒绝。`, '删除确认', {
      type: 'warning',
    })
    await apiRequest(`/sites/${row.id}`, { method: 'DELETE' })
    ElMessage.success('点位已删除')
    await load()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error(error.message || '删除失败')
  }
}

onMounted(load)
</script>
