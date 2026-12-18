<template>
  <div class="worker-page">
    <van-nav-bar :title="`作业填报 #${taskId}`" left-text="返回" left-arrow @click-left="$router.back()" />

    <van-cell-group inset class="form-card">
      <van-field v-model="form.operation" label="作业类型" placeholder="浇水 / 施肥 / 修剪 / 除虫" />
      <van-field v-model="form.dosage" label="用量" placeholder="例如 2L / 50g" />
      <van-field
        v-model="diseaseName"
        is-link
        readonly
        label="异常关联病害"
        placeholder="可选：从知识库选择"
        @click="showDiseasePicker = true"
      >
        <template #button>
          <van-button v-if="diseaseName" size="mini" @click="clearDisease">清除</van-button>
        </template>
      </van-field>
      <van-field v-model="form.remark" label="备注" type="textarea" rows="3" placeholder="现场情况、异常说明" />
    </van-cell-group>

    <van-popup v-model:show="showDiseasePicker" position="bottom" round>
      <van-picker
        :columns="diseaseColumns"
        @confirm="onDiseaseConfirm"
        @cancel="showDiseasePicker = false"
      />
    </van-popup>

    <div class="upload-block">
      <div class="upload-label">现场照片（1–5 张 JPG/PNG，单张 ≤5MB）</div>
      <van-uploader v-model="photos" :max-count="5" accept="image/jpeg,image/png" />
    </div>

    <div class="submit-block">
      <van-button type="primary" block :loading="loading" @click="submit">提交工单</van-button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { showFailToast, showSuccessToast } from 'vant'
import { apiRequest } from '../../api/client'

const route = useRoute()
const router = useRouter()
const taskId = Number(route.params.taskId)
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

async function loadDiseaseOptions() {
  try {
    const tasks = await apiRequest('/tasks')
    const task = tasks.find((item) => item.id === taskId)
    if (!task) return
    const plants = await apiRequest('/plants')
    const plant = plants.find((item) => item.id === task.plant_id)
    if (!plant) return
    const rows = await apiRequest('/disease-kb?status_value=enabled')
    diseaseColumns.value = rows
      .filter((row) => row.species === plant.species)
      .map((row) => ({ text: `${row.name}（${row.species}）`, value: row.id }))
  } catch {
    diseaseColumns.value = []
  }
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

async function submit() {
  if (!form.operation || !form.dosage) {
    showFailToast('请填写作业类型和用量')
    return
  }
  loading.value = true
  try {
    const order = await apiRequest('/work-orders', {
      method: 'POST',
      body: {
        task_id: taskId,
        work_time: new Date().toISOString(),
        operation: form.operation,
        dosage: form.dosage,
        remark: form.remark,
        disease_id: form.disease_id,
      },
    })
    const files = photos.value.map((item) => item.file).filter(Boolean)
    if (files.length) {
      const data = new FormData()
      for (const file of files) data.append('photos', file)
      await apiRequest(`/work-orders/${order.id}/photos`, {
        method: 'POST',
        body: data,
      })
    }
    showSuccessToast('工单已提交')
    router.replace('/worker/tasks')
  } catch (error) {
    showFailToast(error.message)
  } finally {
    loading.value = false
  }
}

onMounted(loadDiseaseOptions)
</script>

<style scoped>
.worker-page {
  padding: 14px;
}

.form-card {
  margin-top: 8px;
}

.upload-block {
  margin: 18px 16px;
}

.upload-label {
  margin-bottom: 10px;
  color: #5f6f64;
  font-size: 13px;
}

.submit-block {
  padding: 8px 16px 24px;
}
</style>
