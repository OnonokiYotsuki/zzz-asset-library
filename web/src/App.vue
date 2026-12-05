<template>
  <n-config-provider :theme-overrides="theme" :locale="zhCN" :date-locale="dateZhCN">
    <n-message-provider>
      <div class="shell">
        <header class="top">
          <router-link class="logo" to="/" aria-label="角色"><img :src="logo" alt="绝区零" /></router-link>
          <nav class="tabs">
            <router-link to="/" :aria-current="/^(cast|role)$/.test(route.name) || null">角色</router-link>
            <router-link v-for="[k, name] in KINDS" :key="k" :to="lastPath[k] || `/${k}`" :aria-current="route.params.kind === k || null">{{ name }}</router-link>
          </nav>
          <router-link v-if="job?.status === 'running'" class="job" to="/unpack">
            <n-spin :size="14" stroke="#d8fa00" />
            <span class="ellipsis">{{ job.title }}：{{ job.phase }}</span>
            <b v-if="job.total && job.kind !== 'tools'">{{ job.done }}/{{ job.total }}</b>
          </router-link>
          <button class="seek" aria-label="查找" @click="finding = true"><ico i="search" /><span>找角色、图片、台词</span><kbd>Ctrl K</kbd></button>
          <nav class="tabs small"><router-link to="/unpack">解包</router-link><router-link to="/settings">设置</router-link></nav>
        </header>
        <main class="main">
          <router-view v-slot="{ Component }">
            <keep-alive include="Cast,Browse"><component :is="Component" /></keep-alive>
          </router-view>
        </main>
        <tray />
        <transition :duration="260"><viewer v-if="view" /></transition>
        <finder v-model:show="finding" />
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { onMounted, onUnmounted, provide, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { NConfigProvider, NMessageProvider, NSpin, zhCN, dateZhCN } from 'naive-ui'
import { api } from './api'
import { loadCast, loadTags, msg, stopAudio, view } from './store'
import { Ico, theme } from './ui'
import Finder from './components/Finder.vue'
import Tray from './components/Tray.vue'
import Viewer from './components/Viewer.vue'
import logo from './assets/logo.png'

const KINDS = [['image', '图片'], ['video', '视频'], ['audio', '音频']]
const route = useRoute()
const finding = ref(false)

// 图片、视频、音频各记各的位置，切回来还在原处
const lastPath = reactive({})
watch(() => route.fullPath, () => {
  if (route.params.kind) lastPath[route.params.kind] = route.fullPath
  if (!view.value?.turning) view.value = null // 灯箱自己翻页时不关
  if (route.path === '/unpack' || route.path === '/settings') stopAudio()
})

// 全局任务状态：每秒轮询一次，所有页面共享
const job = ref(null)
const jobListeners = new Set()
provide('job', job)
provide('onJobFinished', (fn) => { jobListeners.add(fn); return () => jobListeners.delete(fn) })
jobListeners.add((j) => {
  if (j.kind === 'unpack' || j.kind === 'tools') { loadCast(); loadTags() }
  const out = j.stats?.export
  if (out) msg[out.failed ? 'warning' : 'success'](`已导出 ${out.ok} 个到 ${out.target}${out.failed ? `，失败 ${out.failed} 个` : ''}`)
})

let timer
async function poll() {
  try {
    const prev = job.value
    job.value = await api.get('/api/job')
    if (prev && prev.status === 'running' && job.value && job.value.status !== 'running') {
      jobListeners.forEach((fn) => fn(job.value))
    }
  } catch {}
}
function onKey(e) {
  const typing = e.target.closest?.('input, textarea, [contenteditable]')
  if (((e.ctrlKey || e.metaKey) && e.key === 'k') || (e.key === '/' && !typing)) { e.preventDefault(); finding.value = true }
}
onMounted(() => { loadCast(); loadTags(); poll(); timer = setInterval(poll, 1000); addEventListener('keydown', onKey) })
onUnmounted(() => { clearInterval(timer); removeEventListener('keydown', onKey) })
</script>

<style scoped>
/* 外层的 n-config-provider 没有高度，用 100% 会被内容撑开，列表就不能单独滚动 */
.shell { display: flex; flex-direction: column; height: 100vh; }
.top { position: relative; z-index: 30; flex: none; display: flex; align-items: center; gap: 12px; height: 58px; padding: 0 24px; background: #000; color: #fff; }
.logo { position: relative; flex: none; width: 92px; height: 58px; }
.logo img { position: absolute; top: 4px; left: 0; width: 88px; }
.tabs { flex: none; display: flex; gap: 2px; }
.tabs a { height: 34px; padding: 0 17px; border-radius: 17px; color: #a5a5a5; font-size: 15px; font-weight: 900; line-height: 34px; text-decoration: none; white-space: nowrap; }
.tabs a:hover { color: #fff; }
.tabs a[aria-current] { background: #fff; color: #111; }
.small a { padding: 0 12px; font-size: 14px; }
.job { display: flex; align-items: center; gap: 8px; max-width: 320px; margin-left: auto; color: #fff; font-size: 13px; text-decoration: none; }
.job b { font: 15px/1 var(--num); color: var(--lime); }
.seek { flex: 0 1 260px; display: flex; align-items: center; gap: 10px; height: 38px; margin-left: auto; padding: 0 14px; border-radius: 19px; background: #262626; color: #b5b5b5; white-space: nowrap; }
.job + .seek { margin-left: 0; }
.seek:hover { background: #333; color: #fff; }
.seek span { overflow: hidden; }
.seek kbd { margin-left: auto; }
.main { flex: 1; min-height: 0; }
@media (max-width: 1000px) {
  .top { gap: 8px; padding: 0 14px; }
  .seek { flex: none; width: 46px; }
  .seek span, .seek kbd, .job span { display: none; }
}
@media (max-width: 620px) {
  .top { gap: 2px; }
  .tabs a { padding: 0 9px; }
}
</style>
