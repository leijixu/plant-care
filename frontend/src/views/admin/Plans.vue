<template>
  <div>
    <h1 class="page-title">养护方案</h1>
    <p class="page-subtitle">按品种配置周期，套用到植株后由任务扫描生成工单</p>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新增方案</el-button>
      <el-button @click="load">刷新</el-button>
      <el-tag effect="plain">共 {{ plans.length }} 个方案</el-tag>
    </div>
    <el-card shadow="never">
      <el-table :data="pagedRows" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="species" label="品种" />
        <el-table-column prop="operation" label="作业" width="100" />
        <el-table-column prop="cycle_days" label="周期(天)" width="100" />
        <el-table-column prop="effective_from" label="生效日期" width="120" />
        <el-table-column prop="active" label="启用" width="80" />
        <el-table-column label="操作" width="220">
          <template #default="{ row }">
            <el-button size="small" @click="openApply(row)">套用</el-button>
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="plans.length"
        layout="total, prev, pager, next"
        style="margin-top: 12px; display: flex; justify-content: flex-end"
      />
    </el-card>

    <el-dialog v-model="createVisible" :title="editingId ? '编辑养护方案' : '新增养护方案'" width="500px">
      <el-form label-position="top">
        <el-form-item label="植物品种">
          <el-input v-model="form.species" placeholder="例如：绿萝" />
        </el-form-item>
        <el-form-item label="作业类型">
          <el-select v-model="form.operation" style="width: 100%">
            <el-option label="浇水" value="浇水" />
            <el-option label="施肥" value="施肥" />
            <el-option label="修剪" value="修剪" />
            <el-option label="除虫" value="除虫" />
          </el-select>
        </el-form-item>
        <el-form-item label="周期天数">
          <el-input-number v-model="form.cycle_days" :min="1" :max="365" />
        </el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="form.effective_from" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="作业标准">
          <el-input v-model="form.standard" type="textarea" :rows="2" placeholder="例如：土壤湿润但不积水" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="savePlan">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="applyVisible" title="套用方案到植株" width="500px">
      <el-form label-position="top">
        <el-form-item label="方案">
          <el-input :model-value="`${applyPlanRow?.species} · ${applyPlanRow?.operation}`" disabled />
        </el-form-item>
        <el-form-item label="植株">
          <el-select v-model="applyForm.plant_id" placeholder="选择植株" style="width: 100%">
            <el-option
              v-for="plant in plants"
              :key="plant.id"
              :label="`#${plant.id} · ${plant.species} · 点位 ${plant.site_id}`"
              :value="plant.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="养护人员">
          <el-select v-model="applyForm.assignee_id" placeholder="选择养护人员" style="width: 100%">
            <el-option v-for="worker in workers" :key="worker.id" :label="`${worker.username}（#${worker.id}）`" :value="worker.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始日期">
          <el-date-picker v-model="applyForm.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyVisible = false">取消</el-button>
        <el-button type="primary" :loading="applying" @click="applyPlan">套用</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiRequest } from '../../api/client'

const plans = ref([])
const plants = ref([])
const workers = ref([])
const createVisible = ref(false)
const applyVisible = ref(false)
const saving = ref(false)
const applying = ref(false)
const applyPlanRow = ref(null)
const page = ref(1)
const pageSize = 10
const editingId = ref(null)
const editingActive = ref(true)
const form = reactive({
  species: '',
  operation: '浇水',
  cycle_days: 7,
  effective_from: new Date().toISOString().slice(0, 10),
  standard: '',
})
const applyForm = reactive({ plant_id: null, assignee_id: null, start_date: new Date().toISOString().slice(0, 10) })
const pagedRows = computed(() =>
  plans.value.slice((page.value - 1) * pageSize, page.value * pageSize),
)

async function load() {
  try {
    const [planRows, plantRows, workerRows] = await Promise.all([
      apiRequest('/plans'),
      apiRequest('/plants'),
      apiRequest('/users?role=worker'),
    ])
    plans.value = planRows
    plants.value = plantRows
    workers.value = workerRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  editingId.value = null
  editingActive.value = true
  form.species = ''
  form.operation = '浇水'
  form.cycle_days = 7
  form.effective_from = new Date().toISOString().slice(0, 10)
  form.standard = ''
  createVisible.value = true
}

function openEdit(plan) {
  editingId.value = plan.id
  editingActive.value = plan.active
  form.species = plan.species
  form.operation = plan.operation
  form.cycle_days = plan.cycle_days
  form.effective_from = plan.effective_from
  form.standard = plan.standard || ''
  createVisible.value = true
}

async function savePlan() {
  if (!form.species.trim()) {
    ElMessage.warning('请输入植物品种')
    return
  }
  saving.value = true
  try {
    await apiRequest(editingId.value ? `/plans/${editingId.value}` : '/plans', {
      method: editingId.value ? 'PUT' : 'POST',
      body: {
        species: form.species.trim(),
        operation: form.operation,
        cycle_days: form.cycle_days,
        effective_from: form.effective_from,
        standard: form.standard,
        active: editingActive.value,
      },
    })
    ElMessage.success(editingId.value ? '方案已更新' : '方案已创建')
    createVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    saving.value = false
  }
}

async function remove(plan) {
  try {
    await ElMessageBox.confirm(`确定删除方案「${plan.species} · ${plan.operation}」？已生成任务的方案会被拒绝。`, '删除确认', {
      type: 'warning',
    })
    await apiRequest(`/plans/${plan.id}`, { method: 'DELETE' })
    ElMessage.success('方案已删除')
    await load()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error(error.message || '删除失败')
  }
}

function openApply(plan) {
  applyPlanRow.value = plan
  applyForm.plant_id = plants.value[0]?.id ?? null
  applyForm.assignee_id = workers.value[0]?.id ?? null
  applyForm.start_date = new Date().toISOString().slice(0, 10)
  applyVisible.value = true
}

async function applyPlan() {
  if (!applyForm.plant_id || !applyForm.assignee_id || !applyForm.start_date) {
    ElMessage.warning('请选择植株、养护人员和开始日期')
    return
  }
  applying.value = true
  try {
    await apiRequest(`/plans/${applyPlanRow.value.id}/apply`, {
      method: 'POST',
      body: { ...applyForm },
    })
    ElMessage.success('方案已套用，任务扫描后可生成周期任务')
    applyVisible.value = false
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    applying.value = false
  }
}

onMounted(load)
</script>
