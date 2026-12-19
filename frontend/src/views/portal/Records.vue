<template>
  <div>
    <PageHeader title="养护记录" subtitle="每一次上门养护的记录、现场照片与防篡改校验">
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </PageHeader>

    <el-tabs v-model="tab" class="records-tabs">
      <el-tab-pane :label="`养护工单 (${orders.length})`" name="orders">
        <el-card shadow="never" class="pc-card">
          <el-table v-loading="loading" :data="orders">
            <el-table-column label="作业时间" width="170">
              <template #default="{ row }">{{ formatDateTime(row.work_time) }}</template>
            </el-table-column>
            <el-table-column label="作业内容" min-width="200">
              <template #default="{ row }">
                {{ operationIcon(row.operation) }} <strong>{{ row.operation }}</strong> · {{ row.dosage }}
                <span class="pc-sub">工单 #{{ row.id }}{{ row.remark ? ` · ${row.remark}` : '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }"><StatusTag kind="order" :value="row.status" /></template>
            </el-table-column>
            <el-table-column label="存证校验" width="200">
              <template #default="{ row }">
                <template v-if="verifyResults[row.id]">
                  <el-tag :type="verifyResults[row.id].consistent ? 'success' : 'danger'" size="small">
                    {{ verifyResults[row.id].consistent ? '✓ 记录未被篡改' : '✗ 记录与存证不一致' }}
                  </el-tag>
                  <span class="pc-sub">{{ verifyResults[row.id].detail }}</span>
                </template>
                <el-button
                  v-else
                  size="small"
                  :icon="Lock"
                  :loading="verifying === row.id"
                  @click="verify(row)"
                >
                  校验
                </el-button>
              </template>
            </el-table-column>
            <el-table-column label="照片" width="90" align="right">
              <template #default="{ row }">
                <el-button link type="primary" :icon="Picture" @click="photoOrder = row">查看</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="还没有养护记录" :image-size="80" />
            </template>
          </el-table>
        </el-card>
      </el-tab-pane>

      <el-tab-pane :label="`结算单 (${settlements.length})`" name="settlements">
        <el-card shadow="never" class="pc-card">
          <el-table v-loading="loading" :data="settlements">
            <el-table-column label="结算周期" min-width="220">
              <template #default="{ row }">
                <strong>{{ row.period_start }} ~ {{ row.period_end }}</strong>
                <span class="pc-sub">结算单 #{{ row.id }}</span>
              </template>
            </el-table-column>
            <el-table-column label="养护次数" width="120" align="center">
              <template #default="{ row }">{{ row.task_count }} 次</template>
            </el-table-column>
            <el-table-column label="金额" width="160" align="right">
              <template #default="{ row }"><strong class="money">{{ formatMoney(row.amount) }}</strong></template>
            </el-table-column>
            <el-table-column label="状态" width="120" align="center">
              <template #default="{ row }"><StatusTag kind="settlement" :value="row.status" /></template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无结算单" :image-size="80" />
            </template>
          </el-table>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <el-dialog
      :model-value="Boolean(photoOrder)"
      :title="photoOrder ? `工单 #${photoOrder.id} 现场照片` : ''"
      width="min(720px, 94vw)"
      @update:model-value="photoOrder = null"
    >
      <OrderPhotos v-if="photoOrder" :order-id="photoOrder.id" />
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Lock, Picture, Refresh } from '@element-plus/icons-vue'
import OrderPhotos from '../../components/OrderPhotos.vue'
import PageHeader from '../../components/PageHeader.vue'
import StatusTag from '../../components/StatusTag.vue'
import { evidenceApi, settlementsApi, workOrdersApi } from '../../api'
import { operationIcon, statusMeta } from '../../constants/status'
import { formatDateTime, formatMoney } from '../../utils/format'

const tab = ref('orders')
const loading = ref(false)
const orders = ref([])
const settlements = ref([])
const photoOrder = ref(null)
const verifying = ref(null)
const verifyResults = reactive({})

async function load() {
  loading.value = true
  try {
    const [orderRows, settlementRows] = await Promise.all([workOrdersApi.list(), settlementsApi.list()])
    orders.value = orderRows.sort((a, b) => b.id - a.id)
    settlements.value = settlementRows
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    loading.value = false
  }
}

async function verify(order) {
  verifying.value = order.id
  try {
    const result = await evidenceApi.verify('WORK_ORDER', order.id)
    const source = result.simulated ? '本地账本回执，非链上' : '链上已确认'
    verifyResults[order.id] = {
      consistent: result.consistent,
      detail: `${statusMeta('evidence', result.evidence_status).label} · ${source}`,
    }
  } catch (error) {
    ElMessage.error(error.message)
  } finally {
    verifying.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.records-tabs :deep(.el-tabs__item) {
  font-size: 15px;
}

.records-tabs :deep(.el-tabs__nav-wrap::after) {
  height: 1px;
  background: var(--pc-border);
}

.money {
  font-variant-numeric: tabular-nums;
}
</style>
