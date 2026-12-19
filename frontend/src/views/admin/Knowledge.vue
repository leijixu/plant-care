<template>
  <div>
    <PageHeader title="病害知识库" subtitle="按品种维护症状、病因和防治方法；重建索引后进入向量 + BM25 双路召回">
      <el-button :icon="Refresh" :loading="rebuilding" @click="rebuild">重建索引</el-button>
      <el-button type="primary" :icon="Plus" @click="dialog.openCreate()">新增条目</el-button>
    </PageHeader>

    <el-alert
      v-if="needsRebuild"
      type="warning"
      show-icon
      :closable="false"
      class="rebuild-alert"
      title="知识库有改动，问答仍在使用旧索引"
      description="点击右上角「重建索引」后，新内容才会被病害问答检索到。"
    />

    <div v-if="indexInfo" class="index-info pc-card">
      <el-icon :size="18"><CircleCheckFilled /></el-icon>
      <span>索引已更新到 <strong>v{{ indexInfo.index_version }}</strong>，共 {{ indexInfo.chunks }} 个片段</span>
    </div>

    <el-card shadow="never" class="pc-card">
      <div class="pc-toolbar">
        <div class="pc-toolbar__left">
          <el-select v-model="speciesFilter" placeholder="全部品种" clearable style="width: 160px">
            <el-option v-for="s in speciesList" :key="s" :label="s" :value="s" />
          </el-select>
          <el-input v-model="list.keyword.value" placeholder="搜索病害 / 症状" :prefix-icon="Search" clearable style="width: 220px" />
        </div>
        <div class="pc-toolbar__right">
          <span class="pc-muted">共 {{ list.filtered.value.length }} 条</span>
        </div>
      </div>

      <el-table v-loading="list.loading.value" :data="list.paged.value" row-key="id">
        <el-table-column type="expand" width="40">
          <template #default="{ row }">
            <div class="kb-detail">
              <section>
                <h5>症状</h5>
                <p>{{ row.symptom }}</p>
              </section>
              <section>
                <h5>病因</h5>
                <p>{{ row.cause }}</p>
              </section>
              <section>
                <h5>防治方法</h5>
                <p>{{ row.treatment }}</p>
              </section>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="病害" min-width="160">
          <template #default="{ row }">
            <strong>{{ row.name }}</strong>
            <span class="pc-sub">#{{ row.id }} · v{{ row.version }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="species" label="品种" width="110" />
        <el-table-column prop="symptom" label="症状" min-width="240" show-overflow-tooltip />
        <el-table-column label="状态" width="90">
          <template #default="{ row }"><StatusTag kind="kb" :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="dialog.openEdit(row)">编辑</el-button>
            <el-button link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggle(row)">
              {{ row.status === 'enabled' ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="知识库还是空的" :image-size="80" />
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

    <el-dialog v-model="dialog.visible.value" :title="dialog.editingId.value ? '编辑知识条目' : '新增知识条目'" width="640px">
      <el-form label-position="top">
        <div class="form-row">
          <el-form-item label="植物品种" required>
            <el-input v-model="dialog.form.species" placeholder="例如：绿萝" />
          </el-form-item>
          <el-form-item label="病害名称" required>
            <el-input v-model="dialog.form.name" placeholder="例如：叶斑病" />
          </el-form-item>
        </div>
        <el-form-item label="症状" required>
          <el-input v-model="dialog.form.symptom" type="textarea" :rows="3" placeholder="叶片、茎干、根部等可观察到的表现" />
        </el-form-item>
        <el-form-item label="病因" required>
          <el-input v-model="dialog.form.cause" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="防治方法" required>
          <el-input v-model="dialog.form.treatment" type="textarea" :rows="3" />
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
import { CircleCheckFilled, Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import StatusTag from '../../components/StatusTag.vue'
import { diseaseKbApi } from '../../api'
import { useFormDialog } from '../../composables/useFormDialog'
import { useList } from '../../composables/useList'

const list = useList(() => diseaseKbApi.list(), {
  searchText: (row) => `${row.name} ${row.symptom}`,
})
const dialog = useFormDialog(() => ({
  species: '',
  name: '',
  symptom: '',
  cause: '',
  treatment: '',
  status: 'enabled',
}))
const speciesFilter = ref('')
const speciesList = computed(() => [...new Set(list.rows.value.map((r) => r.species))])
const needsRebuild = ref(false)
const indexInfo = ref(null)
const rebuilding = ref(false)

watch(speciesFilter, (species) => {
  list.filter.value = species ? (row) => row.species === species : null
})

async function save() {
  const f = dialog.form
  if (!f.species.trim() || !f.name.trim() || !f.symptom.trim() || !f.cause.trim() || !f.treatment.trim()) {
    ElMessage.warning('请把品种、病害名称、症状、病因、防治方法填写完整')
    return
  }
  const id = dialog.editingId.value
  const body = { ...f }
  const ok = await dialog.submit(
    () => (id ? diseaseKbApi.update(id, body) : diseaseKbApi.create(body)),
    '已保存',
  )
  if (ok) {
    needsRebuild.value = true
    indexInfo.value = null
    await list.load()
  }
}

async function toggle(row) {
  try {
    await diseaseKbApi.update(row.id, { ...row, status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    needsRebuild.value = true
    indexInfo.value = null
    await list.load()
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function rebuild() {
  rebuilding.value = true
  try {
    indexInfo.value = await diseaseKbApi.rebuild()
    needsRebuild.value = false
    ElMessage.success(`索引已更新到 v${indexInfo.value.index_version}`)
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    rebuilding.value = false
  }
}

onMounted(list.load)
</script>

<style scoped>
.rebuild-alert {
  margin-bottom: 16px;
  border-radius: var(--pc-radius);
}

.index-info {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  padding: 12px 16px;
  color: var(--pc-green-700);
  background: var(--pc-green-50);
  border-color: var(--pc-green-200);
  box-shadow: none;
}

.kb-detail {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 20px;
  padding: 6px 20px 10px 52px;
}

.kb-detail h5 {
  margin: 0 0 6px;
  color: var(--pc-green-700);
  font-size: 13px;
}

.kb-detail p {
  margin: 0;
  color: var(--pc-text-2);
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

@media (max-width: 900px) {
  .kb-detail {
    grid-template-columns: 1fr;
    padding-left: 20px;
  }
}
</style>
