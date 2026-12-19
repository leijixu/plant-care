<template>
  <div class="worker" :class="{ 'worker--tabbed': isTabPage }">
    <header v-if="isTabPage" class="worker__hero">
      <div class="worker__hero-top">
        <BrandMark light compact />
        <button class="worker__logout" type="button" @click="logout">退出</button>
      </div>
      <div class="worker__hello">
        <small>{{ todayText }}</small>
        <h1>{{ greetingText }}，{{ auth.user?.username }}</h1>
      </div>
    </header>

    <main class="worker__main">
      <router-view />
    </main>

    <van-tabbar v-if="isTabPage" route fixed placeholder safe-area-inset-bottom>
      <van-tabbar-item to="/worker/tasks" icon="todo-list-o">任务</van-tabbar-item>
      <van-tabbar-item to="/worker/ask" icon="chat-o">病害问答</van-tabbar-item>
    </van-tabbar>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { showConfirmDialog } from 'vant'
import 'vant/es/dialog/style'
import BrandMark from '../components/BrandMark.vue'
import { useAuthStore } from '../stores/auth'
import { greeting } from '../utils/format'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const isTabPage = computed(() => Boolean(route.meta.tab))
const greetingText = greeting()
const todayText = new Date().toLocaleDateString('zh-CN', {
  month: 'long',
  day: 'numeric',
  weekday: 'long',
})

async function logout() {
  try {
    await showConfirmDialog({ title: '退出登录', message: '确定退出当前账号？' })
  } catch {
    return
  }
  auth.logout()
  router.replace('/login')
}
</script>

<style scoped>
.worker {
  width: 100%;
  max-width: 560px;
  min-height: 100vh;
  margin: 0 auto;
  background: var(--pc-bg);
  overflow-x: hidden;
}

@media (min-width: 561px) {
  .worker {
    box-shadow: 0 0 0 1px var(--pc-border);
  }
}

.worker__hero {
  padding: 16px 18px 46px;
  background:
    radial-gradient(circle at 90% -20%, rgba(191, 227, 205, 0.35), transparent 55%),
    linear-gradient(150deg, var(--pc-green-700), var(--pc-green-900));
  color: #fff;
}

.worker__hero-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.worker__logout {
  padding: 6px 14px;
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
  font-size: 13px;
  cursor: pointer;
}

.worker__hello {
  margin-top: 18px;
}

.worker__hello small {
  color: rgba(255, 255, 255, 0.72);
  font-size: 13px;
}

.worker__hello h1 {
  margin: 4px 0 0;
  font-size: 22px;
  font-weight: 700;
}

.worker--tabbed .worker__main {
  margin-top: -30px;
}

.worker :deep(.van-tabbar) {
  max-width: 560px;
  left: 50%;
  transform: translateX(-50%);
  border-top: 1px solid var(--pc-border);
}
</style>
