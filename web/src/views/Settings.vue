<template>
  <side-page>
    <template #side>
      <h1>设置</h1>
      <nav>
        <button v-for="s in SECTIONS" :key="s.id" @click="go(s.id)">{{ s.name }}<i v-if="check && bad(s.keys)" :title="`${bad(s.keys)} 项不可用`">{{ bad(s.keys) }}</i></button>
      </nav>
      <button class="btn save" :disabled="!dirty || saving" @click="save">{{ saving ? '保存中' : dirty ? '保存改动' : '已保存' }}</button>
    </template>

    <div ref="sheet" class="sheet">
      <template v-if="form">
        <section id="dirs" class="card">
          <h2>文件夹</h2>
          <label v-for="d in DIRS" :key="d.key">
            <b>{{ d.name }}</b>
            <span class="line"><n-input v-model:value="form[d.key]" :placeholder="d.example" /><button v-if="d.open" class="plain" @click.prevent="openExport">打开</button></span>
            <small>{{ d.tip }}</small>
            <small v-if="check && !check[d.check].ok" class="bad">{{ check[d.check].message }}</small>
          </label>
          <p class="dim">换了游戏位置或把素材库搬到别的盘，改这里就行，不用重新解包，标签和收藏都会保留。</p>
        </section>

        <section id="tools" class="card">
          <h2>工具 <button v-if="missing.length" class="btn lime" :disabled="jobRunning" @click="install(missing)">下载缺少的 {{ missing.length }} 个</button></h2>
          <div v-if="toolJob" class="job" :class="toolJob.status">
            <b>{{ toolJob.status === 'done' ? '安装完成' : toolJob.status === 'error' ? toolJob.log.at(-2) : toolJob.phase }}</b>
            <span v-if="jobRunning && toolJob.total">{{ formatSize(toolJob.done) }} / {{ formatSize(toolJob.total) }}</span>
          </div>
          <div v-for="t in TOOLS" :key="t.id" class="tool">
            <i :class="{ ok: check?.[t.id]?.ok, no: check && t.field && !check[t.id].ok }"><ico :i="!t.field ? 'audio' : check && !check[t.id].ok ? 'x' : check ? 'check' : 'more'" :s="16" /></i>
            <div>
              <b>{{ t.name }}</b><span>{{ t.use }}</span>
              <small v-if="t.tip">{{ t.tip }}<a v-if="t.link" :href="t.link[1]" target="_blank">{{ t.link[0] }}</a></small>
              <small v-if="check && t.field && !check[t.id].ok" class="bad">{{ check[t.id].message || '不可用' }}</small>
              <n-input v-if="paths && t.field" v-model:value="form[t.field]" size="small" :aria-label="`${t.name} 路径`" placeholder="程序路径" />
            </div>
            <button class="plain" :disabled="jobRunning" @click="install([t.id])">{{ !t.field ? '下载' : check?.[t.id]?.ok ? '更新' : '安装' }}</button>
          </div>
          <div class="foot"><button class="plain" :aria-pressed="paths" @click="paths = !paths">自己指定路径</button><button class="plain" @click="loadCheck">重新检测</button></div>
        </section>

        <section id="unpack" class="card">
          <h2>解包选项</h2>
          <div class="cols">
            <label><b>同时处理的文件数</b><n-input-number v-model:value="form.workers" :min="1" :max="32" /><small>越大越快，也越占电脑</small></label>
            <label><b>游戏版本</b><n-input v-model:value="form.version_label" :placeholder="check?.version || ''" /><small>留空就自动识别</small></label>
            <label><b>图片来源</b><n-select v-model:value="form.image_types" multiple :options="TYPES" /><small>Texture2D 是完整贴图，Sprite 是裁好的小图</small></label>
          </div>
          <label><b>只解包这些路径</b><n-input v-model:value="form.container_filter" placeholder="NapResources/UI" /><small>留空就是全部，支持正则。改了之后到解包页点“全部重新解包”生效。</small></label>
        </section>
      </template>

      <section v-if="usage.length" id="usage" class="card">
        <h2>占用空间</h2>
        <div class="usage">
          <div v-for="u in usage" :key="u.name">
            <b>{{ u.name }}</b>
            <strong>{{ formatSize(u.size) }}</strong>
            <small>{{ u.note }}</small>
            <dl><template v-for="c in u.list" :key="c.category"><dt>{{ c.name }}</dt><dd>{{ formatSize(c.size) }}</dd></template></dl>
          </div>
        </div>
      </section>

      <section v-if="cache" id="cache" class="card">
        <h2>缓存 <strong>{{ formatSize(cacheSize) }}</strong>
          <button class="btn" :disabled="!cacheSize || jobRunning || !!clearing" @click="clearCache(cache.map((c) => c.key), 'all')">{{ clearing === 'all' ? '清理中' : '全部清理' }}</button>
        </h2>
        <div class="caches">
          <div v-for="c in cache" :key="c.key">
            <b>{{ c.name }}</b>
            <strong>{{ c.files ? formatSize(c.size) : '空' }}</strong>
            <button class="plain" :disabled="!c.files || jobRunning || !!clearing" @click="clearCache([c.key], c.key)">{{ clearing === c.key ? '清理中' : '清理' }}</button>
          </div>
        </div>
        <p class="dim">删掉后用到时会重新生成，不影响素材、标签和收藏。</p>
      </section>
    </div>
  </side-page>
