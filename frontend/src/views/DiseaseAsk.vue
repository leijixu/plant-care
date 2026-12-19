<template>
  <div class="ask" :class="{ 'ask--mobile': isWorker }">
    <PageHeader v-if="!isWorker" title="病害问答" subtitle="描述植物症状，从病害知识库检索并给出带引用来源的防治建议" />

    <section class="ask__box pc-card">
      <div class="ask__species">
        <span class="ask__label">品种</span>
        <div class="ask__chips">
          <button type="button" class="chip" :class="{ 'is-active': !species }" @click="species = ''">全部</button>
          <button
            v-for="item in speciesList"
            :key="item"
            type="button"
            class="chip"
            :class="{ 'is-active': species === item }"
            @click="species = item"
          >
            {{ item }}
          </button>
        </div>
      </div>

      <el-input
        v-model="query"
        type="textarea"
        :autosize="{ minRows: 3, maxRows: 6 }"
        maxlength="1000"
        placeholder="描述你看到的症状，例如：绿萝叶子出现褐色斑点，边缘发黄"
        class="ask__input"
        @keydown.ctrl.enter="ask"
        @keydown.meta.enter="ask"
      />

      <div class="ask__footer">
        <div class="ask__examples">
          <span class="pc-muted">试试：</span>
          <button v-for="ex in examples" :key="ex" type="button" class="ask__example" @click="useExample(ex)">
            {{ ex }}
          </button>
        </div>
        <el-button type="primary" :icon="Search" :loading="asking" class="ask__submit" @click="ask">
          {{ asking ? '检索中' : '开始问诊' }}
        </el-button>
      </div>
    </section>

    <section v-if="result" class="ask__result pc-card">
      <div class="ask__meta">
        <el-tag :type="result.retrieval_mode === 'none' ? 'info' : 'success'" size="small">{{ modeLabel }}</el-tag>
        <el-tag v-if="result.fallback" type="warning" size="small">检索原文（未经大模型生成）</el-tag>
        <el-tag v-if="result.degraded" type="danger" size="small">单路降级</el-tag>
        <el-tag v-if="llmNotConfigured" type="info" size="small">未配置大模型</el-tag>
        <el-tooltip v-else-if="result.llm_error" :content="result.llm_error" placement="top">
          <el-tag type="danger" size="small">模型调用失败</el-tag>
        </el-tooltip>
        <span class="pc-muted ask__index">索引 v{{ result.index_version }}</span>
      </div>

      <div class="ask__answer">
        <template v-for="(part, i) in answerParts" :key="i">
          <a v-if="part.cite" class="cite" role="button" tabindex="0" @click="focusCite(part.cite)" @keydown.enter="focusCite(part.cite)">
            {{ part.cite }}
          </a>
          <template v-else>{{ part.text }}</template>
        </template>
      </div>

      <div v-if="result.citations?.length" class="ask__sources">
        <h4>参考来源 · {{ result.citations.length }}</h4>
        <article
          v-for="item in result.citations"
          :id="`cite-${item.disease_id}`"
          :key="`${item.disease_id}-${item.section}`"
          class="source"
          :class="{ 'is-focus': focused === item.disease_id }"
        >
          <header>
            <span class="cite cite--static">{{ item.disease_id }}</span>
            <strong>{{ item.name }}</strong>
            <span class="pc-muted">{{ item.species }} · {{ SECTION_LABELS[item.section] || item.section }}</span>
          </header>
          <p>{{ item.text }}</p>
          <footer class="pc-muted">
            向量排名 {{ item.vector_rank ?? '–' }} · BM25 排名 {{ item.bm25_rank ?? '–' }} · RRF {{ item.rrf_score }}
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import PageHeader from '../components/PageHeader.vue'
import { diseaseApi, diseaseKbApi } from '../api'
import { RETRIEVAL_MODE_LABELS } from '../constants/status'

const route = useRoute()
const isWorker = computed(() => route.path.startsWith('/worker'))
const query = ref('')
const species = ref('')
const speciesList = ref([])
const result = ref(null)
const asking = ref(false)
const focused = ref(null)

const examples = ['叶子发黄掉落', '叶片有褐色斑点', '叶背有白色小虫']

const SECTION_LABELS = { symptom: '症状', cause: '病因', treatment: '防治' }

// 未配置大模型是正常的降级模式（直接返回检索原文），不应显示成“调用失败”。
const llmNotConfigured = computed(() => result.value?.llm_error === 'llm not configured')

