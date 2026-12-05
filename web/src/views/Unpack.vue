<template>
  <side-page>
    <template #side>
      <h1>解包</h1>
      <template v-if="running">
        <div class="count">{{ job.total ? Math.floor(percent) : '-' }}<small v-if="job.total">%</small></div>
        <p>{{ job.title }}进行中{{ eta && `，还要${eta}` }}</p>
        <button class="btn go" @click="cancel">停止</button>
      </template>
      <template v-else>
        <div class="count ver">{{ version.main }}</div>
        <p>当前游戏版本<template v-if="version.rev">，资源 {{ version.rev }}</template></p>
        <button class="btn go" :disabled="!ready" @click="start()">{{ hasDone ? '检查更新并解包' : '开始解包' }}</button>
        <n-popconfirm v-if="hasDone" @positive-click="start(true)">
          <template #trigger><button class="again" :disabled="!ready">全部重新解包</button></template>
          把勾选类型的所有文件重新处理一遍，标签、收藏和备注都会保留。改了“只解包这些路径”或更新了 AnimeStudio 后可以用。确定吗？
        </n-popconfirm>
      </template>
    </template>

    <div class="sheet">
      <section v-if="problem" class="card warn"><b>{{ problem }}</b><router-link class="btn lime" to="/settings">去设置</router-link></section>

      <section v-if="job" class="card now">
        <h2>{{ job.title }}<em :class="job.status">{{ STATUS[job.status] }}</em></h2>
        <div v-if="running" class="track" :class="{ busy: !job.total }"><i :style="{ width: (job.total ? percent : 100) + '%' }"></i></div>
        <p>{{ job.phase }}</p>
        <p v-if="job.total && job.kind !== 'tools'" class="faint ellipsis">{{ num(job.done) }} / {{ num(job.total) }}{{ job.errors ? `，失败 ${num(job.errors)}` : '' }}{{ job.current && ` · ${job.current}` }}</p>
        <ul v-if="results.length">
          <li v-for="r in results" :key="r.name"><b>{{ r.name }}</b>新增 {{ num(r.added) }}，更新 {{ num(r.updated) }}，移除 {{ num(r.removed) }}，失败 {{ num(r.errors) }}</li>
        </ul>
        <details :open="job.status === 'error'"><summary>详细记录</summary><pre>{{ job.log.join('\n') }}</pre></details>
      </section>

      <section class="card">
        <h2>解包哪些内容</h2>
        <div class="kinds">
          <button v-for="k in KINDS" :key="k.id" :aria-pressed="kinds.includes(k.id)" @click="kinds = flip(kinds, k.id)">
            <span>{{ k.name }}<ico i="check" /></span>
            <strong>{{ k.id === 'model' ? '3D' : num(counts[k.id]) }}</strong>
            <small>{{ k.note }}</small>
            <small v-if="left(k.src)" class="left">{{ left(k.src) }}</small>
          </button>
        </div>
        <template v-if="kinds.includes('image') && types">
          <h3>图片种类 <button @click="picked = all">全选</button><button @click="picked = units('ui')">只要普通图片</button><button @click="picked = []">清空</button></h3>
          <div class="cats" :class="{ fine }">
            <template v-for="c in IMAGE_CATEGORIES" :key="c.value">
              <button class="plain" :aria-pressed="state(c.value)" :title="c.hint" @click="flipAll(c.value)">{{ c.label }}<small v-if="fine">{{ sizeOf(types[c.value]) }}</small></button>
              <div v-if="fine">
                <button v-for="t in types[c.value]" :key="t.id" :aria-pressed="picked.includes(t.id)" @click="picked = flip(picked, t.id)">{{ topicLabel(t.id.split('/')[1]) }}<small>{{ sizeOf([t]) }}</small></button>
              </div>
            </template>
          </div>
          <p v-if="fine && sizeOf(Object.values(types).flat())" class="dim">数字是已经解出来的大小。</p>
          <div v-if="unused.size" class="unused">
            <span>没选的图片还占着 <b>{{ formatSize(unused.size) }}</b></span>
            <n-popconfirm :disabled="running || !picked.length" @positive-click="clean">
              <template #trigger><button class="btn lime" :disabled="running || !picked.length">删掉，腾出空间</button></template>
              <div class="ask">
                要删掉没选的 {{ unused.ids.length }} 类图片吗？收藏的图片会留下。以后想要，选上再解包一次就能恢复，标签和备注也还在。
                <template v-if="unused.ids.some((u) => u.startsWith('model/'))"><br />其中有 3D 贴图，删掉后对应的 3D 模型会没有颜色。</template>
              </div>
            </n-popconfirm>
          </div>
        </template>
        <p class="dim">
          {{ hasDone ? '只处理新增或变化过的文件。没选的不会导出，已经解出来的会保留。' : '第一次要处理约 1 万个文件，需要较长时间。中途关掉也没关系，下次会接着做。' }}
          <template v-if="kinds.includes('model')">3D 模型大约要半小时，游戏更新后要再选上解包一次。</template>
        </p>
      </section>

      <section v-if="summary.errors?.length" class="card">
        <details>
          <summary><h2>失败的文件</h2><b>{{ summary.errors.length }}</b></summary>
          <details v-for="e in summary.errors" :key="e.key"><summary class="mono">{{ e.key }}</summary><pre>{{ e.error }}</pre></details>
        </details>
      </section>

      <section v-if="summary.runs?.length" class="card">
        <h2>最近的解包</h2>
        <div class="runs">
          <table>
            <thead><tr><th>时间</th><th>版本</th><th>内容</th><th>新增</th><th>更新</th><th>移除</th><th>失败</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in summary.runs" :key="r.id">
                <td>{{ r.started_at.slice(0, 16) }}</td><td>{{ r.version }}</td>
                <td>{{ r.kinds.split(',').map((k) => KINDS.find((x) => x.id === k)?.name || k).join('、') }}</td>
                <td>{{ num(r.added) }}</td><td>{{ num(r.updated) }}</td><td>{{ num(r.removed) }}</td><td>{{ num(r.errors) }}</td>
                <td>{{ STATUS[r.status] || r.status }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </side-page>
</template>

<script setup>
import { computed, inject, onMounted, onUnmounted, ref } from 'vue'
import { NPopconfirm } from 'naive-ui'
import { api, formatSize, IMAGE_CATEGORIES, num, topicLabel } from '../api'
import { msg } from '../store'
import { Ico } from '../ui'
import SidePage from '../components/SidePage.vue'

const KINDS = [
  { id: 'image', name: '图片', src: 'blk', note: '立绘、图标、贴图' },
  { id: 'audio', name: '音频', src: 'pck', note: '语音、音乐、音效' },
  { id: 'video', name: '视频', src: 'usm', note: '剧情、教学、抽卡' },
  { id: 'model', name: '3D 模型', note: '可不选，看的时候会现解' },
]
const STATUS = { running: '进行中', done: '完成', cancelled: '已停止', error: '出错' }
const job = inject('job')
const check = ref(null)
const summary = ref({})
const counts = ref({})
const kinds = ref(['image', 'audio', 'video'])
const types = ref(null) // 每个图片种类能单独选的小类
const picked = ref([])
const flip = (list, v) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])

