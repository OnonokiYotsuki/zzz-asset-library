// 三个原型共用：读取素材、筛选、选中、预览。只读，不会改动素材库。
const { createApp, reactive, shallowReactive, computed, watch, ref, onMounted, onUnmounted, nextTick } = Vue

async function get(url, params = {}) {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== '' && v != null && v !== false) sp.set(k, v)
  const r = await fetch(url + (sp.size ? '?' + sp : ''))
  if (!r.ok) throw new Error(r.status === 502 ? '素材库没有运行，请先双击 start.bat' : `读取失败（${r.status}）`)
  return r.json()
}

const KINDS = [['image', '图片'], ['audio', '音频'], ['video', '视频']]
const CATS = { ui: '普通图片', seq: '序列帧', model: '3D 贴图', fx: '特效', map: '地图', atlas: '图集', light: '光照', other: '其他' }
const GROUPS = {
  story: '剧情插图', dialog: '对话背景', scene: '场景', role: '角色', bangboo: '邦布', monster: '敌人', weapon: '音擎和驱动盘',
  collect: '名片和收藏', interknot: '绳网', tutorial: '教程', misc: '其他界面',
}
const SORTS = [['folder', '默认顺序'], ['name', '按名称'], ['newest', '最新'], ['area', '尺寸最大']]

const S = reactive({
  kind: 'image', category: 'ui', topic: '', role: '', q: '', newIn: '', fav: false, sort: 'folder',
  items: [], total: 0, loading: false, error: '', stats: null, roles: [], portraits: {},
  view: null, // { list, i }
  playing: 0, toast: null,
})
const picked = shallowReactive(new Map())
const favs = shallowReactive(new Map(JSON.parse(localStorage.getItem('proto.favs') || '[]').map((a) => [a.id, a])))
watch(() => [...favs.values()], (v) => localStorage.setItem('proto.favs', JSON.stringify(v)))

