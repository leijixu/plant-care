<template>
  <el-tag :type="meta.type" effect="light" size="small" disable-transitions>
    <span class="status-dot" />{{ meta.label }}
  </el-tag>
</template>

<script setup>
import { computed } from 'vue'
import { statusMeta } from '../constants/status'

const props = defineProps({
  kind: { type: String, required: true },
  value: { type: String, default: '' },
})

const meta = computed(() => statusMeta(props.kind, props.value))
</script>

<style scoped>
.status-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-right: 6px;
  border-radius: 50%;
  background: currentColor;
  vertical-align: 1px;
}
</style>
