<template>
  <div class="login">
    <section class="login__hero">
      <svg class="login__deco" viewBox="0 0 400 400" aria-hidden="true">
        <path d="M200 380c0-120 40-220 170-280-20 140-80 240-170 280Z" />
        <path d="M200 380c0-90-30-170-140-210 12 110 60 180 140 210Z" />
      </svg>

      <BrandMark light subtitle="Plant Care Management" />

      <div class="login__headline">
        <h1>让每一株绿植<br />都被按时照料</h1>
        <p>从养护方案到现场作业，从验收到摘要存证，一条链路闭环管理。</p>
      </div>

      <ol class="login__flow">
        <li v-for="(step, index) in flow" :key="step.title">
          <span class="login__flow-index">{{ index + 1 }}</span>
          <div>
            <strong>{{ step.title }}</strong>
            <small>{{ step.desc }}</small>
          </div>
        </li>
      </ol>
    </section>

    <section class="login__panel">
      <div class="login__card">
        <h2>欢迎登录</h2>
        <p class="pc-muted">运营、作业、客户三端共用入口，登录后按角色自动进入对应页面。</p>

        <el-alert
          v-if="expired"
          title="登录已过期，请重新登录"
          type="warning"
          show-icon
          :closable="false"
          class="login__alert"
        />

        <el-form :model="form" label-position="top" size="large" @submit.prevent="submit">
          <el-form-item label="用户名">
            <el-input v-model="form.username" placeholder="请输入用户名" :prefix-icon="User" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="请输入密码"
              :prefix-icon="Lock"
            />
          </el-form-item>
          <el-button type="primary" class="login__submit" :loading="loading" native-type="submit">
            登录
          </el-button>
        </el-form>

        <div class="login__demo">
          <div class="login__demo-title">
            <span>演示账号</span>
            <small>密码均为 demo-pass-123，点击快速填入</small>
          </div>
          <div class="login__demo-list">
            <button
              v-for="account in demoAccounts"
              :key="account.username"
              type="button"
              class="login__demo-chip"
              :class="{ 'is-active': form.username === account.username }"
              @click="form.username = account.username"
            >
              <strong>{{ account.label }}</strong>
              <small>{{ account.username }}</small>
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import BrandMark from '../components/BrandMark.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loading = ref(false)
const expired = route.query.expired === '1'
const form = reactive({ username: 'admin_demo', password: '' })

const flow = [
  { title: '方案派发', desc: '按品种制定周期，自动生成任务' },
  { title: '现场作业', desc: '手机填报用量、备注与照片' },
  { title: '验收存证', desc: '通过或退回补做，摘要防篡改' },
  { title: '客户查询', desc: '记录、照片、结算随时可查' },
]

const demoAccounts = [
  { label: '管理员', username: 'admin_demo' },
  { label: '调度员', username: 'dispatcher_demo' },
  { label: '养护人员', username: 'worker_demo' },
  { label: '客户', username: 'customer_demo' },
]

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
.login {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  min-height: 100vh;
  background: var(--pc-bg);
}

/* ---------- 左侧品牌区 ---------- */
.login__hero {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 40px;
  padding: 48px 56px;
  color: #fff;
  background:
    radial-gradient(circle at 15% 10%, rgba(191, 227, 205, 0.22), transparent 45%),
    linear-gradient(160deg, var(--pc-green-700) 0%, var(--pc-green-900) 100%);
  overflow: hidden;
}

.login__deco {
  position: absolute;
  right: -60px;
  bottom: -40px;
  width: 420px;
  opacity: 0.12;
  fill: #fff;
  pointer-events: none;
}

.login__headline h1 {
  margin: 0;
  font-size: 40px;
  line-height: 1.3;
  font-weight: 700;
  letter-spacing: 2px;
}

.login__headline p {
  max-width: 420px;
  margin: 18px 0 0;
  color: rgba(255, 255, 255, 0.75);
  font-size: 16px;
  line-height: 1.7;
}

.login__flow {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.login__flow li {
  display: flex;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: var(--pc-radius);
  background: rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(4px);
}

.login__flow-index {
  display: grid;
  place-items: center;
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.16);
  font-size: 13px;
  font-weight: 600;
}

.login__flow strong {
  display: block;
  font-size: 15px;
}

.login__flow small {
  display: block;
  margin-top: 4px;
  color: rgba(255, 255, 255, 0.68);
  font-size: 12px;
  line-height: 1.5;
}

/* ---------- 右侧表单 ---------- */
.login__panel {
  display: grid;
  place-items: center;
  padding: 40px 24px;
}

.login__card {
  width: min(420px, 100%);
}

.login__card h2 {
  margin: 0 0 8px;
  font-size: 28px;
}

.login__card > .pc-muted {
  margin: 0 0 28px;
  line-height: 1.6;
}

.login__alert {
  margin-bottom: 18px;
}

.login__submit {
  width: 100%;
  height: 46px;
  margin-top: 6px;
  font-size: 16px;
  letter-spacing: 4px;
}

.login__demo {
  margin-top: 32px;
  padding-top: 22px;
  border-top: 1px dashed var(--pc-border-strong);
}

.login__demo-title {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
  margin-bottom: 12px;
  font-size: 14px;
  font-weight: 600;
}

.login__demo-title small {
  color: var(--pc-text-3);
  font-weight: 400;
  font-size: 12px;
}

.login__demo-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.login__demo-chip {
  padding: 10px 12px;
  border: 1px solid var(--pc-border);
  border-radius: 10px;
  background: var(--pc-surface);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}

.login__demo-chip:hover {
  border-color: var(--pc-green-200);
}

.login__demo-chip.is-active {
  border-color: var(--pc-green-500);
  background: var(--pc-green-50);
}

.login__demo-chip strong {
  display: block;
  font-size: 13px;
  color: var(--pc-text);
}

.login__demo-chip small {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  color: var(--pc-text-3);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

@media (max-width: 900px) {
  .login {
    grid-template-columns: 1fr;
  }
  .login__hero {
    gap: 24px;
    padding: 28px 24px 32px;
  }
  .login__headline h1 {
    font-size: 28px;
  }
  .login__headline p {
    font-size: 14px;
  }
  .login__flow {
    display: none;
  }
  .login__panel {
    padding: 32px 20px 48px;
  }
}
</style>
