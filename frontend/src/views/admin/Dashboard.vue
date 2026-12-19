<template>
  <div v-loading="loading">
    <PageHeader :title="`${greetingText}，${auth.user?.username}`" subtitle="今天的养护运营情况一览">
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </PageHeader>

    <div class="pc-grid-4">
      <StatCard label="客户" :value="stats.customer_count" unit="家" :icon="OfficeBuilding" tone="sky" />
      <StatCard label="点位" :value="stats.site_count" unit="个" :icon="Location" tone="sky" />
      <StatCard
        label="任务完成率"
        :value="stats.task_completion_rate"
        unit="%"
        :percent="stats.task_completion_rate"
        :note="`已完成 ${stats.task_completed ?? 0} / 共 ${stats.task_total ?? 0} 条`"
        :icon="Finished"
      />
      <StatCard
        label="植物存活率"
        :value="stats.plant_survival_rate"
        unit="%"
        :percent="stats.plant_survival_rate"
        :note="`存活 ${stats.plant_alive ?? 0} / 共 ${stats.plant_total ?? 0} 株`"
        :icon="Sunny"
      />
    </div>

    <div class="todo">
      <router-link to="/admin/tasks?status=overdue" class="todo__item todo__item--amber">
        <span class="todo__num">{{ overdueCount }}</span>
        <span class="todo__text">
          <strong>逾期任务</strong>
          <small>计划日期已过仍未执行</small>
        </span>
        <el-icon><ArrowRight /></el-icon>
      </router-link>
      <router-link to="/admin/tasks?status=pending" class="todo__item todo__item--green">
        <span class="todo__num">{{ todayCount }}</span>
        <span class="todo__text">
          <strong>今日待执行</strong>
          <small>计划在今天完成的任务</small>
        </span>
        <el-icon><ArrowRight /></el-icon>
      </router-link>
      <router-link to="/admin/work-orders" class="todo__item todo__item--sky">
        <span class="todo__num">{{ awaitingCount }}</span>
        <span class="todo__text">
          <strong>待验收工单</strong>
          <small>养护人员已提交，等待验收</small>
        </span>
        <el-icon><ArrowRight /></el-icon>
      </router-link>
    </div>

    <div class="pc-grid-2">
      <el-card shadow="never" class="pc-card">
        <template #header>
          <div class="card-head">
            <span>近期任务</span>
            <router-link to="/admin/tasks" class="card-more">全部任务</router-link>
          </div>
        </template>
        <el-empty v-if="!recentTasks.length" description="暂无任务" :image-size="80" />
        <ul v-else class="feed">
          <li v-for="task in recentTasks" :key="task.id">
            <span class="feed__icon">{{ operationIcon(task.operation) }}</span>
            <div class="feed__body">
              <strong>{{ task.species || `植株 #${task.plant_id}` }} · {{ task.operation }}</strong>
              <small>{{ task.plan_date }}（{{ relativeDay(task.plan_date) }}）· {{ workerName(task.assignee_id) }}</small>
            </div>
            <StatusTag kind="task" :value="task.status" />
          </li>
        </ul>
      </el-card>

      <el-card shadow="never" class="pc-card">
        <template #header>
          <div class="card-head">
            <span>最新工单</span>
            <router-link to="/admin/work-orders" class="card-more">去验收</router-link>
          </div>
        </template>
        <el-empty v-if="!recentOrders.length" description="暂无工单" :image-size="80" />
        <ul v-else class="feed">
          <li v-for="order in recentOrders" :key="order.id">
            <span class="feed__icon">{{ operationIcon(order.operation) }}</span>
            <div class="feed__body">
              <strong>工单 #{{ order.id }} · {{ order.operation }} {{ order.dosage }}</strong>
              <small>{{ workerName(order.worker_id) }} · {{ formatDateTime(order.work_time) }}</small>
            </div>
            <StatusTag kind="order" :value="order.status" />
          </li>
        </ul>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowRight, Finished, Location, OfficeBuilding, Refresh, Sunny } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import StatCard from '../../components/StatCard.vue'
import StatusTag from '../../components/StatusTag.vue'
import { statisticsApi, tasksApi, usersApi, workOrdersApi } from '../../api'
import { operationIcon } from '../../constants/status'
import { useAuthStore } from '../../stores/auth'
import { byId, formatDateTime, greeting, relativeDay, todayISO } from '../../utils/format'

const auth = useAuthStore()
const greetingText = greeting()
const loading = ref(false)
const stats = ref({})
const tasks = ref([])
const orders = ref([])
const workers = ref(new Map())

const today = todayISO()
const overdueCount = computed(() => tasks.value.filter((t) => t.status === 'overdue').length)
const todayCount = computed(
  () => tasks.value.filter((t) => t.status === 'pending' && t.plan_date === today).length,
)
const awaitingCount = computed(() => orders.value.filter((o) => o.status === 'submitted').length)

const recentTasks = computed(() =>
  [...tasks.value].sort((a, b) => b.plan_date.localeCompare(a.plan_date) || b.id - a.id).slice(0, 6),
)
const recentOrders = computed(() => [...orders.value].sort((a, b) => b.id - a.id).slice(0, 6))

function workerName(id) {
  return workers.value.get(id)?.username || `人员 #${id}`
}

async function load() {
  loading.value = true
  try {
    const [s, t, o, w] = await Promise.all([
      statisticsApi.summary(),
      tasksApi.list(),
      workOrdersApi.list(),
      usersApi.list('worker'),
    ])
    stats.value = s
    tasks.value = t
    orders.value = o
    workers.value = byId(w)
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.todo {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin: 16px 0;
}

.todo__item {
  --tone: var(--pc-green-600);
  --tone-bg: var(--pc-green-50);
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
  border: 1px solid var(--pc-border);
  border-left: 4px solid var(--tone);
  border-radius: var(--pc-radius);
  background: var(--pc-surface);
  color: var(--pc-text-3);
  text-decoration: none;
  transition: box-shadow 0.15s, transform 0.15s;
}

.todo__item:hover {
  box-shadow: var(--pc-shadow-lg);
  transform: translateY(-1px);
}

.todo__item--amber {
  --tone: var(--pc-amber);
  --tone-bg: var(--pc-amber-bg);
}

.todo__item--sky {
  --tone: var(--pc-sky);
  --tone-bg: var(--pc-sky-bg);
}

.todo__num {
  display: grid;
  place-items: center;
  min-width: 46px;
  height: 46px;
  padding: 0 8px;
  border-radius: 12px;
  background: var(--tone-bg);
  color: var(--tone);
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.todo__text {
  flex: 1;
  min-width: 0;
}

.todo__text strong {
  display: block;
  color: var(--pc-text);
  font-size: 15px;
}

.todo__text small {
  display: block;
  margin-top: 2px;
  font-size: 12px;
}

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-more {
  color: var(--pc-green-600);
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
}

.feed {
  margin: 0;
  padding: 0;
  list-style: none;
}

.feed li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 0;
  border-bottom: 1px solid var(--pc-border);
}

.feed li:last-child {
  border-bottom: 0;
}

.feed__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--pc-green-50);
  font-size: 17px;
}

.feed__body {
  flex: 1;
  min-width: 0;
}

.feed__body strong {
  display: block;
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.feed__body small {
  display: block;
  margin-top: 3px;
  color: var(--pc-text-3);
  font-size: 12px;
}

@media (max-width: 900px) {
  .todo {
    grid-template-columns: 1fr;
  }
}
</style>