const units = (cat) => types.value[cat].map((t) => t.id)
const all = computed(() => IMAGE_CATEGORIES.flatMap((c) => units(c.value)))
const fine = computed(() => all.value.length > IMAGE_CATEGORIES.length)
function state(cat) {
  const n = units(cat).filter((u) => picked.value.includes(u)).length
  return n === units(cat).length ? 'true' : n ? 'mixed' : 'false'
}
function flipAll(cat) {
  const rest = picked.value.filter((u) => !units(cat).includes(u))
  picked.value = state(cat) === 'true' ? rest : [...rest, ...units(cat)]
}
function sizeOf(list) {
  const size = list.reduce((n, t) => n + t.size, 0)
  return size ? formatSize(size) : ''
}
// 已经解出来、现在没选的
const unused = computed(() => {
  const list = Object.values(types.value).flat().filter((t) => t.free && !picked.value.includes(t.id))
  return { ids: list.map((t) => t.id), size: list.reduce((n, t) => n + t.free, 0) }
})
const clean = () => work(() => api.post('/api/job/clean', { drop: unused.value.ids, keep: picked.value }))
async function loadTypes() {
  const [s, t] = await Promise.all([
    api.get('/api/settings'),
    // 后端还没重启成新版时，只能选大类
    api.get('/api/image-types').catch(() => Object.fromEntries(IMAGE_CATEGORIES.map((c) => [c.value, [{ id: c.value }]]))),
  ])
  types.value = t
  const on = s.image_categories
  picked.value = on ? IMAGE_CATEGORIES.flatMap((c) => units(c.value).filter((u) => on.includes(c.value) || on.includes(u))) : all.value
}

