<template>
  <div class="portal">
    <header class="portal__header">
      <div class="portal__bar">
        <BrandMark subtitle="客户服务门户" />
        <nav class="portal__nav">
          <router-link
            v-for="item in nav"
            :key="item.to"
            :to="item.to"
            class="portal__link"
            active-class="is-active"
          >
            <el-icon :size="16"><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </router-link>
        </nav>
        <div class="portal__user">
          <span class="portal__avatar">{{ initial }}</span>
          <span class="portal__name">{{ auth.user?.username }}</span>
          <el-button text size="small" :icon="SwitchButton" @click="logout">退出</el-button>
        </div>
      </div>
    </header>
    <main class="portal__main">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ChatDotRound, House, Tickets, SwitchButton } from '@element-plus/icons-vue'
import BrandMark from '../components/BrandMark.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const nav = [
  { to: '/portal/home', label: '我的概览', icon: House },
  { to: '/portal/records', label: '养护记录', icon: Tickets },
  { to: '/portal/ask', label: '病害问答', icon: ChatDotRound },
]

const initial = computed(() => (auth.user?.username || '?').slice(0, 1).toUpperCase())

function logout() {
  auth.logout()
  router.replace('/login')
}
</script>

<style scoped>
.portal {
  min-height: 100vh;
}

.portal__header {
  position: sticky;
  top: 0;
  z-index: 10;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: saturate(180%) blur(10px);
  border-bottom: 1px solid var(--pc-border);
}

.portal__bar {
  display: flex;
  align-items: center;
  gap: 32px;
  max-width: 1180px;
  height: 64px;
  margin: 0 auto;
  padding: 0 24px;
}

.portal__nav {
  display: flex;
  flex: 1;
  gap: 4px;
  height: 100%;
}

.portal__link {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 14px;
  color: var(--pc-text-2);
  font-size: 14px;
  text-decoration: none;
  white-space: nowrap;
}

.portal__link:hover {
  color: var(--pc-green-700);
}

.portal__link.is-active {
  color: var(--pc-green-700);
  font-weight: 600;
}

.portal__link.is-active::after {
  content: '';
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 0;
  height: 3px;
  border-radius: 3px 3px 0 0;
  background: var(--pc-green-600);
}

.portal__user {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--pc-text-2);
  font-size: 13px;
}

.portal__avatar {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--pc-green-100);
  color: var(--pc-green-700);
  font-weight: 600;
}

.portal__main {
  max-width: 1180px;
  margin: 0 auto;
  padding: 28px 24px 48px;
}

@media (max-width: 820px) {
  .portal__bar {
    flex-wrap: wrap;
    gap: 0 12px;
    height: auto;
    padding: 10px 16px 0;
  }
  .portal__bar :deep(.brand__text small),
  .portal__name {
    display: none;
  }
  .portal__user {
    margin-left: auto;
  }
  .portal__nav {
    order: 3;
    flex-basis: 100%;
    height: 44px;
    overflow-x: auto;
  }
  .portal__main {
    padding: 20px 14px 40px;
  }
}
</style>
