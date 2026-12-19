<template>
  <div class="brand" :class="{ 'brand--light': light, 'brand--compact': compact }">
    <svg class="brand__logo" viewBox="0 0 40 40" aria-hidden="true">
      <rect width="40" height="40" rx="12" class="brand__bg" />
      <path
        d="M20 31c0-8 2.5-14 11-18-1 9-5 15-11 18Z"
        class="brand__leaf-a"
      />
      <path
        d="M20 31c0-6-2-11-9-14 .8 7 4 12 9 14Z"
        class="brand__leaf-b"
      />
      <path d="M20 31V18" class="brand__stem" />
    </svg>
    <div v-if="!compact" class="brand__text">
      <strong>{{ name }}</strong>
      <small v-if="subtitle">{{ subtitle }}</small>
    </div>
  </div>
</template>

<script setup>
defineProps({
  name: { type: String, default: '植物养护管理系统' },
  subtitle: { type: String, default: '' },
  light: { type: Boolean, default: false },
  compact: { type: Boolean, default: false },
})
</script>

<style scoped>
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.brand__logo {
  flex: none;
  width: 36px;
  height: 36px;
}

.brand__bg {
  fill: var(--pc-green-600);
}

.brand__leaf-a {
  fill: #bfe3cd;
}

.brand__leaf-b {
  fill: #ffffff;
}

.brand__stem {
  stroke: #ffffff;
  stroke-width: 1.6;
  stroke-linecap: round;
}

.brand--light .brand__bg {
  fill: rgba(255, 255, 255, 0.16);
}

.brand__text {
  min-width: 0;
  line-height: 1.2;
}

.brand__text strong {
  display: block;
  font-size: 17px;
  letter-spacing: 1px;
  color: var(--pc-text);
}

.brand__text small {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  color: var(--pc-text-3);
  white-space: nowrap;
}

.brand--light .brand__text strong {
  color: #fff;
}

.brand--light .brand__text small {
  color: rgba(255, 255, 255, 0.7);
}
</style>