// 3.4.0.21051953 → 大字 3.4.0，修订号另起一行
const version = computed(() => {
  const v = check.value?.version || summary.value.runs?.[0]?.version || '-'
  const m = v.match(/^(\d+\.\d+\.\d+)\.(\d+)$/)
  return m ? { main: m[1], rev: m[2] } : { main: v, rev: '' }
})
const running = computed(() => job.value?.status === 'running')
const hasDone = computed(() => KINDS.some((k) => summary.value.counts?.[k.src]?.done))
const ready = computed(() => kinds.value.length && (!kinds.value.includes('image') || picked.value.length))
const problem = computed(() => {
  const c = check.value
  if (!c) return ''
  return !c.game.ok ? '没找到游戏，先填好游戏目录' : !c.animestudio.ok ? 'AnimeStudio 还不能用，解不了图片' : !c.vgmstream.ok ? 'vgmstream 还不能用，音频播放不了' : ''
})
function left(src) {
  const { pending, error } = summary.value.counts?.[src] || {}
  return [pending && `${num(pending)} 个文件待处理`, error && `${num(error)} 个文件失败`].filter(Boolean).join('，')
}
const results = computed(() => KINDS.map((k) => ({ name: k.name, ...job.value.stats[k.id] })).filter((r) => r.added !== undefined))
const percent = computed(() => (job.value?.total ? (job.value.done / job.value.total) * 100 : 0))
const eta = computed(() => {
  const j = job.value
  if (!j.done || !j.total || j.kind === 'tools') return ''
  const secs = ((Date.now() / 1000 - j.phase_started) / j.done) * (j.total - j.done)
  if (secs < 60) return '不到 1 分钟'
  return secs < 3600 ? ` ${Math.round(secs / 60)} 分钟` : ` ${(secs / 3600).toFixed(1)} 小时`
})

async function work(fn) {
  try { await fn() } catch (e) { msg.error(e.message) }
}
const loadSummary = () => work(async () => { summary.value = await api.get('/api/sources/summary') })
const loadCounts = () => work(async () => { counts.value = (await api.get('/api/stats')).counts })
const start = (force = false) => work(() => api.post('/api/job/unpack', { kinds: kinds.value, categories: picked.value, force }))
const cancel = () => work(() => api.post('/api/job/cancel'))

let timer
onMounted(() => {
  loadSummary()
  loadCounts()
  work(async () => { check.value = await api.get('/api/settings/check') })
  work(loadTypes)
  timer = setInterval(() => { if (running.value) loadSummary() }, 5000)
})
const off = inject('onJobFinished')(() => { loadSummary(); loadCounts(); work(loadTypes) })
onUnmounted(() => { clearInterval(timer); off() })
</script>

<style scoped>
.count small { font-size: 50px; }
.ver { font-size: 84px; }
.go { height: 46px; margin-top: 18px; padding: 0 22px; border-radius: 23px; font-size: 16px; }
.again { display: block; margin: 14px 0 0 4px; font-weight: 800; text-decoration: underline; }

