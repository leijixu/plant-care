<template>
  <div class="worker-shell">
    <van-nav-bar title="养护作业端" fixed placeholder>
      <template #left>
        <van-button size="small" plain @click="router.push('/worker/ask')">问答</van-button>
      </template>
      <template #right>
        <van-button size="small" plain @click="logout">退出</van-button>
      </template>
    </van-nav-bar>
    <div class="worker-user">当前：{{ auth.user?.username }}</div>
    <router-view />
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
.worker-shell {
  min-height: 100vh;
  width: 100%;
  max-width: 560px;
  margin: 0 auto;
  background: #f5f7f5;
  overflow-x: hidden;
}

.worker-user {
  padding: 10px 16px;
  color: #7a8798;
  font-size: 12px;
  background: #fff;
  border-bottom: 1px solid #eef2ef;
}
</style>
