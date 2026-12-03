<template>
  <div class="page">
    <h2>解包</h2>
    <p class="dim">
      从游戏文件里解出图片、建立音频索引。只会处理新增或变化过的文件，游戏更新后再点一次即可。
      中途关掉也没关系，下次会接着做。
    </p>

    <n-card size="small" class="card">
      <div class="status">
        <div>
          <div class="label">游戏目录</div>
          <div :class="check?.game.ok ? 'ok' : 'bad'">{{ check ? check.game.message : '检测中…' }}</div>
        </div>
        <div>
          <div class="label">游戏版本</div>
          <div>{{ check?.version || '-' }}</div>
        </div>
        <div>
          <div class="label">AnimeStudio</div>
          <div :class="check?.animestudio.ok ? 'ok' : 'bad'">{{ check?.animestudio.message || '-' }}</div>
        </div>
        <div>
          <div class="label">vgmstream</div>
          <div :class="check?.vgmstream.ok ? 'ok' : 'bad'">{{ check?.vgmstream.message || '-' }}</div>
        </div>
      </div>
      <n-alert v-if="check && (!check.game.ok || !check.animestudio.ok)" type="warning" class="mt">
        还有设置没完成，请先到 <router-link to="/settings">设置</router-link> 处理。
      </n-alert>
    </n-card>

    <n-card size="small" class="card" title="开始">
      <n-space align="center">
        <n-checkbox-group v-model:value="kinds">
          <n-checkbox value="image" label="图片（贴图、立绘、图标等）" />
          <n-checkbox value="audio" label="音频（语音、音乐、音效）" />
          <n-checkbox value="video" label="视频（只建索引，可导出原始 .usm）" />
        </n-checkbox-group>
      </n-space>
      <n-space class="mt">
        <n-button type="primary" :disabled="running || !kinds.length" @click="start()">
          {{ hasDone ? '检查更新并解包' : '开始解包' }}
        </n-button>
        <n-button v-if="running" type="error" ghost @click="cancel">停止</n-button>
        <n-popconfirm v-if="!running && hasDone" @positive-click="start(true)">
          <template #trigger><n-button quaternary>全部重新解包</n-button></template>
          把勾选类型的所有文件重新处理一遍（标签、收藏、备注都会保留）。改了“只解包这些路径”或更新了 AnimeStudio 后可以用。确定吗？
        </n-popconfirm>
      </n-space>
      <p class="dim small">
        第一次解包图片要处理约 1 万个文件，可能需要较长时间（取决于电脑性能和设置里的并发数）。
        音频只建索引，几分钟内完成，播放时才解码。
      </p>
    </n-card>

    <n-card v-if="job" size="small" class="card" :title="`${job.title}：${statusText}`">
      <div class="phase">{{ job.phase }}</div>
      <n-progress
        v-if="job.total" type="line" :percentage="percent" :processing="running"
        :status="job.status === 'error' ? 'error' : 'default'" indicator-placement="inside"
      />
      <div class="dim small mt" v-if="job.total && job.kind !== 'tools'">
        {{ job.done }} / {{ job.total }}<span v-if="job.errors">，失败 {{ job.errors }}</span>
        <span v-if="eta">，预计还要 {{ eta }}</span>
        <span v-if="job.current"> · {{ job.current }}</span>
      </div>
      <div class="stats" v-if="job.stats.image || job.stats.audio || job.stats.video">
        <div v-for="(s, k) in { 图片: job.stats.image, 音频: job.stats.audio, 视频: job.stats.video }" :key="k" v-show="s">
          <b>{{ k }}</b>：新增 {{ s?.added }}，更新 {{ s?.updated }}，移除 {{ s?.removed }}，失败 {{ s?.errors }}
        </div>
      </div>
      <pre class="log">{{ job.log.join('\n') }}</pre>
    </n-card>

    <n-card size="small" class="card" title="游戏文件状态">
      <n-table size="small" :single-line="false">
        <thead><tr><th>类型</th><th>已完成</th><th>待处理</th><th>失败</th><th>已被新版本替换</th></tr></thead>
        <tbody>
          <tr v-for="(label, k) in { blk: '.blk（图片）', pck: '.pck（音频）', usm: '.usm（视频）' }" :key="k">
            <td>{{ label }}</td>
            <td>{{ summary.counts?.[k]?.done || 0 }}</td>
            <td>{{ summary.counts?.[k]?.pending || 0 }}</td>
            <td>{{ summary.counts?.[k]?.error || 0 }}</td>
            <td>{{ summary.counts?.[k]?.removed || 0 }}</td>
          </tr>
        </tbody>
      </n-table>
      <n-collapse v-if="summary.errors?.length" class="mt">
        <n-collapse-item :title="`失败的文件（${summary.errors.length}）`">
          <div v-for="e in summary.errors" :key="e.key" class="err">
            <span class="mono">{{ e.key }}</span>
            <pre>{{ e.error }}</pre>
          </div>
        </n-collapse-item>
      </n-collapse>
    </n-card>

    <n-card v-if="summary.runs?.length" size="small" class="card" title="最近的解包记录">
      <n-table size="small">
        <thead><tr><th>开始时间</th><th>版本</th><th>内容</th><th>新增</th><th>更新</th><th>移除</th><th>失败</th><th>结果</th></tr></thead>
        <tbody>
          <tr v-for="r in summary.runs" :key="r.id">
            <td>{{ r.started_at }}</td><td>{{ r.version }}</td>
            <td>{{ r.kinds.replace('image', '图片').replace('audio', '音频').replace('video', '视频') }}</td>
            <td>{{ r.added }}</td><td>{{ r.updated }}</td><td>{{ r.removed }}</td><td>{{ r.errors }}</td>
            <td>{{ runStatus[r.status] || r.status }}</td>
          </tr>
        </tbody>
      </n-table>
    </n-card>
  </div>
