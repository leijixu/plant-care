<template>
  <div class="portal-shell">
    <header class="portal-header">
      <div class="portal-brand">
        <span>🌿</span>
        <strong>植物养护客户查询</strong>
      </div>
      <el-menu mode="horizontal" :default-active="$route.path" router class="portal-menu">
        <el-menu-item index="/portal/home">我的概览</el-menu-item>
        <el-menu-item index="/portal/records">养护记录</el-menu-item>
        <el-menu-item index="/portal/ask">病害问答</el-menu-item>
      </el-menu>
      <div class="portal-user">
        <span>{{ auth.user?.username }}</span>
        <el-button link type="danger" @click="logout">退出</el-button>
      </div>
    </header>
    <main class="portal-main">
      <router-view />
    </main>
  </div>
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
.portal-shell {
  min-height: 100vh;
  background: #f4f7f5;
}

.portal-header {
  display: flex;
  align-items: center;
  gap: 28px;
  padding: 0 28px;
  background: #fff;
  border-bottom: 1px solid #e4ece7;
}

.portal-brand {
  display: flex;
  gap: 10px;
  align-items: center;
  white-space: nowrap;
  color: #245c44;
}

.portal-brand span {
  font-size: 28px;
}

.portal-menu {
  flex: 1;
  border-bottom: 0;
}

.portal-user {
  display: flex;
  gap: 10px;
  align-items: center;
  color: #5c6e63;
}

.portal-main {
  max-width: 1180px;
  margin: 0 auto;
  padding: 26px;
}
</style>