const roleOf = (id) => S.roles.find((r) => r.id === id)
const n = (v) => (v || 0).toLocaleString('en-US')
const secs = (s) => (s == null ? '' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`)
const mb = (b) => (b < 1048576 ? (b / 1024).toFixed(0) + ' KB' : (b / 1048576).toFixed(1) + ' MB')
const topicName = (t) => GROUPS[t] || t

// 游戏里的文件名看不懂，有角色和小类时用它们当名字
function title(a) {
  if (a.note || a.title) return a.kind === 'audio' ? a.note || a.text || a.title : a.note || a.title
  if (a.model) return (a.speaker ? a.speaker + ' ' : '') + '3D 模型'
  const tail = a.topic?.split('/')[1]
  if (a.speaker && a.topic?.startsWith('role/')) return `${a.speaker} ${tail}`
  return a.name.replace(/\.\w+$/, '')
}
const dims = (a) => (a.kind === 'audio' ? a.speaker || '' : `${a.width}×${a.height}`)

function thumb(a) {
  if (a.model?.thumb) return `/api/models/${encodeURIComponent(a.model.name)}/thumb?v=${a.model.thumb}`
  return a.category === 'seq' ? `/api/assets/${a.id}/play?v=${a.size}_${a.frames}_f2` : `/api/assets/${a.id}/thumb?v=${a.size}`
}
// 小图标最多放大这么多倍，免得发糊
const limit = (a, k) => ({ maxWidth: a.width * k + 'px', maxHeight: a.height * k + 'px' })
const full = (id) => `/api/assets/${id}/file`

function query() {
  return {
    kind: S.kind, category: S.category, topic: S.topic, role: S.role, q: S.q.trim(), new_in: S.newIn, sort: S.sort,
    merge: S.kind === 'image',
  }
}

let ticket = 0
async function load(reset) {
  if (S.loading && !reset) return
  const mine = ++ticket
  if (reset) S.items = []
  S.error = ''
  if (S.fav) {
    S.items = [...favs.values()].filter((a) => a.kind === S.kind && (!S.role || a.role === S.role))
    S.total = S.items.length
    S.loading = false
    return
  }
  S.loading = true
  try {
    const d = await get('/api/assets', { ...query(), offset: reset ? 0 : S.items.length, limit: 80 })
    if (mine !== ticket) return
    S.items.push(...d.items)
    S.total = d.total
  } catch (e) {
    if (mine === ticket) S.error = e.message
  }
  if (mine === ticket) S.loading = false
}
const more = () => { if (!S.fav && !S.loading && !S.error && S.items.length < S.total) load(false) }

async function loadStats() {
  S.stats = await get('/api/stats', { kind: S.kind, merge: S.kind === 'image', role: S.role }).catch(() => null)
}

async function start({ list = true } = {}) {
  get('/api/roles').then((r) => { S.roles = r }).catch((e) => { S.error = e.message })
  get('/api/assets', { topic: 'role/全身立绘', merge: true, limit: 300 }).then((d) => {
    const best = {}
    for (const a of d.items) if (a.role && (!best[a.role] || /^IconRole\d+\.png$/.test(a.name))) best[a.role] = a
    S.portraits = best
  }).catch(() => {})
  loadStats()
  if (!list) return
  load(true)
  let t
  watch(() => [S.kind, S.category, S.topic, S.role, S.newIn, S.fav, S.sort], () => load(true))
  watch(() => S.q, () => { clearTimeout(t); t = setTimeout(() => load(true), 250) })
  watch(() => [S.kind, S.role], loadStats)
}

function setKind(k) {
  if (k === S.kind) return
  Object.assign(S, { kind: k, category: k === 'image' ? 'ui' : '', topic: '' })
}
function setCat(c) { Object.assign(S, { category: S.category === c ? '' : c, topic: '' }) }
function setTopic(t) { S.topic = S.topic === t ? (t.includes('/') ? t.split('/')[0] : '') : t }
function clearAll() { Object.assign(S, { category: '', topic: '', role: '', q: '', newIn: '', fav: false }) }

const cats = computed(() => Object.entries(S.stats?.categories || {})
  .sort((a, b) => (S.kind === 'image' ? Object.keys(CATS).indexOf(a[0]) - Object.keys(CATS).indexOf(b[0]) : 0))
  .map(([value, count]) => ({ value, label: CATS[value] || value, count })))

function tree(cat) {
  const out = new Map()
  for (const [t, count] of Object.entries(S.stats?.topics?.[cat] || {})) {
    const g = t.split('/')[0]
    if (!out.has(g)) out.set(g, { value: g, label: topicName(g), count: 0, kids: [] })
    const o = out.get(g)
    o.count += count
    if (t !== g) o.kids.push({ value: t, label: t.slice(g.length + 1), count })
  }
  return [...out.values()]
}

// 当前生效的筛选，每一个都能单独去掉
const chips = computed(() => [
  S.fav && { label: '收藏', off: () => { S.fav = false } },
  S.role && { label: roleOf(S.role)?.name || '角色', off: () => { S.role = '' } },
  S.category && { label: CATS[S.category] || S.category, off: () => Object.assign(S, { category: '', topic: '' }) },
  S.topic && { label: topicName(S.topic.split('/').pop()), off: () => { S.topic = '' } },
  S.newIn && { label: `${S.newIn} 新增`, off: () => { S.newIn = '' } },
  S.q.trim() && { label: `“${S.q.trim()}”`, off: () => { S.q = '' } },
].filter(Boolean))

let toastTimer
function toast(text, undo) {
  clearTimeout(toastTimer)
  S.toast = { text, undo }
  toastTimer = setTimeout(() => { S.toast = null }, undo ? 6000 : 2600)
}

let lastPick = -1
function pick(a, list, e) {
  const i = list ? list.indexOf(a) : -1
  if (e?.shiftKey && list && lastPick >= 0 && i >= 0) {
    for (const x of list.slice(Math.min(i, lastPick), Math.max(i, lastPick) + 1)) picked.set(x.id, x)
  } else if (picked.has(a.id)) picked.delete(a.id)
  else picked.set(a.id, a)
  lastPick = i
}
function pickMany(list) {
  const before = new Map(picked)
  for (const a of list) picked.set(a.id, a)
  const added = picked.size - before.size
  if (added) toast(`选中了 ${added} 个`, () => restore(before))
}
function restore(m) { picked.clear(); for (const [k, v] of m) picked.set(k, v) }
function clearPicked() {
  const before = new Map(picked)
  picked.clear()
  toast(`清空了 ${before.size} 个`, () => restore(before))
}
async function pickAll() {
  if (S.fav || S.items.length >= S.total) return pickMany(S.items)
  const known = new Map(S.items.map((a) => [a.id, a]))
  const ids = await get('/api/assets/ids', query())
  pickMany(ids.map((id) => known.get(id) || { id, kind: S.kind, name: String(id), size: 0 }))
}
function fav(a) {
  if (favs.has(a.id)) favs.delete(a.id)
  else favs.set(a.id, { ...a })
  if (S.fav) load(true)
}
function exportPicked() { toast(`演示：会导出 ${picked.size} 个素材`) }

const player = new Audio()
player.onended = () => { S.playing = 0 }
function play(a) {
  if (S.playing === a.id) { player.pause(); S.playing = 0; return }
  S.playing = a.id
  player.src = full(a.id)
  player.play().catch((e) => { if (e.name !== 'AbortError') { S.playing = 0; toast('这段音频放不出来') } })
}

function open(list, a) { S.view = { list, i: list.indexOf(a) } }
function step(d) {
  const v = S.view
  const i = v.i + d
  if (i < 0 || i >= v.list.length) return
  v.i = i
  if (v.list.length - i < 12 && v.list === S.items) more()
}

watch(() => !!S.view, (v) => { document.documentElement.style.overflow = v ? 'hidden' : '' })

addEventListener('keydown', (e) => {
  const typing = /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)
  if (typing) { if (e.key === 'Escape') e.target.blur(); return }
  if (e.ctrlKey || e.metaKey || e.altKey) return
  if (S.view) {
    const a = S.view.list[S.view.i]
    const act = {
      ArrowLeft: () => step(-1), ArrowRight: () => step(1), Escape: () => { S.view = null },
      ' ': () => pick(a), f: () => fav(a),
    }[e.key]
    if (act) { e.preventDefault(); e.stopImmediatePropagation(); act() }
  } else if (e.key === '/') {
    const el = document.querySelector('[data-search]')
    if (el) { e.preventDefault(); el.focus() }
  }
})

// ---------------------------------------------------------------- 指令和组件

// 透明图自动换衬底：浅色图垫深色，深色图垫浅色
function tone(img) {
  const c = document.createElement('canvas')
  c.width = c.height = 24
  const g = c.getContext('2d', { willReadFrequently: true })
  try {
    g.drawImage(img, 0, 0, 24, 24)
    const d = g.getImageData(0, 0, 24, 24).data
    let lum = 0, w = 0, clear = 0
    for (let i = 0; i < d.length; i += 4) {
      const al = d[i + 3] / 255
      if (al < 0.2) clear++
      lum += al * (0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2])
      w += al
    }
    img.parentElement.dataset.tone = clear < 12 ? 'full' : lum / (w || 1) > 150 ? 'dark' : 'light'
  } catch {}
}
const vTone = { mounted(el) { if (el.complete && el.naturalWidth) tone(el); el.addEventListener('load', () => tone(el)) } }

const vMore = {
  mounted(el, { value }) {
    const run = value || more
    el._o = new IntersectionObserver((x) => x.some((e) => e.isIntersecting) && run(), { rootMargin: '900px' })
    el._o.observe(el)
  },
  // 内容不满一屏时，加载完要再检查一次
  updated(el) { el._o.unobserve(el); el._o.observe(el) },
  unmounted(el) { el._o.disconnect() },
}

const ICONS = {
  search: 'M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13ZM15.5 15.5 21 21',
  x: 'M5 5l14 14M19 5 5 19', check: 'M4 12.5 9.5 18 20 6.5', left: 'M20 12H5M11 5l-7 7 7 7', right: 'M4 12h15M13 5l7 7-7 7',
  down: 'M12 3v12M6 10l6 6 6-6M4 21h16', image: 'M3 5h18v14H3ZM3 16l5-5 5 5 3-3 5 4', audio: 'M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4',
  video: 'M3 5h18v14H3ZM10 9l5 3-5 3Z', expand: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5', copy: 'M8 8h12v12H8ZM16 8V4H4v12h4', undo: 'M9 5 4 10l5 5M4 10h10a5 5 0 0 1 0 10h-3',
}
const SOLID = {
  star: 'M12 2.6l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.4l-5.9 3.3 1.3-6.6L2.5 9.5l6.6-.8Z', play: 'M7 4l13 8-13 8Z', pause: 'M6 4h4v16H6ZM14 4h4v16h-4Z',
}
const Ico = {
  props: { i: String, s: { default: 18 } },
  setup: (p) => () => Vue.h('svg', { class: 'ico', viewBox: '0 0 24 24', width: p.s, height: p.s, 'aria-hidden': 'true' },
    Vue.h('path', SOLID[p.i]
      ? { d: SOLID[p.i], fill: 'currentColor' }
      : { d: ICONS[p.i], fill: 'none', stroke: 'currentColor', 'stroke-width': 2.4, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' })),
}

// 官网那种圆角斜切色块：给出顶点，按实际尺寸画
function roundPoly(pts, r) {
  return pts.map((p, i) => {
    const a = pts.at(i - 1), b = pts[(i + 1) % pts.length]
    const [la, lb] = [Math.hypot(a[0] - p[0], a[1] - p[1]), Math.hypot(b[0] - p[0], b[1] - p[1])]
    const k = Math.min(p[2] ?? r, la / 2, lb / 2)
    const s = [p[0] + ((a[0] - p[0]) / la) * k, p[1] + ((a[1] - p[1]) / la) * k]
    const e = [p[0] + ((b[0] - p[0]) / lb) * k, p[1] + ((b[1] - p[1]) / lb) * k]
    return `${i ? 'L' : 'M'}${s}Q${p[0]} ${p[1]} ${e}`
  }).join('') + 'Z'
}
const Cut = {
  props: { pts: Function, r: { default: 40 }, fill: { default: 'currentColor' } },
  template: '<svg ref="el" class="cut" aria-hidden="true"><path :d="d" :fill="fill"/></svg>',
  setup(p) {
    const el = ref(), d = ref('')
    let ro
    onMounted(() => {
      ro = new ResizeObserver(() => { const b = el.value.getBoundingClientRect(); if (b.width) d.value = roundPoly(p.pts(b.width, b.height), p.r) })
      ro.observe(el.value)
    })
    onUnmounted(() => ro.disconnect())
    return { el, d }
  },
}

const Tile = {
  props: ['a', 'list'],
  emits: ['open'],
  template: `
  <figure class="tile" :class="{ on: picked.has(a.id) }" :data-id="a.id" :style="{ '--r': ratio }">
    <button class="t-main" :aria-label="title(a)" @click="go">
      <img v-if="a.kind === 'image'" v-tone :src="thumb(a)" loading="lazy" draggable="false" alt="" :style="limit(a, 1.5)">
      <span v-else class="t-film"><ico i="play" :s="26" /><b>{{ secs(a.duration) }}</b></span>
    </button>
    <button class="t-pick" :aria-pressed="picked.has(a.id)" title="选中（Shift 连选）" @click.stop="pick(a, list, $event)"><ico i="check" :s="16" /></button>
    <button class="t-fav" :aria-pressed="favs.has(a.id)" title="收藏" @click.stop="fav(a)"><ico i="star" :s="16" /></button>
    <span v-if="a.sizes > 1" class="t-n">{{ a.sizes }}</span>
    <figcaption><b :title="a.name">{{ title(a) }}</b><span>{{ dims(a) }}</span></figcaption>
  </figure>`,
  setup(p, { emit }) {
    const ratio = computed(() => Math.min(11, Math.max(0.62, (p.a.width || 16) / (p.a.height || 9))).toFixed(3))
    // 已经选了东西时，按住 Ctrl 或 Shift 点图就是选中
    const go = (e) => (e.ctrlKey || e.metaKey || e.shiftKey ? pick(p.a, p.list, e) : emit('open', p.a))
    return { ratio, go }
  },
}

const Line = {
  props: ['a', 'list'],
  template: `
  <div class="line" :class="{ on: picked.has(a.id), playing: S.playing === a.id }" :data-id="a.id">
    <button class="l-play" :aria-label="S.playing === a.id ? '暂停' : '播放'" @click="play(a)"><ico :i="S.playing === a.id ? 'pause' : 'play'" :s="16" /></button>
    <button class="l-text" @click="play(a)"><b v-if="a.speaker">{{ a.speaker }}</b><span>{{ a.text || a.title || a.name }}</span></button>
    <small>{{ topicName((a.topic || a.category || '').split('/').pop()) }}</small>
    <button class="l-btn fav" :aria-pressed="favs.has(a.id)" title="收藏" @click="fav(a)"><ico i="star" :s="16" /></button>
    <button class="l-btn" :aria-pressed="picked.has(a.id)" title="选中（Shift 连选）" @click="pick(a, list, $event)"><ico i="check" :s="16" /></button>
  </div>`,
}

const Viewer = {
  template: `
  <div v-if="a" class="viewer" role="dialog" aria-modal="true" :aria-label="title(a)">
    <div class="v-stage" @click.self="S.view = null">
      <img v-if="a.kind === 'image'" :key="shown" :src="full(shown)" :class="{ real }" :style="real ? null : limit(cur, 2.5)" alt="" @click="real = !real">
      <p v-else-if="why" class="v-why">{{ why }}</p>
      <video v-else-if="a.kind === 'video'" :key="a.id" :src="full(a.id)" controls autoplay @error="broken"></video>
      <button class="v-nav prev" :disabled="!S.view.i" aria-label="上一个" @click="step(-1)"><ico i="left" /></button>
      <button class="v-nav next" :disabled="S.view.i >= S.view.list.length - 1" aria-label="下一个" @click="step(1)"><ico i="right" /></button>
    </div>
    <aside class="v-info">
      <button class="v-x" aria-label="关闭" @click="S.view = null"><ico i="x" /></button>
      <div class="v-no">{{ S.view.i + 1 }}</div>
      <h2>{{ title(a) }}</h2>
      <p class="v-file">{{ a.name }}</p>
      <dl>
        <dt>尺寸</dt><dd>{{ cur.width }}×{{ cur.height }}</dd>
        <template v-if="cur.size"><dt>大小</dt><dd>{{ mb(cur.size) }}</dd></template>
        <template v-if="a.first_version"><dt>版本</dt><dd>{{ a.first_version }}</dd></template>
      </dl>
      <div v-if="vers.length > 1" class="v-vers">
        <button v-for="v in vers" :key="v.id" :aria-pressed="v.id === shown" :title="v.name + ' ' + v.width + '×' + v.height" @click="shown = v.id"><img v-tone :src="'/api/assets/' + v.id + '/thumb'" loading="lazy" alt=""></button>
      </div>
      <div class="v-act">
        <button class="btn lime" @click="pick(a)"><ico i="check" /> {{ picked.has(a.id) ? '取消选中' : '选中' }} <kbd>空格</kbd></button>
        <button class="btn" @click="fav(a)"><ico i="star" /> {{ favs.has(a.id) ? '取消收藏' : '收藏' }} <kbd>F</kbd></button>
        <button class="btn" @click="copy"><ico i="copy" /> 复制路径</button>
      </div>
    </aside>
    <div class="v-film film">
      <button v-for="x in near" :key="x.id" :aria-current="x.id === a.id" :aria-label="title(x)" @click="S.view.i = S.view.list.indexOf(x)">
        <img v-if="x.kind === 'image'" v-tone :src="thumb(x)" alt=""><ico v-else i="play" />
      </button>
    </div>
  </div>`,
  setup() {
    const a = computed(() => S.view && S.view.list[S.view.i])
    const near = computed(() => { const { list, i } = S.view; const s = Math.max(0, Math.min(i - 7, list.length - 15)); return list.slice(s, s + 15) })
    const vers = ref([]), shown = ref(0), real = ref(false), why = ref('')
    const broken = async () => { const r = await fetch(full(a.value.id)).catch(() => null); why.value = (r && !r.ok && (await r.json().catch(() => null))?.detail) || '这个视频放不出来' }
    watch(a, async (x) => {
      vers.value = []; real.value = false; why.value = ''
      if (!x) return
      shown.value = x.id
      const d = await get('/api/assets/' + x.id).catch(() => null)
      if (d && a.value?.id === x.id) vers.value = d.versions || []
    }, { immediate: true })
    const cur = computed(() => vers.value.find((v) => v.id === shown.value) || a.value)
    const copy = () => navigator.clipboard.writeText(`${a.value.folder}/${a.value.name}`).then(() => toast('路径已复制'))
    return { a, near, vers, shown, real, why, broken, cur, copy }
  },
}

const Extras = {
  template: `
  <viewer />
  <div v-if="S.toast" class="toast" role="status">{{ S.toast.text }}<button v-if="S.toast.undo" @click="S.toast.undo(); S.toast = null"><ico i="undo" :s="15" /> 撤销</button></div>`,
}

// 切换三个原型
const Switch = {
  props: ['now'],
  template: `<nav class="switch" aria-label="切换原型"><a v-for="x in 'abc'" :key="x" :href="x + '.html'" :aria-current="x === now ? 'page' : null">{{ x.toUpperCase() }}</a></nav>`,
}

function boot(options) {
  const app = createApp(options)
  Object.assign(app.config.globalProperties, {
    S, picked, favs, KINDS, CATS, SORTS, n, secs, mb, title, dims, thumb, full, limit, topicName, roleOf,
    setKind, setCat, setTopic, clearAll, pick, pickMany, pickAll, clearPicked, exportPicked, fav, play, open, step, load, more,
  })
  for (const [k, v] of Object.entries({ Ico, Cut, Tile, Line, Viewer, Extras, Switch })) app.component(k === 'Switch' ? 'ProtoSwitch' : k === 'Line' ? 'VoiceLine' : k, v)
  app.directive('tone', vTone)
  app.directive('more', vMore)
  app.mount('#app')
}