.warn { box-shadow: inset 0 0 0 2px var(--lime); display: flex; align-items: center; justify-content: space-between; gap: 16px; background: #111; color: #fff; font-size: 16px; }
.now { background: #111; color: #fff; box-shadow: inset 0 0 0 2px #777; }
em { margin-left: 12px; padding: 4px 11px; border-radius: 13px; background: #fff; color: #111; font-size: 13px; font-style: normal; vertical-align: 2px; }
em.done, em.running { background: var(--lime); }
em.error { background: #ff5a4f; }
.track { height: 14px; margin-bottom: 12px; overflow: hidden; border-radius: 7px; background: #3a3a3a; }
.track i { display: block; height: 100%; border-radius: 7px; background: var(--lime); transition: width .5s; }
.busy i { animation: busy 1s infinite alternate; }
@keyframes busy { to { opacity: .35; } }
.faint { color: #aaa; }
ul { margin: 10px 0 0; padding: 0; list-style: none; }
li b { display: inline-block; width: 5em; color: var(--lime); }

.kinds { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
.kinds button { display: flex; flex-direction: column; padding: 15px 18px; border-radius: 18px; background: #e9e9e9; text-align: left; }
.kinds button:hover { background: #dcdcdc; }
.kinds span { display: flex; justify-content: space-between; font-size: 16px; font-weight: 900; }
.kinds .ico { opacity: 0; color: var(--lime); }
.kinds strong { margin: 6px 0; font: 40px/1 var(--num); }
.kinds [aria-pressed=true] { background: #111; color: #fff; }
.kinds [aria-pressed=true]:hover { background: #2b2b2b; }
.kinds [aria-pressed=true] .ico { opacity: 1; }
.kinds .left { font-weight: 800; }
h3 { display: flex; align-items: center; gap: 14px; margin: 22px 0 10px; font-size: 15px; }
h3 button { font-size: 13px; font-weight: 700; text-decoration: underline; }
.cats, .cats div { display: flex; flex-wrap: wrap; gap: 7px; }
.fine { display: grid; grid-template-columns: 176px minmax(0, 1fr); gap: 12px 16px; align-items: start; }
.fine .plain { justify-content: space-between; }
.fine small { font-weight: 400; font-variant-numeric: tabular-nums; }
.plain[aria-pressed=mixed] { background: var(--lime); }
.plain[aria-pressed=mixed]:hover { background: #111; }
.cats div button { display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 12px; border-radius: 17px; background: #ebebeb; color: #666; font-weight: 700; }
.cats div button:hover { background: #dcdcdc; }
.cats div [aria-pressed=true] { background: var(--lime); color: #111; }
.cats div [aria-pressed=true]:hover { background: #c6e600; }
.unused { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px; margin-top: 14px; padding: 12px 14px 12px 20px; border-radius: 18px; background: #111; color: #fff; font-weight: 800; }
.unused b { margin-left: 4px; font: 24px/1 var(--num); color: var(--lime); }
.unused button:disabled { opacity: .4; }
.ask { max-width: 320px; }
.card > .dim { margin-top: 16px; }

details details { padding: 4px 0; }
summary { cursor: pointer; font-weight: 800; }
summary h2 { display: inline; }
summary b { margin-left: 8px; font: 20px/1 var(--num); color: #6b6b6b; }
.card > details[open] > summary { margin-bottom: 10px; }
.now details { margin-top: 12px; }
pre { max-height: 260px; margin: 8px 0 0; overflow: auto; padding: 12px 14px; border-radius: 12px; background: #262626; color: #eee; font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
.runs { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; white-space: nowrap; }
th, td { padding: 8px 14px 8px 0; text-align: left; }
th { font-size: 13px; color: var(--text-dim); }
td { border-top: 1px solid #ddd; font-variant-numeric: tabular-nums; }
@media (max-width: 1000px) {
  .count { font-size: 40px; }
  .count small { font-size: 24px; }
  .go, .again { margin: 0; }
  .fine { grid-template-columns: minmax(0, 1fr); }
}
</style>
