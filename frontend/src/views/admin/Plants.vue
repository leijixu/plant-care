<template>
  <div>
    <PageHeader title="植株台账" subtitle="每条台账记录一个点位上同一品种的植株数量与状态">
      <el-button type="primary" :icon="Plus" @click="openCreate">新增植株</el-button>
    </PageHeader>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-radio-group v-model="statusFilter">
            <el-radio-button value="">全部</el-radio-button>
            <el-radio-button v-for="(meta, key) in PLANT_STATUS" :key="key" :value="key">
              {{ meta.label }} {{ countByStatus(key) }}
            </el-radio-button>
          </el-radio-group>
          <el-input v-model="list.keyword.value" placeholder="搜索品种 / 位置" :prefix-icon="Search" clearable style="width: 200px" />
        </div>
        <div class="pc-toolbar__right">
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value">
        <el-table-column label="品种" min-width="150">
          <template #default="{ row }">
            <div class="plant-cell">
              <span class="plant-icon">🪴</span>
              <div>
                <strong>{{ row.species }}</strong>
                <span class="pc-sub">#{{ row.id }}</span>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="点位 / 客户" min-width="200">
          <template #default="{ row }">
            {{ siteMap.get(row.site_id)?.name || `点位 #${row.site_id}` }}
            <span class="pc-sub">{{ customerOfSite(row.site_id) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="摆放位置" min-width="140">
          <template #default="{ row }">{{ row.position || '—' }}</template>
        </el-table-column>
        <el-table-column label="进场时间" width="120">
          <template #default="{ row }">{{ row.entry_date || '—' }}</template>
        </el-table-column>
        <el-table-column prop="quantity" label="数量" width="80" align="center" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><StatusTag kind="plant" :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无植株" :image-size="80" />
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

    <el-dialog v-model="dialog.visible.value" :title="dialog.editingId.value ? '编辑植株' : '新增植株'" width="520px">
      <el-form label-position="top">
        <el-form-item label="点位" required>
          <el-select v-model="dialog.form.site_id" placeholder="选择点位" filterable style="width: 100%">
            <el-option
              v-for="s in sites"
              :key="s.id"
              :label="`${s.name}（${customerMap.get(s.customer_id)?.name || '#' + s.customer_id}）`"
              :value="s.id"
            />
          </el-select>
        </el-form-item>
        <div class="form-row">
          <el-form-item label="品种" required>
            <el-input v-model="dialog.form.species" placeholder="例如：绿萝 / 发财树" />
          </el-form-item>
          <el-form-item label="数量" required>
            <el-input-number v-model="dialog.form.quantity" :min="1" :max="9999" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="摆放位置">
          <el-input v-model="dialog.form.position" placeholder="例如：前台靠窗 / 3F 走廊" />
        </el-form-item>
        <div class="form-row">
          <el-form-item label="进场时间">
            <el-date-picker v-model="dialog.form.entry_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="dialog.form.status" style="width: 100%">
              <el-option v-for="(meta, key) in PLANT_STATUS" :key="key" :label="meta.label" :value="key" />
            </el-select>
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible.value = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving.value" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import StatusTag from '../../components/StatusTag.vue'
import { customersApi, plantsApi, sitesApi } from '../../api'
import { confirmAndRun, useFormDialog } from '../../composables/useFormDialog'
import { useList } from '../../composables/useList'
import { PLANT_STATUS } from '../../constants/status'
import { byId } from '../../utils/format'

const list = useList(plantsApi.list, { searchText: (row) => `${row.species} ${row.position || ''}` })
const dialog = useFormDialog(() => ({
  site_id: null,
  species: '',
  quantity: 1,
  status: 'alive',
  position: '',
  entry_date: '',
}))
const sites = ref([])
const customers = ref([])
const statusFilter = ref('')

const siteMap = computed(() => byId(sites.value))
const customerMap = computed(() => byId(customers.value))

watch(statusFilter, (status) => {
  list.filter.value = status ? (row) => row.status === status : null
})

function countByStatus(status) {
  return list.rows.value.filter((row) => row.status === status).length
}

function customerOfSite(siteId) {
  const site = siteMap.value.get(siteId)
  return site ? customerMap.value.get(site.customer_id)?.name || '' : ''
}

async function load() {
  await list.load()
  try {
    ;[sites.value, customers.value] = await Promise.all([sitesApi.list(), customersApi.list()])
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  dialog.openCreate({ site_id: sites.value[0]?.id ?? null })
}

function openEdit(row) {
  dialog.openEdit(row, (r) => ({ ...r, position: r.position || '', entry_date: r.entry_date || '' }))
}

async function save() {
  const f = dialog.form
  if (!f.site_id || !f.species.trim() || !f.quantity) {
    ElMessage.warning('请选择点位并填写品种、数量')
    return
  }
  const id = dialog.editingId.value
  const body = {
    site_id: f.site_id,
    species: f.species.trim(),
    quantity: f.quantity,
    status: f.status,
    position: f.position.trim(),
    entry_date: f.entry_date || null,
  }
  const ok = await dialog.submit(
    () => (id ? plantsApi.update(id, body) : plantsApi.create(body)),
    id ? '植株已更新' : '植株台账已创建',
  )
  if (ok) await load()
}

async function remove(row) {
  const ok = await confirmAndRun(
    `确定删除植株 #${row.id}（${row.species}）？已有方案、任务或流转记录时会被拒绝。`,
    () => plantsApi.remove(row.id),
    '植株已删除',
  )
  if (ok) await load()
}

onMounted(load)
</script>

<style scoped>
.plant-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.plant-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--pc-green-50);
  font-size: 18px;
}

.plant-cell strong {
  font-weight: 600;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
</style>
