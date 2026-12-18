<template>
  <div>
    <h1 class="page-title">植株</h1>
    <p class="page-subtitle">植株台账、数量和存活状态</p>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新增植株</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ rows.length }} 条台账</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="pagedRows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="site_id" label="点位 ID" width="90" />
        <el-table-column prop="species" label="品种" />
        <el-table-column prop="position" label="摆放位置" width="120" />
        <el-table-column prop="entry_date" label="进场时间" width="110" />
        <el-table-column prop="quantity" label="数量" width="80" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'alive' ? 'success' : row.status === 'dead' ? 'danger' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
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

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑植株' : '新增植株'" width="460px">
      <el-form label-position="top">
        <el-form-item label="点位">
          <el-select v-model="form.site_id" placeholder="选择点位" style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="`${item.name}（#${item.id}）`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="品种">
          <el-input v-model="form.species" placeholder="例如：绿萝 / 发财树" />
        </el-form-item>
        <el-form-item label="摆放位置">
          <el-input v-model="form.position" placeholder="例如：前台靠窗 / 3F 走廊" />
        </el-form-item>
        <el-form-item label="进场时间">
          <el-date-picker v-model="form.entry_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="数量">
          <el-input-number v-model="form.quantity" :min="1" :max="9999" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="存活" value="alive" />
            <el-option label="死亡" value="dead" />
            <el-option label="已移除" value="removed" />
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
const sites = ref([])
const page = ref(1)
const pageSize = 10
const editingId = ref(null)
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ site_id: null, species: '', quantity: 1, status: 'alive', position: '', entry_date: '' })
const pagedRows = computed(() =>
  rows.value.slice((page.value - 1) * pageSize, page.value * pageSize),
)

async function load() {
  try {
    const [plantRows, siteRows] = await Promise.all([
      apiRequest('/plants'),
      apiRequest('/sites'),
    ])
    rows.value = plantRows
    sites.value = siteRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  editingId.value = null
  form.site_id = sites.value[0]?.id ?? null
  form.species = ''
  form.quantity = 1
  form.status = 'alive'
  form.position = ''
  form.entry_date = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.site_id = row.site_id
  form.species = row.species
  form.quantity = row.quantity
  form.status = row.status
  form.position = row.position || ''
  form.entry_date = row.entry_date || ''
  dialogVisible.value = true
}

async function save() {
  if (!form.site_id || !form.species.trim() || !form.quantity) {
    ElMessage.warning('请选择点位并填写品种、数量')
    return
  }
  saving.value = true
  try {
    await apiRequest(editingId.value ? `/plants/${editingId.value}` : '/plants', {
      method: editingId.value ? 'PUT' : 'POST',
      body: {
        site_id: form.site_id,
        species: form.species.trim(),
        quantity: form.quantity,
        status: form.status,
        position: form.position.trim(),
        entry_date: form.entry_date || null,
      },
    })
    ElMessage.success(editingId.value ? '植株已更新' : '植株台账已创建')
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
    await ElMessageBox.confirm(`确定删除植株 #${row.id}（${row.species}）？有方案/任务时会被拒绝。`, '删除确认', {
      type: 'warning',
    })
    await apiRequest(`/plants/${row.id}`, { method: 'DELETE' })
    ElMessage.success('植株已删除')
    await load()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error(error.message || '删除失败')
  }
}

onMounted(load)
</script>
