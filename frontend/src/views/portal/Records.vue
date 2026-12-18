<template>
  <div>
    <h1 class="page-title">养护记录</h1>
    <p class="page-subtitle">工单、照片和存证校验；只返回本客户数据</p>

    <el-card shadow="never">
      <template #header>工单记录</template>
      <el-table :data="orders" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="task_id" label="任务" width="70" />
        <el-table-column prop="operation" label="作业" />
        <el-table-column prop="work_time" label="作业时间" width="220" />
        <el-table-column prop="status" label="状态" width="90" />
        <el-table-column label="操作" width="190">
          <template #default="{ row }">
            <el-button size="small" @click="viewPhotos(row)">照片</el-button>
            <el-button size="small" type="success" @click="verify(row)">校验存证</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never" class="settlement-card">
      <template #header>结算单</template>
      <el-table :data="settlements" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="period_start" label="开始" width="110" />
        <el-table-column prop="period_end" label="结束" width="110" />
        <el-table-column prop="amount" label="金额" width="100" />
        <el-table-column prop="task_count" label="任务数" width="90" />
        <el-table-column prop="status" label="状态" width="100" />
      </el-table>
    </el-card>

    <el-dialog v-model="photoDialog" title="现场照片" width="720px" @closed="clearPhotoUrls">
      <div v-if="!photoUrls.length" class="muted">该工单没有照片</div>
      <div class="photo-grid">
        <el-image v-for="url in photoUrls" :key="url" :src="url" fit="cover" class="photo" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiBlob, apiRequest } from '../../api/client'

const orders = ref([])
const settlements = ref([])
const photoDialog = ref(false)
const photoUrls = ref([])

async function load() {
  try {
    const [orderRows, settlementRows] = await Promise.all([
      apiRequest('/work-orders'),
      apiRequest('/settlements'),
    ])
    orders.value = orderRows
    settlements.value = settlementRows
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function verify(order) {
  try {
    const result = await apiRequest(`/evidence/WORK_ORDER/${order.id}/verify`, {
      method: 'POST',
    })
    const source = result.simulated ? '本地账本回执，非链上' : '链上已确认'
    const statusText = {
      confirmed: '已确认',
      pending: '待确认',
      failed: '写入失败待重试',
      manual: '需人工处理',
    }[result.evidence_status] || result.evidence_status
    if (result.consistent) ElMessage.success(`存证校验一致（${statusText} · ${source}）`)
    else ElMessage.error(`存证校验不一致（${statusText} · ${source}）`)
  } catch (error) {
    ElMessage.error(error.message)
  }
}

async function viewPhotos(order) {
  try {
    clearPhotoUrls()
    const rows = await apiRequest(`/work-orders/${order.id}/photos`)
    for (const photo of rows.photos) {
      const blob = await apiBlob(`/work-orders/${order.id}/photos/${photo.id}`)
      photoUrls.value.push(URL.createObjectURL(blob))
    }
    photoDialog.value = true
  } catch (error) {
    ElMessage.error(error.message)
  }
}

function clearPhotoUrls() {
  for (const url of photoUrls.value) URL.revokeObjectURL(url)
  photoUrls.value = []
}

onMounted(load)
</script>

<style scoped>
.settlement-card {
  margin-top: 18px;
}

.photo-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.photo {
  width: 100%;
  height: 150px;
  border-radius: 8px;
}

.muted {
  color: #9aa6b2;
}
</style>
