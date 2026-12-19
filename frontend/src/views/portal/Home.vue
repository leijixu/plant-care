<template>
  <div v-loading="loading">
    <section class="hero">
      <div>
        <small>{{ todayText }}</small>
        <h1>{{ greetingText }}，{{ auth.user?.username }}</h1>
        <p>您名下共有 <strong>{{ sites.length }}</strong> 个养护点位、<strong>{{ stats.plant_total ?? 0 }}</strong> 株植物。</p>
      </div>
      <router-link to="/portal/records" class="hero__link">
        查看养护记录 <el-icon><ArrowRight /></el-icon>
      </router-link>
    </section>

    <div class="pc-grid-4">
      <StatCard label="养护点位" :value="stats.site_count" unit="个" :icon="Location" tone="sky" />
      <StatCard label="植株总量" :value="stats.plant_total" unit="株" :icon="Sunny" tone="sky" />
      <StatCard
        label="任务完成率"
        :value="stats.task_completion_rate"
        unit="%"
        :percent="stats.task_completion_rate"
        :note="`已完成 ${stats.task_completed ?? 0} / ${stats.task_total ?? 0} 次养护`"
        :icon="Finished"
      />
      <StatCard
        label="植物存活率"
        :value="stats.plant_survival_rate"
        unit="%"
        :percent="stats.plant_survival_rate"
        :note="`存活 ${stats.plant_alive ?? 0} / ${stats.plant_total ?? 0} 株`"
        :icon="Sunny"
      />
    </div>

    <h2 class="section-title">我的点位</h2>
    <el-empty v-if="!loading && !sites.length" description="暂无点位" :image-size="80" />
    <div class="sites">
      <article v-for="site in sites" :key="site.id" class="site pc-card">
        <header>
          <span class="site__icon"><el-icon :size="18"><Location /></el-icon></span>
          <div>
            <strong>{{ site.name }}</strong>
            <small>{{ plantsOf(site.id).length }} 条台账 · {{ quantityOf(site.id) }} 株</small>
          </div>
        </header>
        <ul v-if="plantsOf(site.id).length">
          <li v-for="plant in plantsOf(site.id)" :key="plant.id">
            <span class="site__plant">🪴 {{ plant.species }}</span>
            <span class="pc-muted">{{ plant.position || '' }}</span>
            <span class="site__qty">× {{ plant.quantity }}</span>
            <StatusTag kind="plant" :value="plant.status" />
          </li>
        </ul>
        <p v-else class="pc-muted site__empty">该点位暂无植株</p>
      </article>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowRight, Finished, Location, Sunny } from '@element-plus/icons-vue'
import StatCard from '../../components/StatCard.vue'
import StatusTag from '../../components/StatusTag.vue'
import { plantsApi, sitesApi, statisticsApi } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { greeting } from '../../utils/format'

const auth = useAuthStore()
const greetingText = greeting()
const todayText = new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
const loading = ref(false)
const stats = ref({})
const sites = ref([])
const plants = ref([])

function plantsOf(siteId) {
  return plants.value.filter((p) => p.site_id === siteId)
}

function quantityOf(siteId) {
  return plantsOf(siteId).reduce((sum, p) => sum + (p.quantity || 0), 0)
}

async function load() {
  loading.value = true
  try {
    ;[stats.value, sites.value, plants.value] = await Promise.all([
      statisticsApi.summary(),
      sitesApi.list(),
      plantsApi.list(),
    ])
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hero {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 20px;
  padding: 28px 30px;
  border-radius: var(--pc-radius-lg);
  color: #fff;
  background:
    radial-gradient(circle at 85% 0%, rgba(191, 227, 205, 0.3), transparent 50%),
    linear-gradient(150deg, var(--pc-green-700), var(--pc-green-900));
  overflow: hidden;
}

.hero small {
  color: rgba(255, 255, 255, 0.72);
}

.hero h1 {
  margin: 6px 0 8px;
  font-size: 26px;
}

.hero p {
  margin: 0;
  color: rgba(255, 255, 255, 0.85);
}

.hero p strong {
  color: #fff;
  font-size: 18px;
}

.hero__link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 8px 16px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
  font-size: 14px;
  text-decoration: none;
}

.hero__link:hover {
  background: rgba(255, 255, 255, 0.24);
}

.section-title {
  margin: 28px 0 14px;
  font-size: 18px;
}

.sites {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 16px;
}

.site {
  padding: 18px 20px;
}

.site header {
  display: flex;
  gap: 12px;
  align-items: center;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--pc-border);
}

.site__icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--pc-sky-bg);
  color: var(--pc-sky);
}

.site header strong {
  display: block;
  font-size: 16px;
}

.site header small {
  color: var(--pc-text-3);
  font-size: 12px;
}

.site ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.site li {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px 0;
  border-bottom: 1px dashed var(--pc-border);
  font-size: 14px;
}

.site li:last-child {
  border-bottom: 0;
}

.site__plant {
  font-weight: 500;
}

.site__qty {
  margin-left: auto;
  color: var(--pc-text-2);
  font-variant-numeric: tabular-nums;
}

.site__empty {
  margin: 14px 0 0;
}
</style>
