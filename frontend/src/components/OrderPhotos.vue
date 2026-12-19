<template>
  <div class="photos">
    <div v-if="loading" class="photos__grid">
      <el-skeleton v-for="n in 3" :key="n" animated>
        <template #template><el-skeleton-item variant="image" class="photos__item" /></template>
      </el-skeleton>
    </div>
    <el-empty v-else-if="!urls.length" description="该工单没有现场照片" :image-size="70" />
    <div v-else class="photos__grid">
      <el-image
        v-for="(url, index) in urls"
        :key="url"
        :src="url"
        :preview-src-list="urls"
        :initial-index="index"
        fit="cover"
        class="photos__item"
        preview-teleported
      />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { workOrdersApi } from '../api'

// 照片接口需要鉴权，不能直接用 <img src>；这里取 blob 生成本地 URL，组件卸载时释放。
const props = defineProps({
  orderId: { type: Number, default: null },
})

const urls = ref([])
const loading = ref(false)
let requestSeq = 0

function release() {
  for (const url of urls.value) URL.revokeObjectURL(url)
  urls.value = []
}

async function load(orderId) {
  const seq = ++requestSeq
  release()
  if (!orderId) return
  loading.value = true
  try {
    const { photos } = await workOrdersApi.listPhotos(orderId)
    const blobs = await Promise.all(photos.map((p) => workOrdersApi.photoBlob(orderId, p.id)))
    const next = blobs.map((blob) => URL.createObjectURL(blob))
    if (seq !== requestSeq) {
      // 已切换到别的工单，丢弃过期结果
      next.forEach((url) => URL.revokeObjectURL(url))
      return
    }
    urls.value = next
  } catch {
    if (seq === requestSeq) urls.value = []
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

watch(() => props.orderId, load, { immediate: true })
onBeforeUnmount(release)
</script>

<style scoped>
.photos__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 10px;
}

.photos__item {
  width: 100%;
  aspect-ratio: 1;
  height: auto;
  border-radius: 10px;
  overflow: hidden;
  cursor: zoom-in;
  background: var(--pc-green-50);
}
</style>
