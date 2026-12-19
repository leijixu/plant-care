<template>
  <div>
    <PageHeader title="点位" subtitle="客户名下的养护点位及其默认负责人">
      <el-button type="primary" :icon="Plus" @click="openCreate">新增点位</el-button>
    </PageHeader>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-input v-model="list.keyword.value" placeholder="搜索点位名称" :prefix-icon="Search" clearable style="width: 220px" />
          <el-select v-model="customerFilter" placeholder="全部客户" clearable style="width: 200px">
            <el-option v-for="c in customers" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </div>
        <div class="pc-toolbar__right">
          <span class="pc-muted">共 {{ list.filtered.value.length }} 个</span>
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value">
        <el-table-column label="点位" min-width="200">
          <template #default="{ row }">
            <strong>{{ row.name }}</strong>
            <span class="pc-sub">#{{ row.id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="所属客户" min-width="180">
          <template #default="{ row }">{{ customerMap.get(row.customer_id)?.name || `#${row.customer_id}` }}</template>
        </el-table-column>
        <el-table-column label="默认负责人" width="160">
          <template #default="{ row }">
            <span class="person">
              <el-icon><User /></el-icon>{{ workerMap.get(row.assignee_id)?.username || `#${row.assignee_id}` }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="植株" width="100" align="center">
          <template #default="{ row }">{{ plantCount(row.id) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="dialog.openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无点位" :image-size="80" />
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

    <el-dialog v-model="dialog.visible.value" :title="dialog.editingId.value ? '编辑点位' : '新增点位'" width="480px">
      <el-form label-position="top">
        <el-form-item label="所属客户" required>
          <el-select v-model="dialog.form.customer_id" placeholder="选择客户" filterable style="width: 100%">
            <el-option v-for="c in customers" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="点位名称" required>
          <el-input v-model="dialog.form.name" placeholder="例如：前台 / 3F 办公区" maxlength="100" />
        </el-form-item>
        <el-form-item label="默认负责人" required>
          <el-select v-model="dialog.form.assignee_id" placeholder="选择养护人员" filterable style="width: 100%">
            <el-option v-for="w in workers" :key="w.id" :label="w.username" :value="w.id" />
          </el-select>
        </el-form-item>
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
import { Plus, Refresh, Search, User } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import { customersApi, plantsApi, sitesApi, usersApi } from '../../api'
import { confirmAndRun, useFormDialog } from '../../composables/useFormDialog'
import { useList } from '../../composables/useList'
import { byId } from '../../utils/format'

const list = useList(sitesApi.list, { searchText: (row) => row.name })
const dialog = useFormDialog(() => ({ customer_id: null, name: '', assignee_id: null }))
const customers = ref([])
const workers = ref([])
const plants = ref([])
const customerFilter = ref(null)

const customerMap = computed(() => byId(customers.value))
const workerMap = computed(() => byId(workers.value))

watch(customerFilter, (id) => {
  list.filter.value = id ? (row) => row.customer_id === id : null
})

function plantCount(siteId) {
  return plants.value.filter((p) => p.site_id === siteId).reduce((sum, p) => sum + (p.quantity || 0), 0)
}

async function load() {
  await list.load()
  try {
    ;[customers.value, workers.value, plants.value] = await Promise.all([
      customersApi.list(),
      usersApi.list('worker'),
      plantsApi.list(),
    ])
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function openCreate() {
  dialog.openCreate({
    customer_id: customerFilter.value ?? customers.value[0]?.id ?? null,
    assignee_id: workers.value[0]?.id ?? null,
  })
}

async function save() {
  const { customer_id, assignee_id } = dialog.form
  const name = dialog.form.name.trim()
  if (!customer_id || !name || !assignee_id) {
    ElMessage.warning('请选择客户、填写点位名称并选择负责人')
    return
  }
  const id = dialog.editingId.value
  const body = { customer_id, name, assignee_id }
  const ok = await dialog.submit(
    () => (id ? sitesApi.update(id, body) : sitesApi.create(body)),
    id ? '点位已更新' : '点位已创建',
  )
  if (ok) await load()
}

async function remove(row) {
  const ok = await confirmAndRun(
    `确定删除点位「${row.name}」？点位下还有植株时会被拒绝。`,
    () => sitesApi.remove(row.id),
    '点位已删除',
  )
  if (ok) await load()
}

onMounted(load)
</script>

<style scoped>
.person {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pc-text-2);
}
</style>
