<template>
  <div class="worker-page">
    <div class="worker-heading">
      <h1>我的任务</h1>
      <van-tag plain type="primary">{{ tasks.length }} 条</van-tag>
    </div>

    <van-empty v-if="!loading && tasks.length === 0" description="今天没有待执行任务" />

    <van-cell-group v-for="task in tasks" :key="task.id" class="task-cell">
      <van-cell
        :title="`#${task.id} · ${task.operation}`"
        :label="`计划日期 ${task.plan_date} · 植株 ${task.plant_id} · ${task.status}`"
      />
      <div class="task-actions">
        <van-button size="small" type="primary" block @click="submitTask(task)">去填报</van-button>
      </div>
    </van-cell-group>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { showFailToast } from 'vant'
import { apiRequest } from '../../api/client'

const router = useRouter()
const tasks = ref([])
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    const rows = await apiRequest('/tasks')
    tasks.value = rows.filter((task) => ['pending', 'overdue'].includes(task.status))
  } catch (error) {
    showFailToast(error.message)
  } finally {
    loading.value = false
  }
}

function submitTask(task) {
  router.push(`/worker/submit/${task.id}`)
}

onMounted(load)
</script>

<style scoped>
.worker-page {
  padding: 14px;
  width: 100%;
  max-width: 100%;
  overflow-x: hidden;
}

.worker-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin: 4px 4px 14px;
}

.worker-heading h1 {
  margin: 0;
  font-size: 22px;
}

.task-cell {
  margin: 0 0 12px;
  width: 100%;
  max-width: 100%;
  overflow: hidden;
  border-radius: 12px;
  background: #fff;
  box-sizing: border-box;
}

.task-cell :deep(.van-cell) {
  padding: 14px 16px;
  overflow: hidden;
}

.task-cell :deep(.van-cell__title) {
  min-width: 0;
}

.task-cell :deep(.van-cell__label) {
  white-space: normal;
  word-break: break-word;
}

.task-actions {
  padding: 0 16px 14px;
}

.task-actions :deep(.van-button) {
  width: 100%;
}
</style>
