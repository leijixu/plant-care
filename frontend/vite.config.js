import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import { VantResolver } from '@vant/auto-import-resolver'

export default defineConfig({
  // 相对路径：无论部署在根路径还是代理前缀（如 /proxy/4173/）下都能加载资源。
  base: './',
  plugins: [
    vue(),
    // 按需引入组件及其样式，避免把 Element Plus / Vant 整包打进首屏。
    Components({
      resolvers: [ElementPlusResolver(), VantResolver()],
      dts: false,
    }),
  ],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'es2020',
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue', 'vue-router', 'pinia'],
        },
      },
    },
  },
})
