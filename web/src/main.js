import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import Library from './views/Library.vue'
import Unpack from './views/Unpack.vue'
import Settings from './views/Settings.vue'
import './style.css'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Library },
    { path: '/unpack', component: Unpack },
    { path: '/settings', component: Settings },
  ],
})

createApp(App).use(router).mount('#app')