const modeLabel = computed(
  () => RETRIEVAL_MODE_LABELS[result.value?.retrieval_mode] || result.value?.retrieval_mode,
)

// 把回答里的 [12] 拆成引用片段，用普通文本节点渲染，避免 v-html。
const answerParts = computed(() => {
  const text = result.value?.answer || ''
  const parts = []
  let last = 0
  for (const match of text.matchAll(/\[(\d+)\]/g)) {
    if (match.index > last) parts.push({ text: text.slice(last, match.index) })
    parts.push({ cite: Number(match[1]) })
    last = match.index + match[0].length
  }
  if (last < text.length) parts.push({ text: text.slice(last) })
  return parts
})

function focusCite(id) {
  focused.value = id
  document.getElementById(`cite-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function useExample(text) {
  query.value = text
  ask()
}

async function ask() {
  if (!query.value.trim()) {
    ElMessage.warning('请先描述症状')
    return
  }
  asking.value = true
  focused.value = null
  try {
    result.value = await diseaseApi.answer(query.value.trim(), species.value)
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
    ask()
  }
  try {
    const rows = await diseaseKbApi.list('enabled')
    speciesList.value = [...new Set(rows.map((row) => row.species))]
  } catch {
    speciesList.value = []
  }
})
</script>

<style scoped>
.ask {
  max-width: 880px;
}

.ask--mobile {
  padding: 0 12px 20px;
}

.ask__box {
  padding: 18px 20px;
}

.ask__species {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 14px;
}

.ask__label {
  flex: none;
  padding-top: 5px;
  color: var(--pc-text-2);
  font-size: 13px;
}

.ask__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 4px 14px;
  border: 1px solid var(--pc-border);
  border-radius: 999px;
  background: var(--pc-surface);
  color: var(--pc-text-2);
  font-size: 13px;
  cursor: pointer;
}

.chip.is-active {
  border-color: var(--pc-green-600);
  background: var(--pc-green-600);
  color: #fff;
}

.ask__input :deep(.el-textarea__inner) {
  padding: 12px 14px;
  border-radius: var(--pc-radius);
  background: var(--pc-bg);
  box-shadow: none;
  font-size: 15px;
  line-height: 1.6;
}

.ask__input :deep(.el-textarea__inner:focus) {
  background: var(--pc-surface);
  box-shadow: 0 0 0 1px var(--pc-green-500) inset;
}

.ask__footer {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
}

.ask__examples {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.ask__example {
  padding: 2px 10px;
  border: 0;
  border-radius: 6px;
  background: var(--pc-green-50);
  color: var(--pc-green-700);
  font-size: 12px;
  cursor: pointer;
}

.ask__submit {
  min-width: 120px;
}

.ask__result {
  margin-top: 16px;
  padding: 20px;
}

.ask__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.ask__index {
  margin-left: auto;
  font-size: 12px;
}

.ask__answer {
  margin-top: 16px;
  font-size: 15px;
  line-height: 1.85;
  white-space: pre-wrap;
  word-break: break-word;
}

.cite {
  display: inline-grid;
  place-items: center;
  min-width: 20px;
  height: 20px;
  margin: 0 2px;
  padding: 0 5px;
  border-radius: 6px;
  background: var(--pc-green-100);
  color: var(--pc-green-700);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  text-decoration: none;
  vertical-align: 2px;
}

.cite[role="button"] {
  cursor: pointer;
}

a.cite:hover {
  background: var(--pc-green-600);
  color: #fff;
}

.ask__sources {
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px dashed var(--pc-border-strong);
}

.ask__sources h4 {
  margin: 0 0 12px;
  font-size: 14px;
}

.source {
  margin-bottom: 10px;
  padding: 12px 14px;
  border: 1px solid var(--pc-border);
  border-radius: var(--pc-radius);
  transition: border-color 0.2s, background 0.2s;
}

.source.is-focus {
  border-color: var(--pc-green-500);
  background: var(--pc-green-50);
}

.source header {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.source p {
  margin: 8px 0 6px;
  color: var(--pc-text-2);
  font-size: 14px;
  line-height: 1.7;
}

.source footer {
  font-size: 12px;
}

.ask--mobile .ask__box,
.ask--mobile .ask__result {
  padding: 16px;
}

.ask--mobile .ask__submit {
  width: 100%;
}
</style>