</template>

<script setup>
import { computed, inject, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { NInput, NInputNumber, NSelect } from 'naive-ui'
import { api, formatSize, IMAGE_CATEGORIES } from '../api'
import { msg } from '../store'
import { Ico } from '../ui'
import SidePage from '../components/SidePage.vue'

const DIRS = [
  { key: 'game_dir', check: 'game', name: '游戏', example: 'E:\\SteamLibrary\\steamapps\\common\\Zenless Zone Zero', tip: '启动器目录或游戏目录都可以，会自动找到数据' },
  { key: 'library_dir', check: 'library', name: '素材库', example: 'library', tip: '存放解包出的图片、数据库和缓存，可能占用几十 GB' },
  { key: 'export_dir', check: 'export', name: '导出', example: 'exports', tip: '导出的素材会放到这里', open: true },
]
const TOOLS = [
  { id: 'animestudio', field: 'animestudio_cli', name: 'AnimeStudio', use: '解包图片和模型', tip: '游戏更新后解包失败，更新一次通常就好。需要 ', link: ['.NET 10 Desktop Runtime', 'https://dotnet.microsoft.com/download/dotnet/10.0'] },
  { id: 'vgmstream', field: 'vgmstream_cli', name: 'vgmstream', use: '播放和导出音频' },
  { id: 'hoyo_usm', field: 'hoyo_usm', name: 'hoyo-usm', use: '播放和导出视频', tip: '新版本的视频解不开时，过一阵再更新。安装需要 git，来自 ', link: ['GitHub', 'https://github.com/Furina1027/hoyo-usm'] },
  { id: 'ffmpeg', field: 'ffmpeg', name: 'ffmpeg', use: '转换视频、截取封面' },
  { id: 'voices', name: '语音名单', use: '给语音补上说话人和台词', tip: '约 30 MB，游戏更新后过一阵再下载一次。来自公开的', link: ['语音数据集', 'https://huggingface.co/datasets/simon3000/zenless-voice'] },
]
const SECTIONS = [
  { id: 'dirs', name: '文件夹', keys: DIRS.map((d) => d.check) }, { id: 'tools', name: '工具', keys: TOOLS.filter((t) => t.field).map((t) => t.id) },
  { id: 'unpack', name: '解包选项', keys: [] }, { id: 'usage', name: '占用空间', keys: [] }, { id: 'cache', name: '缓存', keys: [] },
]
const TYPES = ['Texture2D', 'Sprite'].map((v) => ({ label: v, value: v }))

const job = inject('job')
const form = ref(null)
const saved = ref('')
const check = ref(null)
const saving = ref(false)
const paths = ref(false)
const sheet = ref(null)
const jobRunning = computed(() => job.value?.status === 'running')
const toolJob = computed(() => (job.value?.kind === 'tools' ? job.value : null))
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== saved.value)
const bad = (keys) => keys.filter((k) => !check.value[k].ok).length
const missing = computed(() => (check.value ? SECTIONS[1].keys.filter((k) => !check.value[k].ok) : []))
const go = (id) => sheet.value.querySelector(`#${id}`)?.scrollIntoView({ behavior: 'smooth' })

async function work(fn) {
  try { await fn() } catch (e) { msg.error(e.message) }
}
function fill(data) {
  form.value = data
  saved.value = JSON.stringify(data)
}
const load = () => work(async () => fill(await api.get('/api/settings')))
const store = async () => fill(await api.put('/api/settings', form.value))
const loadCheck = () => work(async () => {
  check.value = null
  check.value = await api.get('/api/settings/check')
})
async function save() {
  saving.value = true
  await work(async () => {
    await store()
    msg.success('已保存')
    loadCheck()
    loadCache()
  })
  saving.value = false
}
const install = (tools) => work(async () => {
  if (dirty.value) await store()
  await api.post('/api/tools/install', { tools })
})
const openExport = () => work(() => api.post('/api/open-folder', { which: 'export' }))

