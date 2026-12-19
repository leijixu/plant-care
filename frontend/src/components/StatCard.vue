<template>
  <div class="stat-card pc-card" :class="`stat-card--${tone}`">
    <div class="stat-card__head">
      <span class="stat-card__label">{{ label }}</span>
      <span v-if="icon" class="stat-card__icon">
        <el-icon :size="18"><component :is="icon" /></el-icon>
      </span>
    </div>
    <div class="stat-card__value">
      {{ displayValue }}<small v-if="unit && hasValue">{{ unit }}</small>
    </div>
    <div v-if="percent !== null" class="stat-card__bar">
      <span :style="{ width: `${Math.min(100, Math.max(0, percent))}%` }" />
    </div>
    <div v-if="note" class="stat-card__note">{{ note }}</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, required: true },
  value: { type: [Number, String], default: null },
  unit: { type: String, default: '' },
  note: { type: String, default: '' },
  icon: { type: [Object, Function], default: null },
  tone: { type: String, default: 'green' }, // green | amber | sky | red
  percent: { type: Number, default: null },
})

const hasValue = computed(() => props.value !== null && props.value !== undefined)
const displayValue = computed(() => (hasValue.value ? props.value : '–'))
</script>

<style scoped>
.stat-card {
  --tone: var(--pc-green-600);
  --tone-bg: var(--pc-green-100);
  padding: 18px 20px;
  min-width: 0;
}

.stat-card--amber {
  --tone: var(--pc-amber);
  --tone-bg: var(--pc-amber-bg);
}

.stat-card--sky {
  --tone: var(--pc-sky);
  --tone-bg: var(--pc-sky-bg);
}

.stat-card--red {
  --tone: var(--pc-red);
  --tone-bg: var(--pc-red-bg);
}

.stat-card__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.stat-card__label {
  color: var(--pc-text-2);
  font-size: 14px;
}

.stat-card__icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: var(--tone);
  background: var(--tone-bg);
}

.stat-card__value {
  margin-top: 10px;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--pc-text);
  font-variant-numeric: tabular-nums;
}

.stat-card__value small {
  margin-left: 3px;
  font-size: 15px;
  font-weight: 500;
  color: var(--pc-text-3);
}

.stat-card__bar {
  height: 6px;
  margin-top: 14px;
  border-radius: 999px;
  background: var(--tone-bg);
  overflow: hidden;
}

.stat-card__bar span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--tone);
  transition: width 0.6s ease;
}

.stat-card__note {
  margin-top: 8px;
  color: var(--pc-text-3);
  font-size: 12px;
}
</style>
