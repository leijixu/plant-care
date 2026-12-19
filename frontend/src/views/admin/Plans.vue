<template>
  <div>
    <PageHeader title="养护方案" subtitle="按品种配置作业周期；套用到植株后，每日任务扫描会自动生成周期任务">
      <el-button type="primary" :icon="Plus" @click="dialog.openCreate()">新增方案</el-button>
    </PageHeader>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-input v-model="list.keyword.value" placeholder="搜索品种 / 作业" :prefix-icon="Search" clearable style="width: 220px" />
        </div>
        <div class="pc-toolbar__right">
          <span class="pc-muted">共 {{ list.filtered.value.length }} 个方案</span>
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value">
        <el-table-column label="品种" min-width="140">
          <template #default="{ row }">
            <strong>{{ row.species }}</strong>
            <span class="pc-sub">方案 #{{ row.id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="作业" width="120">
          <template #default="{ row }">
            <span class="op-chip">{{ operationIcon(row.operation) }} {{ row.operation }}</span>
          </template>
        </el-table-column>
        <el-table-column label="周期" width="110">
          <template #default="{ row }">每 {{ row.cycle_days }} 天</template>
        </el-table-column>
        <el-table-column prop="effective_from" label="生效日期" width="120" />
        <el-table-column label="作业标准" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.standard || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.active ? 'success' : 'info'" size="small">{{ row.active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" align="right">
          <template #default="{ row }">
            <el-button link type="primary" :disabled="!row.active" @click="openApply(row)">套用</el-button>
            <el-button link type="primary" @click="dialog.openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无养护方案" :image-size="80" />
        </template>
      </el-table>

      <el-pagination
        v-if="list.filtered.value.length > list.pageSize"
        v-model:current-page="list.page.value"
        :page-size="list.pageSize"
        :total="list.filtered.value.length"
        layout="prev, pager, next"
        class="pc-pagination"
      />
    </el-card>

    <!-- 新增 / 编辑方案 -->
    <el-dialog v-model="dialog.visible.value" :title="dialog.editingId.value ? '编辑养护方案' : '新增养护方案'" width="520px">
      <el-form label-position="top">
        <el-form-item label="植物品种" required>
          <el-input v-model="dialog.form.species" placeholder="例如：绿萝" />
        </el-form-item>
        <el-form-item label="作业类型" required>
          <el-radio-group v-model="dialog.form.operation">
            <el-radio-button v-for="op in OPERATIONS" :key="op.value" :value="op.value">
              {{ op.icon }} {{ op.value }}
            </el-radio-button>
          </el-radio-group>
        </el-form-item>
        <div class="form-row">
          <el-form-item label="周期（天）" required>
            <el-input-number v-model="dialog.form.cycle_days" :min="1" :max="365" style="width: 100%" />
          </el-form-item>
          <el-form-item label="生效日期" required>
            <el-date-picker v-model="dialog.form.effective_from" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="作业标准">
          <el-input v-model="dialog.form.standard" type="textarea" :rows="2" placeholder="例如：土壤湿润但不积水" />
        </el-form-item>
        <el-form-item v-if="dialog.editingId.value" label="启用状态">
          <el-switch v-model="dialog.form.active" active-text="启用" inactive-text="停用" />
          <span class="pc-muted switch-hint">已生成任务的方案无法删除，可改为停用</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible.value = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving.value" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 套用方案 -->
    <el-dialog v-model="applyVisible" title="套用方案到植株" width="520px">
      <div v-if="applyPlan" class="apply-summary">
        <span class="op-chip">{{ operationIcon(applyPlan.operation) }} {{ applyPlan.operation }}</span>
        <strong>{{ applyPlan.species }}</strong>
        <span class="pc-muted">每 {{ applyPlan.cycle_days }} 天一次</span>
      </div>
      <el-form label-position="top">
        <el-form-item label="植株" required>
          <el-select v-model="applyForm.plant_id" placeholder="选择植株" filterable style="width: 100%">
            <el-option
              v-for="p in applicablePlants"
              :key="p.id"
              :label="`#${p.id} ${p.species} · ${siteMap.get(p.site_id)?.name || '点位 #' + p.site_id}`"
              :value="p.id"
            />
          </el-select>
          <span v-if="applyPlan && !applicablePlants.some((p) => p.species === applyPlan.species)" class="pc-muted">
            当前没有「{{ applyPlan.species }}」品种的植株，已列出全部植株
          </span>
        </el-form-item>
        <div class="form-row">
          <el-form-item label="养护人员" required>
            <el-select v-model="applyForm.assignee_id" placeholder="选择养护人员" style="width: 100%">
              <el-option v-for="w in workers" :key="w.id" :label="w.username" :value="w.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="开始日期" required>
            <el-date-picker v-model="applyForm.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="applyVisible = false">取消</el-button>
        <el-button type="primary" :loading="applying" @click="submitApply">确认套用</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import { plansApi, plantsApi, sitesApi, usersApi } from '../../api'