// ---- 占用空间
const usage = ref([])
async function loadUsage() {
  const rows = await api.get('/api/usage').catch(() => [])
  const names = Object.fromEntries(IMAGE_CATEGORIES.map((c) => [c.value, c.label]))
  usage.value = [['image', '图片', '存在素材库里'], ['audio', '音频', '在游戏文件里，不另占硬盘'], ['video', '视频', '在游戏文件里，不另占硬盘']].map(([kind, name, note]) => {
    const list = rows.filter((r) => r.kind === kind).map((r) => ({ ...r, name: names[r.category] || r.category || '未分类' }))
    return { name, note, list, size: list.reduce((n, c) => n + c.size, 0) }
  }).filter((u) => u.size)
}

// ---- 缓存
const cache = ref(null)
const clearing = ref('')
const cacheSize = computed(() => cache.value.reduce((n, c) => n + c.size, 0))
const loadCache = () => work(async () => { cache.value = await api.get('/api/cache') })
async function clearCache(keys, name) {
  clearing.value = name
  const before = cacheSize.value
  await work(async () => {
    cache.value = await api.post('/api/cache/clear', { keys })
    msg.success(`已清理 ${formatSize(Math.max(0, before - cacheSize.value))}`)
  })
  clearing.value = ''
}

watch(() => toolJob.value?.status, async (s, old) => {
  if (old === 'running' && s !== 'running') { await load(); loadCheck() }
})
onBeforeRouteLeave(() => !dirty.value || confirm('有改动还没保存，要离开吗？'))
onMounted(() => { load(); loadCheck(); loadUsage(); loadCache() })
</script>

<style scoped>
nav { display: grid; justify-items: start; gap: 4px; margin: 22px 0 24px -14px; }
nav button { display: flex; align-items: center; gap: 8px; height: 38px; padding: 0 14px; border-radius: 19px; font-size: 16px; font-weight: 900; }
nav button:hover { background: rgb(0 0 0 / .12); }
nav i { min-width: 20px; padding: 0 6px; border-radius: 10px; background: #c62828; color: #fff; font: 700 12px/20px inherit; font-size: 12px; font-style: normal; line-height: 20px; }
.save { height: 46px; padding: 0 22px; border-radius: 23px; font-size: 16px; }

h2 { display: flex; align-items: center; gap: 12px; min-height: 36px; }
h2 .btn { margin-left: auto; font-size: 14px; }
h2 strong { font: 24px/1 var(--num); color: #6b6b6b; }
label { display: grid; gap: 5px; margin-bottom: 18px; }
label > b { font-size: 15px; }
small { display: block; font-size: 13px; color: var(--text-dim); }
.bad { color: #c62828; font-weight: 700; overflow-wrap: anywhere; }
.line { display: flex; gap: 8px; }
.cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 0 18px; align-items: start; }

.tool { display: grid; grid-template-columns: 34px minmax(0, 1fr) auto; gap: 14px; align-items: center; padding: 13px 0; border-top: 1px solid #ddd; }
.tool > i { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 17px; background: #ddd; }
.tool > .ok { background: #111; color: var(--lime); }
.tool > .no { background: #c62828; color: #fff; }
.tool b { margin-right: 10px; font-size: 16px; }
.tool .n-input { margin-top: 7px; }
.foot { display: flex; gap: 8px; padding-top: 14px; border-top: 1px solid #ddd; }
.job { display: flex; justify-content: space-between; gap: 14px; margin-bottom: 14px; padding: 12px 18px; border-radius: 16px; background: #111; color: #fff; }
.job.done b { color: var(--lime); }
.job.error { background: #c62828; }

.usage { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; align-items: start; }
.usage > div { padding: 16px 18px; border-radius: 18px; background: #e9e9e9; }
.usage strong { display: block; margin: 6px 0; font: 40px/1 var(--num); }
dl { display: grid; grid-template-columns: 1fr auto; gap: 5px 14px; margin-top: 12px; padding-top: 12px; border-top: 1px solid #ccc; }
dd { font-weight: 800; font-variant-numeric: tabular-nums; text-align: right; }
.caches { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 14px; }
.caches div { display: grid; justify-items: start; gap: 8px; padding: 15px 16px; border-radius: 18px; background: #e9e9e9; }
.caches strong { font: 28px/1 var(--num); }
@media (max-width: 1000px) {
  nav { display: flex; flex-wrap: wrap; margin: 0; }
  nav button { height: 32px; padding: 0 10px; font-size: 14px; }
}
</style>
