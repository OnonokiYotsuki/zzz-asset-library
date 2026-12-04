<template>
  <n-config-provider :theme="darkTheme" :theme-overrides="overrides" :locale="zhCN" :date-locale="dateZhCN">
    <n-message-provider>
      <n-dialog-provider>
        <div class="shell">
          <header class="top">
            <div class="brand">ZZZ <span>素材库</span></div>
            <nav>
              <router-link to="/" exact-active-class="on">素材库</router-link>
              <router-link to="/unpack" active-class="on">解包</router-link>
              <router-link to="/settings" active-class="on">设置</router-link>
            </nav>
            <div class="job" v-if="job && job.status === 'running'" @click="$router.push('/unpack')">
              <n-spin :size="14" />
              <span>{{ job.title }}：{{ job.phase }}</span>
              <span v-if="job.total && job.kind !== 'tools'" class="dim">{{ job.done }}/{{ job.total }}</span>
            </div>
          </header>
          <main class="main">
            <router-view v-slot="{ Component }">
              <keep-alive include="Library"><component :is="Component" /></keep-alive>
            </router-view>
          </main>
        </div>
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { onMounted, onUnmounted, provide, ref } from 'vue'
import {
  NConfigProvider, NMessageProvider, NDialogProvider, NSpin,
  darkTheme, zhCN, dateZhCN,
} from 'naive-ui'
import { api } from './api'

const overrides = {
  common: {
    primaryColor: '#f5c400',
    primaryColorHover: '#ffd633',
    primaryColorPressed: '#d6ab00',
    primaryColorSuppl: '#f5c400',
    bodyColor: '#121316',
    cardColor: '#1b1c21',
    modalColor: '#1b1c21',
    popoverColor: '#23252b',
    borderRadius: '6px',
  },
  Button: { textColorPrimary: '#111', textColorHoverPrimary: '#111', textColorPressedPrimary: '#111', textColorFocusPrimary: '#111' },
}

// 全局任务状态：每秒轮询一次，所有页面共享
const job = ref(null)
const jobListeners = new Set()
provide('job', job)
provide('onJobFinished', (fn) => { jobListeners.add(fn); return () => jobListeners.delete(fn) })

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
onMounted(() => { poll(); timer = setInterval(poll, 1000) })
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
/* 外层的 n-config-provider 没有高度，用 100% 会被内容撑开，列表就会一直加载下去 */
.shell { display: flex; flex-direction: column; height: 100vh; color: #e8e8ea; }
.top {
  display: flex; align-items: center; gap: 28px; height: 52px; padding: 0 20px;
  background: #0c0d0f; border-bottom: 1px solid var(--border); flex-shrink: 0;
}
.brand { font-weight: 800; font-size: 18px; letter-spacing: 1px; color: var(--accent); }
.brand span { color: #e8e8ea; font-weight: 600; margin-left: 4px; }
nav { display: flex; gap: 4px; }
nav a {
  color: var(--text-dim); text-decoration: none; padding: 6px 14px; border-radius: 6px; font-size: 14px;
}
nav a:hover { color: #fff; background: var(--panel-2); }
nav a.on { color: #111; background: var(--accent); font-weight: 600; }
.job {
  margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: 13px; cursor: pointer;
  padding: 4px 12px; border-radius: 6px; background: var(--panel-2); max-width: 50%;
}
.job span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.main { flex: 1; min-height: 0; }
</style>
