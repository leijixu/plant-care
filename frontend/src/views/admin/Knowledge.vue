<template>
  <div>
    <h1 class="page-title">病害知识库</h1>
    <p class="page-subtitle">按品种维护症状/病因/防治，重建后进入向量 + BM25 双路召回</p>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新增条目</el-button>
      <el-button :loading="rebuilding" @click="rebuild">重建索引</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 条</el-tag>
      <el-tag v-if="indexInfo" type="success" effect="plain">
        索引 v{{ indexInfo.index_version }} · {{ indexInfo.chunks }} 块
      </el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="rows" size="small">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="species" label="品种" width="100" />
        <el-table-column prop="name" label="病害" width="140" />
        <el-table-column prop="symptom" label="症状" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="80">
          <template #default="{ row }">
            <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" effect="plain">
              {{ row.status === 'enabled' ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="version" label="版本" width="70" />
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="toggle(row)">
              {{ row.status === 'enabled' ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑知识条目' : '新增知识条目'" width="620px">
      <el-form label-position="top">
        <el-form-item label="植物品种">
          <el-input v-model="form.species" placeholder="例如：绿萝" />
        </el-form-item>
        <el-form-item label="病害名称">
          <el-input v-model="form.name" placeholder="例如：叶斑病" />
        </el-form-item>
        <el-form-item label="症状">
          <el-input v-model="form.symptom" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="病因">
          <el-input v-model="form.cause" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="防治方法">
          <el-input v-model="form.treatment" type="textarea" :rows="3" />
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
const indexInfo = ref(null)
const dialogVisible = ref(false)
const editingId = ref(null)
const saving = ref(false)
const rebuilding = ref(false)
const form = reactive({
  species: '',
  name: '',
  symptom: '',
  cause: '',
  treatment: '',
  status: 'enabled',
})

async function load() {
  try {
    rows.value = await apiRequest('/disease-kb')
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function resetForm() {
  Object.assign(form, {
    species: '',
    name: '',
    symptom: '',
    cause: '',
    treatment: '',
    status: 'enabled',
  })
}

function openCreate() {
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, {
    species: row.species,
    name: row.name,
    symptom: row.symptom,
    cause: row.cause,
    treatment: row.treatment,
    status: row.status,
  })
  dialogVisible.value = true
}

async function save() {
  saving.value = true
  try {
    const body = { ...form }
    if (editingId.value) {
      await apiRequest(`/disease-kb/${editingId.value}`, { method: 'PUT', body })
    } else {
      await apiRequest('/disease-kb', { method: 'POST', body })
    }
    ElMessage.success('已保存，记得重建索引')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    saving.value = false
  }
}

async function toggle(row) {
  try {
    await apiRequest(`/disease-kb/${row.id}`, {
      method: 'PUT',
      body: { ...row, status: row.status === 'enabled' ? 'disabled' : 'enabled' },
    })
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function rebuild() {
  rebuilding.value = true
  try {
    indexInfo.value = await apiRequest('/disease-kb/rebuild', { method: 'POST' })
    ElMessage.success(`索引已更新到 v${indexInfo.value.index_version}`)
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    rebuilding.value = false
  }
}

onMounted(load)
</script>