</template>

<script setup>
import { computed, inject, onMounted, onUnmounted, ref } from 'vue'
import {
  NAlert, NButton, NCard, NPopconfirm, NCheckbox, NCheckboxGroup, NCollapse, NCollapseItem, NProgress, NSpace, NTable, useMessage,
} from 'naive-ui'
import { api } from '../api'

const msg = useMessage()
const job = inject('job')
const check = ref(null)
const summary = ref({})
const kinds = ref(['image', 'audio', 'video'])
const runStatus = { done: '完成', cancelled: '已停止', error: '出错', running: '进行中' }

const running = computed(() => job.value?.status === 'running')
const hasDone = computed(() => ['blk', 'pck', 'usm'].some((k) => (summary.value.counts?.[k]?.done || 0) > 0))
const percent = computed(() => (job.value?.total ? Math.floor((job.value.done / job.value.total) * 1000) / 10 : 0))
const statusText = computed(() => ({ running: '进行中', done: '已完成', cancelled: '已停止', error: '出错' })[job.value?.status] || '')
const eta = computed(() => {
  const j = job.value
  if (!j || j.status !== 'running' || !j.done || !j.total || j.kind === 'tools') return ''
  const secs = ((Date.now() / 1000 - j.phase_started) / j.done) * (j.total - j.done)
  if (secs < 60) return '不到 1 分钟'
  if (secs < 3600) return Math.round(secs / 60) + ' 分钟'
  return (secs / 3600).toFixed(1) + ' 小时'
})

async function loadCheck() {
  try { check.value = await api.get('/api/settings/check') } catch (e) { msg.error(e.message) }
}
async function loadSummary() {
  try { summary.value = await api.get('/api/sources/summary') } catch {}
}
async function start(force = false) {
  try {
    await api.post('/api/job/unpack', { kinds: kinds.value, force: force === true })
  } catch (e) {
    msg.error(e.message)
  }
}
async function cancel() {
  await api.post('/api/job/cancel')
}

let timer
onMounted(() => {
  loadCheck(); loadSummary()
  timer = setInterval(() => { if (running.value) loadSummary() }, 5000)
})
const off = inject('onJobFinished')(() => loadSummary())
onUnmounted(() => { clearInterval(timer); off() })
</script>

<style scoped>
.page { max-width: 1000px; margin: 0 auto; padding: 20px 24px 60px; height: 100%; overflow: auto; box-sizing: border-box; color: #e8e8ea; }
h2 { margin: 0 0 6px; }
.card { margin-top: 16px; }
.status { display: grid; grid-template-columns: 2fr 1fr 1.5fr 1.5fr; gap: 16px; font-size: 13px; }
.status > div > div:last-child { word-break: break-all; }
.label { font-size: 12px; color: var(--text-dim); margin-bottom: 2px; }
.ok { color: #63e2b7; }
.bad { color: #e88080; }
.mt { margin-top: 12px; }
.small { font-size: 12px; }
.phase { margin-bottom: 8px; }
.stats { margin-top: 10px; font-size: 13px; display: flex; gap: 24px; }
.log {
  margin: 12px 0 0; max-height: 260px; overflow: auto; background: #0c0d0f; padding: 10px; border-radius: 6px;
  font-size: 12px; line-height: 1.5; white-space: pre-wrap; word-break: break-all;
}
.err { margin-bottom: 8px; }
.err pre { margin: 4px 0; font-size: 11px; white-space: pre-wrap; color: #e88080; }
a { color: var(--accent); }
</style>
