<template>
  <div class="admin" :class="{ 'admin--collapsed': collapsed }">
    <aside class="admin__aside">
      <div class="admin__brand">
        <BrandMark :compact="collapsed" subtitle="运营端 · 调度端" />
      </div>

      <nav class="admin__nav">
        <section v-for="group in menuGroups" :key="group.name" class="admin__group">
          <div class="admin__group-title">{{ group.name }}</div>
          <router-link
            v-for="item in group.items"
            :key="item.path"
            :to="`/admin/${item.path}`"
            class="admin__link"
            active-class="is-active"
            :title="collapsed ? item.meta.title : undefined"
          >
            <el-icon :size="18"><component :is="item.meta.icon" /></el-icon>
            <span class="admin__link-text">{{ item.meta.title }}</span>
          </router-link>
        </section>
      </nav>

      <button class="admin__collapse" type="button" @click="collapsed = !collapsed">
        <el-icon :size="16"><component :is="collapsed ? Expand : Fold" /></el-icon>
        <span class="admin__link-text">收起菜单</span>
      </button>
    </aside>

    <div class="admin__body">
      <header class="admin__header">
        <div class="admin__crumb">
          <span class="pc-muted">{{ route.meta.group }}</span>
          <el-icon v-if="route.meta.group" class="pc-muted"><ArrowRight /></el-icon>
          <strong>{{ route.meta.title }}</strong>
        </div>
        <el-dropdown trigger="click" @command="onCommand">
          <button class="admin__user" type="button">
            <span class="admin__avatar">{{ initial }}</span>
            <span class="admin__user-text">
              <strong>{{ auth.user?.username }}</strong>
              <small>{{ roleLabel }}</small>
            </span>
            <el-icon><ArrowDown /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout" :icon="SwitchButton">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </header>

      <main class="admin__main">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, ArrowRight, Expand, Fold, SwitchButton } from '@element-plus/icons-vue'
import BrandMark from '../components/BrandMark.vue'
import { ROLE_LABELS } from '../constants/status'
import { adminRoutes } from '../router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const collapsed = ref(window.innerWidth < 960)

const menuGroups = computed(() => {
  const groups = []
  for (const item of adminRoutes) {
    let group = groups.find((g) => g.name === item.meta.group)
    if (!group) {
      group = { name: item.meta.group, items: [] }
      groups.push(group)
    }
    group.items.push(item)
  }
  return groups
})

const initial = computed(() => (auth.user?.username || '?').slice(0, 1).toUpperCase())
const roleLabel = computed(() => ROLE_LABELS[auth.user?.role] || auth.user?.role)

function onCommand(command) {
  if (command === 'logout') {
    auth.logout()
    router.replace('/login')
  }
}
</script>

<style scoped>
.admin {
  --aside-width: 232px;
  display: flex;
  min-height: 100vh;
}

.admin--collapsed {
  --aside-width: 72px;
}

/* ---------- 侧边栏 ---------- */
.admin__aside {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  flex: none;
  width: var(--aside-width);
  height: 100vh;
  padding: 18px 12px 12px;
  background: var(--pc-surface);
  border-right: 1px solid var(--pc-border);
  transition: width 0.2s ease;
  overflow: hidden;
}

.admin__brand {
  padding: 0 6px 18px;
  border-bottom: 1px dashed var(--pc-border);
}

.admin__brand :deep(.brand__text strong) {
  font-size: 15px;
}

.admin__nav {
  flex: 1;
  overflow-y: auto;
  padding-top: 6px;
}

.admin__group {
  margin-top: 14px;
}

.admin__group-title {
  padding: 0 12px 6px;
  font-size: 12px;
  color: var(--pc-text-3);
  letter-spacing: 1px;
  white-space: nowrap;
}

.admin--collapsed .admin__group-title {
  visibility: hidden;
  height: 6px;
  padding: 0;
}

.admin__link {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 40px;
  margin-bottom: 2px;
  padding: 0 14px;
  border-radius: 10px;
  color: var(--pc-text-2);
  font-size: 14px;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
}

.admin__link:hover {
  background: var(--pc-green-50);
  color: var(--pc-green-700);
}

.admin__link.is-active {
  background: var(--pc-green-100);
  color: var(--pc-green-700);
  font-weight: 600;
}

.admin__link .el-icon {
  flex: none;
}

.admin--collapsed .admin__link {
  justify-content: center;
  padding: 0;
}

.admin--collapsed .admin__link-text {
  display: none;
}

.admin__collapse {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--pc-text-3);
  font-size: 13px;
  cursor: pointer;
  white-space: nowrap;
}

.admin__collapse:hover {
  background: var(--pc-green-50);
  color: var(--pc-text-2);
}

.admin--collapsed .admin__collapse {
  justify-content: center;
  padding: 0;
}

/* ---------- 主体 ---------- */
.admin__body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.admin__header {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 60px;
  padding: 0 28px;
  background: rgba(245, 248, 244, 0.85);
  backdrop-filter: saturate(180%) blur(10px);
  border-bottom: 1px solid var(--pc-border);
}

.admin__crumb {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
}

.admin__user {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 8px 4px 4px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--pc-text-2);
  cursor: pointer;
}

.admin__user:hover {
  border-color: var(--pc-border);
  background: var(--pc-surface);
}

.admin__avatar {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--pc-green-600);
  color: #fff;
  font-weight: 600;
  font-size: 14px;
}

.admin__user-text {
  text-align: left;
  line-height: 1.2;
}

.admin__user-text strong {
  display: block;
  font-size: 13px;
  color: var(--pc-text);
}

.admin__user-text small {
  font-size: 12px;
  color: var(--pc-text-3);
}

.admin__main {
  flex: 1;
  width: 100%;
  max-width: 1400px;
  margin: 0 auto;
  padding: 28px;
}

@media (max-width: 640px) {
  .admin__header {
    padding: 0 16px;
  }
  .admin__user-text {
    display: none;
  }
  .admin__main {
    padding: 18px 14px;
  }
}
</style>
