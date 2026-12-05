import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import Cast from './views/Cast.vue'
import Browse from './views/Browse.vue'
import Unpack from './views/Unpack.vue'
import Settings from './views/Settings.vue'
import './style.css'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'cast', component: Cast },
    // group 是大类，topic 是子分类，如 /image/story/story%2FC01
    { path: '/cast/:role/:group?/:topic?', name: 'role', component: Browse },
    { path: '/:kind(image|video|audio)/:group?/:topic?', name: 'kind', component: Browse },
    { path: '/unpack', component: Unpack },
    { path: '/settings', component: Settings },
    { path: '/:rest(.*)', redirect: '/' },
  ],
})

createApp(App).use(router).mount('#app')
