<template>
  <div class="ws">
    <van-nav-bar title="作业填报" left-text="返回" left-arrow fixed placeholder @click-left="$router.back()" />

    <section v-if="task" class="ws__task">
      <span class="ws__task-icon">{{ operationIcon(task.operation) }}</span>
      <div>
        <strong>{{ task.species || `植株 #${task.plant_id}` }} · {{ task.operation }}</strong>
        <small>计划 {{ task.plan_date }}（{{ relativeDay(task.plan_date) }}）· 任务 #{{ task.id }}</small>
      </div>
      <van-tag v-if="task.status === 'overdue'" type="warning" class="ws__task-tag">已逾期</van-tag>
    </section>

    <section class="ws__card">
      <h3>作业类型</h3>
      <div class="ws__ops">
        <button
          v-for="op in OPERATIONS"
          :key="op.value"
          type="button"
          class="ws__op"
          :class="{ 'is-active': form.operation === op.value }"
          @click="form.operation = op.value"
        >
          <span>{{ op.icon }}</span>{{ op.value }}
        </button>
      </div>

      <h3>用量 <em>*</em></h3>
      <van-field v-model="form.dosage" placeholder="例如 2L / 50g" maxlength="64" class="ws__field" clearable />
      <div class="ws__presets">
        <button v-for="p in dosagePresets" :key="p" type="button" @click="form.dosage = p">{{ p }}</button>
      </div>
    </section>

    <section class="ws__card">
      <h3>现场照片 <small>1–5 张 JPG/PNG，单张 ≤ 5MB</small></h3>
      <van-uploader
        v-model="photos"
        :max-count="5"
        :max-size="5 * 1024 * 1024"
        accept="image/jpeg,image/png"
        multiple
        @oversize="onOversize"
      />
    </section>

    <section class="ws__card">
      <h3>异常与备注</h3>
      <van-field
        v-model="diseaseName"
        is-link
        readonly
        placeholder="发现病害？从知识库选择（可选）"
        class="ws__field"
        @click="openDiseasePicker"
      >
        <template #button>
          <van-button v-if="diseaseName" size="mini" plain @click.stop="clearDisease">清除</van-button>
        </template>
      </van-field>
      <van-field
        v-model="form.remark"
        type="textarea"
        rows="3"
        autosize
        maxlength="500"
        show-word-limit
        placeholder="现场情况、异常说明"
        class="ws__field ws__field--area"
      />
    </section>

    <div class="ws__bar">
      <van-button type="primary" block round :loading="loading" loading-text="提交中…" @click="submit">
        提交工单
      </van-button>
    </div>

    <van-popup v-model:show="showDiseasePicker" position="bottom" round>
      <van-picker
        title="选择关联病害"
        :columns="diseaseColumns"
        @confirm="onDiseaseConfirm"
        @cancel="showDiseasePicker = false"
      />
    </van-popup>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { showDialog, showFailToast, showSuccessToast, showToast } from 'vant'
import 'vant/es/dialog/style'
import { diseaseKbApi, tasksApi, workOrdersApi } from '../../api'
import { OPERATIONS, operationIcon } from '../../constants/status'
import { relativeDay } from '../../utils/format'

const route = useRoute()
const router = useRouter()
const taskId = Number(route.params.taskId)
const task = ref(null)
const photos = ref([])
const loading = ref(false)
const diseaseName = ref('')
const diseaseColumns = ref([])
const showDiseasePicker = ref(false)
const form = reactive({
  operation: '浇水',
  dosage: '',
  remark: '',
  disease_id: null,
})

const DOSAGE_PRESETS = {
  浇水: ['500ml', '1L', '2L'],
  施肥: ['10g', '30g', '50g'],
  修剪: ['少量', '适量'],
  除虫: ['喷洒 1 次', '喷洒 2 次'],
}
const dosagePresets = computed(() => DOSAGE_PRESETS[form.operation] || [])

async function loadTask() {
  try {
    const tasks = await tasksApi.list()
    task.value = tasks.find((item) => item.id === taskId) || null
    if (!task.value) return
    form.operation = task.value.operation
    const rows = await diseaseKbApi.list('enabled')
    diseaseColumns.value = rows
      .filter((row) => row.species === task.value.species)
      .map((row) => ({ text: row.name, value: row.id }))
  } catch (error) {
    showFailToast(error.message)
  }
}