import { confirmAndRun, useFormDialog } from '../../composables/useFormDialog'
import { useList } from '../../composables/useList'
import { OPERATIONS, operationIcon } from '../../constants/status'
import { byId, todayISO } from '../../utils/format'

const list = useList(plansApi.list, { searchText: (row) => `${row.species} ${row.operation}` })
const dialog = useFormDialog(() => ({
  species: '',
  operation: '浇水',
  cycle_days: 7,
  effective_from: todayISO(),
  standard: '',
  active: true,
}))
const plants = ref([])
const sites = ref([])
const workers = ref([])
const siteMap = computed(() => byId(sites.value))

const applyVisible = ref(false)
const applying = ref(false)
const applyPlan = ref(null)
const applyForm = reactive({ plant_id: null, assignee_id: null, start_date: todayISO() })

// 优先只列出与方案同品种的植株；没有同品种时退回全部，避免下拉为空。
const applicablePlants = computed(() => {
  if (!applyPlan.value) return plants.value
  const same = plants.value.filter((p) => p.species === applyPlan.value.species)
  return same.length ? same : plants.value
})

async function load() {
  await list.load()
  try {
    ;[plants.value, sites.value, workers.value] = await Promise.all([
      plantsApi.list(),
      sitesApi.list(),
      usersApi.list('worker'),
    ])
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function save() {
  const f = dialog.form
  if (!f.species.trim()) {
    ElMessage.warning('请输入植物品种')
    return
  }
  const id = dialog.editingId.value
  const body = {
    species: f.species.trim(),
    operation: f.operation,
    cycle_days: f.cycle_days,
    effective_from: f.effective_from,
    standard: f.standard,
    active: f.active,
  }
  const ok = await dialog.submit(
    () => (id ? plansApi.update(id, body) : plansApi.create(body)),
    id ? '方案已更新' : '方案已创建',
  )
  if (ok) await load()
}

async function remove(plan) {
  const ok = await confirmAndRun(
    `确定删除方案「${plan.species} · ${plan.operation}」？已生成任务的方案会被拒绝，可改为停用。`,
    () => plansApi.remove(plan.id),
    '方案已删除',
  )
  if (ok) await load()
}

function openApply(plan) {
  applyPlan.value = plan
  applyForm.plant_id = applicablePlants.value[0]?.id ?? null
  applyForm.assignee_id = workers.value[0]?.id ?? null
  applyForm.start_date = todayISO()
  applyVisible.value = true
}

async function submitApply() {
  if (!applyForm.plant_id || !applyForm.assignee_id || !applyForm.start_date) {
    ElMessage.warning('请选择植株、养护人员和开始日期')
    return
  }
  applying.value = true
  try {
    await plansApi.apply(applyPlan.value.id, { ...applyForm })
    ElMessage.success('方案已套用，任务扫描后会生成周期任务')
    applyVisible.value = false
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    applying.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.op-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--pc-green-50);
  color: var(--pc-green-700);
  font-size: 13px;
  white-space: nowrap;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.switch-hint {
  margin-left: 12px;
  font-size: 12px;
}

.apply-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
  padding: 12px 14px;
  border-radius: var(--pc-radius);
  background: var(--pc-green-50);
}
</style>
