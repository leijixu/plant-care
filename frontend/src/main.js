import { createApp } from 'vue'
import { createPinia } from 'pinia'
// 组件由 unplugin-vue-components 按需引入；以下几个是在脚本里以函数方式调用的服务，
// 不经过模板解析，需要手动引入样式。
import 'element-plus/theme-chalk/base.css'
import 'element-plus/theme-chalk/el-message.css'
import 'element-plus/theme-chalk/el-message-box.css'
import 'element-plus/theme-chalk/el-overlay.css'
import 'vant/es/toast/style'
import App from './App.vue'
import router from './router'
import './styles/index.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
