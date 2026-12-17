<template>
  <div class="ask-page">
    <h1 class="page-title">病害问答</h1>
    <p class="page-subtitle">输入症状描述，按品种过滤，返回带引用编号的防治建议</p>
    <el-card shadow="never">
      <el-form label-position="top">
        <el-form-item label="品种（可选）">
          <el-select v-model="species" clearable placeholder="全部品种" style="width: 100%">
            <el-option v-for="item in speciesList" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="症状描述">
          <el-input
            v-model="query"
            type="textarea"
            :rows="3"
            placeholder="例如：绿萝叶子有褐色斑点，边缘发黄"
          />
        </el-form-item>
      </el-form>
      <el-button type="primary" :loading="asking" @click="ask">提问</el-button>
    </el-card>

    <el-card v-if="result" shadow="never" class="ask-result">
      <div class="ask-tags">
        <el-tag effect="plain">{{ modeLabel }}</el-tag>
        <el-tag effect="plain" type="info">索引 v{{ result.index_version }}</el-tag>
        <el-tag v-if="result.fallback" effect="plain" type="warning">原文返回</el-tag>
        <el-tag v-if="result.degraded" effect="plain" type="danger">单路降级</el-tag>
        <el-tooltip v-if="result.llm_error" :content="result.llm_error" placement="top">
          <el-tag effect="plain" type="danger">模型调用失败</el-tag>
        </el-tooltip>
      </div>
      <pre class="ask-answer">{{ result.answer }}</pre>
      <div v-if="result.citations.length" class="ask-citations">
        <div class="ask-citation-title">引用（{{ result.citations.length }}）</div>
        <div v-for="item in result.citations" :key="`${item.disease_id}-${item.section}`" class="ask-citation">
          <div class="ask-citation-head">
            <strong>[{{ item.disease_id }}] {{ item.name }}</strong>
            <span>{{ item.species }} · {{ item.section }}</span>
          </div>
          <div class="ask-citation-meta">
            <span>向量排名 {{ item.vector_rank ?? '-' }}</span>
            <span>BM25 排名 {{ item.bm25_rank ?? '-' }}</span>
            <span>RRF {{ item.rrf_score }}</span>
          </div>
          <p>{{ item.text }}</p>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { apiRequest } from '../api/client'

const route = useRoute()
const query = ref('')
const species = ref('')
const speciesList = ref([])
const result = ref(null)
const asking = ref(false)

const modeLabel = computed(() => {
  const map = {
    hybrid: '双路召回（向量 + BM25）',
    vector_only: '仅向量召回',
    bm25_only: '仅 BM25 召回',
    none: '无命中',
  }
  return map[result.value?.retrieval_mode] || result.value?.retrieval_mode
})

async function ask() {
  if (!query.value.trim()) {
    ElMessage.warning('请先输入症状描述')
    return
  }
  asking.value = true
  try {
    result.value = await apiRequest('/disease/answer', {
      method: 'POST',
      body: { query: query.value.trim(), species: species.value || null, top_k: 3 },
    })
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    asking.value = false
  }
}

onMounted(async () => {
  if (typeof route.query.q === 'string' && route.query.q.trim()) {
    query.value = route.query.q.trim()
    if (typeof route.query.species === 'string') species.value = route.query.species
    await ask()
  }
  try {
    const rows = await apiRequest('/disease-kb?status_value=enabled')
    speciesList.value = [...new Set(rows.map((row) => row.species))]
  } catch {
    speciesList.value = []
  }
})
</script>

<style scoped>
.ask-result {
  margin-top: 16px;
}

.ask-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.ask-answer {
  white-space: pre-wrap;
  font-family: inherit;
  line-height: 1.7;
  margin: 0;
}

.ask-citations {
  margin-top: 16px;
  border-top: 1px solid #ebeef5;
  padding-top: 12px;
}

.ask-citation-title {
  font-weight: 600;
  margin-bottom: 8px;
}

.ask-citation {
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 10px;
}

.ask-citation-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.ask-citation-meta {
  display: flex;
  gap: 14px;
  color: #909399;
  font-size: 12px;
  margin: 6px 0;
}

.ask-citation p {
  margin: 0;
  line-height: 1.6;
}
</style>
