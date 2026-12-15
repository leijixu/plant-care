<template>
  <el-container class="admin-shell">
    <el-aside width="224px" class="admin-aside">
      <div class="brand">
        <span class="brand-leaf">🌿</span>
        <div>
          <strong>植物养护</strong>
          <small>运营端 / 调度端</small>
        </div>
      </div>
      <el-menu :default-active="$route.path" router class="admin-menu">
        <el-menu-item index="/admin/dashboard">概览</el-menu-item>
        <el-menu-item index="/admin/customers">客户</el-menu-item>
        <el-menu-item index="/admin/sites">点位</el-menu-item>
        <el-menu-item index="/admin/plants">植株</el-menu-item>
        <el-menu-item index="/admin/plans">养护方案</el-menu-item>
        <el-menu-item index="/admin/tasks">周期任务</el-menu-item>
        <el-menu-item index="/admin/work-orders">工单 / 验收</el-menu-item>
        <el-menu-item index="/admin/knowledge">病害知识库</el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="admin-header">
        <div class="header-title">植物养护管理系统</div>
        <div class="header-user">
          <el-tag effect="plain">{{ auth.user?.role }}</el-tag>
          <span>{{ auth.user?.username }}</span>
          <el-button link type="danger" @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main class="admin-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

function logout() {
  auth.logout()
  router.replace('/login')
}
</script>

<style scoped>
.admin-shell {
  min-height: 100vh;
}

.admin-aside {
  background: #10291f;
  color: #d9efe4;
  padding: 18px 14px;
}

.brand {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px 12px 24px;
}

.brand-leaf {
  font-size: 30px;
}

.brand strong,
.brand small {
  display: block;
}

.brand strong {
  font-size: 18px;
}

.brand small {
  margin-top: 4px;
  color: #88aa99;
  font-size: 11px;
}

.admin-menu {
  border: 0;
  background: transparent;
}

.admin-menu :deep(.el-menu-item) {
  color: #b8d4c6;
  border-radius: 10px;
  margin-bottom: 6px;
}

.admin-menu :deep(.el-menu-item:hover) {
  background: #1a3b2c;
}

.admin-menu :deep(.el-menu-item.is-active) {
  background: #2b6b4d;
  color: #fff;
}

.admin-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #fff;
  border-bottom: 1px solid #e4ece7;
}

.header-title {
  font-weight: 700;
  font-size: 18px;
}

.header-user {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #506257;
}

.admin-main {
  padding: 24px;
  background: #f4f7f5;
}
</style>