function openDiseasePicker() {
  if (!diseaseColumns.value.length) {
    showToast('知识库中暂无该品种的病害条目')
    return
  }
  showDiseasePicker.value = true
}

function onDiseaseConfirm({ selectedOptions }) {
  const option = selectedOptions?.[0]
  if (!option) return
  form.disease_id = option.value
  diseaseName.value = option.text
  showDiseasePicker.value = false
}

function clearDisease() {
  form.disease_id = null
  diseaseName.value = ''
}

function onOversize() {
  showFailToast('单张照片不能超过 5MB')
}

async function submit() {
  if (!form.operation || !form.dosage.trim()) {
    showFailToast('请选择作业类型并填写用量')
    return
  }
  loading.value = true
  let order
  try {
    order = await workOrdersApi.create({
      task_id: taskId,
      work_time: new Date().toISOString(),
      operation: form.operation,
      dosage: form.dosage.trim(),
      remark: form.remark,
      disease_id: form.disease_id,
    })
  } catch (error) {
    showFailToast(error.message)
    loading.value = false
    return
  }

  const files = photos.value.map((item) => item.file).filter(Boolean)
  if (files.length) {
    try {
      await workOrdersApi.uploadPhotos(order.id, files)
    } catch (error) {
      // 工单已经创建成功，不能让用户误以为整单失败而重复提交（后端会 409）。
      loading.value = false
      await showDialog({
        title: '工单已提交，照片上传失败',
        message: `工单 #${order.id} 已保存，但照片未能上传：${error.message}`,
      })
      router.replace('/worker/tasks')
      return
    }
  }
  loading.value = false
  showSuccessToast('工单已提交')
  router.replace('/worker/tasks')
}

onMounted(loadTask)
</script>

<style scoped>
.ws {
  min-height: 100vh;
  padding-bottom: 96px;
}

.ws__task {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 12px;
  padding: 14px;
  border-radius: var(--pc-radius-lg);
  background: linear-gradient(150deg, var(--pc-green-700), var(--pc-green-900));
  color: #fff;
}

.ws__task-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.14);
  font-size: 22px;
}

.ws__task strong {
  display: block;
  font-size: 16px;
}

.ws__task small {
  display: block;
  margin-top: 3px;
  color: rgba(255, 255, 255, 0.72);
  font-size: 12px;
}

.ws__task-tag {
  margin-left: auto;
}

.ws__card {
  margin: 12px;
  padding: 4px 16px 16px;
  border: 1px solid var(--pc-border);
  border-radius: var(--pc-radius-lg);
  background: var(--pc-surface);
}

.ws__card h3 {
  margin: 14px 0 10px;
  font-size: 14px;
  font-weight: 600;
}

.ws__card h3 em {
  color: var(--pc-red);
  font-style: normal;
}

.ws__card h3 small {
  margin-left: 6px;
  color: var(--pc-text-3);
  font-weight: 400;
  font-size: 12px;
}

.ws__ops {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}

.ws__op {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 10px 0;
  border: 1.5px solid var(--pc-border);
  border-radius: 12px;
  background: var(--pc-surface);
  color: var(--pc-text-2);
  font-size: 13px;
  cursor: pointer;
}

.ws__op span {
  font-size: 22px;
}

.ws__op.is-active {
  border-color: var(--pc-green-600);
  background: var(--pc-green-50);
  color: var(--pc-green-700);
  font-weight: 600;
}

.ws__field {
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--pc-bg);
}

.ws__field--area {
  margin-top: 10px;
}

.ws__presets {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.ws__presets button {
  padding: 4px 12px;
  border: 0;
  border-radius: 999px;
  background: var(--pc-green-50);
  color: var(--pc-green-700);
  font-size: 12px;
  cursor: pointer;
}

.ws__bar {
  position: fixed;
  left: 50%;
  bottom: 0;
  z-index: 20;
  width: 100%;
  max-width: 560px;
  padding: 12px 16px calc(12px + env(safe-area-inset-bottom));
  transform: translateX(-50%);
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(8px);
  border-top: 1px solid var(--pc-border);
}
</style>
