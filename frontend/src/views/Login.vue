<template>
  <div class="login-page">
    <div class="login-brand">
      <div class="leaf">🌿</div>
      <h1>植物养护管理系统</h1>
      <p>方案派发 · 现场作业 · 验收存证 · 客户查询</p>
    </div>

    <el-card class="login-card" shadow="never">
      <h2>登录</h2>
      <p class="hint">三类入口共用登录，登录后按角色自动跳转。</p>
      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <el-form-item label="用户名">
          <el-input v-model="form.username" placeholder="admin_demo" size="large" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="demo-pass-123"
            size="large"
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-button type="primary" size="large" class="login-button" :loading="loading" @click="submit">
          进入系统
        </el-button>
      </el-form>
      <div class="demo-accounts">
        <div>演示账号（密码均为 demo-pass-123）：</div>
        <code>admin_demo</code>
        <code>dispatcher_demo</code>
        <code>worker_demo</code>
        <code>customer_demo</code>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loading = ref(false)
const form = reactive({ username: 'admin_demo', password: '' })

async function submit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    ElMessage.success('登录成功')
    router.replace(String(route.query.redirect || auth.homePath))
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  background: linear-gradient(135deg, #eaf5ee 0%, #f7fbf8 55%, #eef4ff 100%);
}

.login-brand {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 8vw;
}

.leaf {
  font-size: 64px;
}

.login-brand h1 {
  margin: 18px 0 10px;
  font-size: 42px;
  letter-spacing: 2px;
}

.login-brand p {
  color: #6d7d72;
  font-size: 17px;
}

.login-card {
  align-self: center;
  width: min(420px, 86vw);
  justify-self: center;
  border-radius: 18px;
  border: 1px solid #dce9df;
}

.login-card h2 {
  margin: 0 0 8px;
}

.hint {
  color: #7a8798;
  margin: 0 0 22px;
  font-size: 13px;
}

.login-button {
  width: 100%;
  margin-top: 4px;
}

.demo-accounts {
  margin-top: 22px;
  color: #7a8798;
  font-size: 12px;
  line-height: 2;
}

.demo-accounts code {
  display: inline-block;
  margin-right: 8px;
  padding: 2px 6px;
  border-radius: 6px;
  background: #f0f6f2;
  color: #2f6b4f;
}

@media (max-width: 900px) {
  .login-page {
    grid-template-columns: 1fr;
  }
  .login-brand {
    padding: 48px 28px 12px;
    text-align: center;
  }
  .login-brand h1 {
    font-size: 30px;
  }
  .leaf {
    font-size: 48px;
  }
  .login-card {
    margin-bottom: 48px;
  }
}
</style>
