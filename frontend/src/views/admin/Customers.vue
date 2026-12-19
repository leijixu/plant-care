<template>
  <div>
    <PageHeader title="客户" subtitle="客户是点位、植株和结算的数据范围根节点">
      <el-button type="primary" :icon="Plus" @click="dialog.openCreate()">新增客户</el-button>
    </PageHeader>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-input v-model="list.keyword.value" placeholder="搜索客户名称" :prefix-icon="Search" clearable style="width: 240px" />
        </div>
        <div class="pc-toolbar__right">
          <span class="pc-muted">共 {{ list.filtered.value.length }} 家</span>
          <el-button :icon="Refresh" circle @click="load" />
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value">
        <el-table-column label="客户名称" min-width="220">
          <template #default="{ row }">
            <div class="name-cell">
              <span class="name-avatar">{{ row.name.slice(0, 1) }}</span>
              <div>
                <strong>{{ row.name }}</strong>
                <span class="pc-sub">编号 #{{ row.id }}</span>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="点位" width="120" align="center">
          <template #default="{ row }">{{ siteCount(row.id) }}</template>
        </el-table-column>
        <el-table-column label="植株" width="120" align="center">
          <template #default="{ row }">{{ plantCount(row.id) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="dialog.openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有客户" :image-size="80" />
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

    <el-dialog v-model="dialog.visible.value" :title="dialog.editingId.value ? '编辑客户' : '新增客户'" width="440px">
      <el-form label-position="top" @submit.prevent="save">
        <el-form-item label="客户名称" required>
          <el-input v-model="dialog.form.name" placeholder="例如：宁波某某物业" maxlength="100" />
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
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import { customersApi, plantsApi, sitesApi } from '../../api'
import { confirmAndRun, useFormDialog } from '../../composables/useFormDialog'
import { useList } from '../../composables/useList'

const list = useList(customersApi.list, { searchText: (row) => row.name })
const dialog = useFormDialog(() => ({ name: '' }))
const sites = ref([])
const plants = ref([])

const siteCustomer = computed(() => new Map(sites.value.map((s) => [s.id, s.customer_id])))

function siteCount(customerId) {
  return sites.value.filter((s) => s.customer_id === customerId).length
}

function plantCount(customerId) {
  return plants.value
    .filter((p) => siteCustomer.value.get(p.site_id) === customerId)
    .reduce((sum, p) => sum + (p.quantity || 0), 0)
}

async function load() {
  await list.load()
  try {
    ;[sites.value, plants.value] = await Promise.all([sitesApi.list(), plantsApi.list()])
  } catch {
    // 统计列加载失败不影响主列表
  }
}

async function save() {
  const name = dialog.form.name.trim()
  if (!name) {
    ElMessage.warning('请输入客户名称')
    return
  }
  const id = dialog.editingId.value
  const ok = await dialog.submit(
    () => (id ? customersApi.update(id, { name }) : customersApi.create({ name })),
    id ? '客户已更新' : '客户已创建',
  )
  if (ok) await load()
}

async function remove(row) {
  const ok = await confirmAndRun(
    `确定删除客户「${row.name}」？名下还有点位或账号时会被拒绝。`,
    () => customersApi.remove(row.id),
    '客户已删除',
  )
  if (ok) await load()
}

onMounted(load)
</script>

<style scoped>
.name-cell {
  display: flex;
  align-items: center;
  gap: 12px;
}

.name-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--pc-sky-bg);
  color: var(--pc-sky);
  font-weight: 600;
}

.name-cell strong {
  font-weight: 600;
  color: var(--pc-text);
}
</style>
