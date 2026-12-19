<template>
  <div class="wt">
    <div class="wt__summary">
      <div class="wt__stat wt__stat--amber">
        <strong>{{ groups.overdue.length }}</strong><span>逾期</span>
      </div>
      <div class="wt__stat">
        <strong>{{ groups.today.length }}</strong><span>今日待办</span>
      </div>
      <div class="wt__stat wt__stat--sky">
        <strong>{{ groups.upcoming.length }}</strong><span>即将到来</span>
      </div>
    </div>

    <van-pull-refresh v-model="refreshing" success-text="已刷新" @refresh="load">
      <div class="wt__list">
        <van-skeleton v-if="loading && !refreshing" title :row="3" class="wt__skeleton" />

        <van-empty
          v-else-if="!total"
          image="search"
          description="没有待执行的任务，休息一下吧 🌿"
        />

        <template v-else>
          <section v-for="section in sections" v-show="section.items.length" :key="section.key" class="wt__section">
            <h2 :class="`is-${section.key}`">{{ section.title }} <small>{{ section.items.length }}</small></h2>
            <article
              v-for="task in section.items"
              :key="task.id"
              class="task"
              :class="{ 'task--overdue': task.status === 'overdue', 'task--rework': task.rework_of_task_id }"
              @click="open(task)"
            >
              <span class="task__icon">{{ operationIcon(task.operation) }}</span>
              <div class="task__body">
                <div class="task__title">
                  <strong>{{ task.species || `植株 #${task.plant_id}` }}</strong>
                  <span>{{ task.operation }}</span>
                </div>
                <div class="task__meta">
                  <span>{{ task.plan_date }} · {{ relativeDay(task.plan_date) }}</span>
                  <van-tag v-if="task.rework_of_task_id" type="danger" plain>补做</van-tag>
                </div>
              </div>
              <van-button size="small" round :type="task.status === 'overdue' ? 'warning' : 'primary'">
                填报
              </van-button>
            </article>
          </section>
        </template>
      </div>
    </van-pull-refresh>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { showFailToast } from 'vant'
import { tasksApi } from '../../api'
import { operationIcon } from '../../constants/status'
import { relativeDay, todayISO } from '../../utils/format'

const router = useRouter()
const tasks = ref([])
const loading = ref(true)
const refreshing = ref(false)

const groups = computed(() => {
  const today = todayISO()
  const open = tasks.value
    .filter((t) => ['pending', 'overdue'].includes(t.status))
    .sort((a, b) => a.plan_date.localeCompare(b.plan_date) || a.id - b.id)
  return {
    overdue: open.filter((t) => t.status === 'overdue' || t.plan_date < today),
    today: open.filter((t) => t.status !== 'overdue' && t.plan_date === today),
    upcoming: open.filter((t) => t.status !== 'overdue' && t.plan_date > today),
  }
})

const sections = computed(() => [
  { key: 'overdue', title: '已逾期', items: groups.value.overdue },
  { key: 'today', title: '今天', items: groups.value.today },
  { key: 'upcoming', title: '即将到来', items: groups.value.upcoming },
])

const total = computed(() => sections.value.reduce((sum, s) => sum + s.items.length, 0))

async function load() {
  try {
    tasks.value = await tasksApi.list()
  } catch (error) {
    showFailToast(error.message)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function open(task) {
  router.push(`/worker/submit/${task.id}`)
}

onMounted(load)
</script>

<style scoped>
.wt {
  padding: 0 12px 16px;
}

.wt__summary {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 1px;
  overflow: hidden;
  border-radius: var(--pc-radius-lg);
  background: var(--pc-border);
  box-shadow: var(--pc-shadow-lg);
}

.wt__stat {
  --tone: var(--pc-green-600);
  padding: 14px 8px;
  background: var(--pc-surface);
  text-align: center;
}

.wt__stat--amber {
  --tone: var(--pc-amber);
}

.wt__stat--sky {
  --tone: var(--pc-sky);
}

.wt__stat strong {
  display: block;
  color: var(--tone);
  font-size: 24px;
  font-variant-numeric: tabular-nums;
}

.wt__stat span {
  color: var(--pc-text-3);
  font-size: 12px;
}

.wt__list {
  min-height: 60vh;
  padding-top: 6px;
}

.wt__skeleton {
  margin-top: 16px;
  padding: 16px;
  border-radius: var(--pc-radius-lg);
  background: var(--pc-surface);
}

.wt__section h2 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 18px 4px 10px;
  font-size: 15px;
  color: var(--pc-text);
}

.wt__section h2::before {
  content: '';
  width: 4px;
  height: 14px;
  border-radius: 2px;
  background: var(--pc-green-600);
}

.wt__section h2.is-overdue::before {
  background: var(--pc-amber);
}

.wt__section h2.is-upcoming::before {
  background: var(--pc-sky);
}

.wt__section h2 small {
  color: var(--pc-text-3);
  font-weight: 400;
}

.task {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  padding: 14px;
  border: 1px solid var(--pc-border);
  border-radius: var(--pc-radius-lg);
  background: var(--pc-surface);
  cursor: pointer;
  transition: transform 0.1s;
}

.task:active {
  transform: scale(0.985);
}

.task--overdue {
  border-color: var(--pc-amber);
  background: linear-gradient(90deg, var(--pc-amber-bg), var(--pc-surface) 60%);
}

.task__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 46px;
  height: 46px;
  border-radius: 14px;
  background: var(--pc-green-50);
  font-size: 22px;
}

.task__body {
  flex: 1;
  min-width: 0;
}

.task__title {
  display: flex;
  gap: 8px;
  align-items: baseline;
}

.task__title strong {
  overflow: hidden;
  font-size: 16px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task__title span {
  flex: none;
  color: var(--pc-green-700);
  font-size: 14px;
}

.task__meta {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-top: 4px;
  color: var(--pc-text-3);
  font-size: 12px;
}
</style>
