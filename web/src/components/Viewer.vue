<template>
  <div ref="root" class="viewer" :class="{ bare }" role="dialog" aria-modal="true" :aria-label="titleOf(card)" tabindex="-1">
    <div class="stage" @click.self="close">
      <template v-if="a">
        <frame-player v-if="a.category === 'seq' && !sheet" ref="player" :key="a.id" :asset="a" @info="(v) => (anim = v)" @edited="refresh" />
        <model-viewer v-else-if="in3d" :key="`3d${a.id}`" :asset-id="a.id" />
        <zoom-image v-else-if="a.kind === 'image'" :key="a.id" :asset="a" :from="a.id === first.id ? from : null" @close="close" @step="step" />
        <video-player v-else-if="a.kind === 'video' && a.video_playable" :key="`v${a.id}`" ref="player" :asset="a" />
        <p v-else-if="a.kind === 'video'" class="why">游戏视频是加密的。到 <router-link to="/settings">设置</router-link> 里安装 hoyo-usm 后就能在这里直接播放、导出 mp4；现在可以先下载原始 .usm。</p>
        <div v-else class="voice">
          <button :aria-label="playing === a.id ? '暂停' : '播放'" @click="togglePlay(a)"><ico :i="playing === a.id ? 'pause' : 'play'" :s="44" /></button>
          <p v-if="a.text">{{ a.text }}</p>
          <p v-if="decoding === a.id" class="wait">首次播放需要解码，稍等一下…</p>
        </div>
      </template>
      <button class="nav prev" :disabled="!can(-1)" aria-label="上一个" @click="step(-1)"><ico i="left" /></button>
      <button class="nav next" :disabled="!can(1)" aria-label="下一个" @click="step(1)"><ico i="right" /></button>
    </div>

    <div class="head">
      <b>{{ view.from + view.i + 1 }}</b>
      <button :aria-pressed="!bare" title="显示或收起信息（I）" aria-label="信息" @click="bare = !bare"><ico i="info" /></button>
      <button title="关闭（Esc）" aria-label="关闭" @click="close"><ico i="x" /></button>
    </div>
    <aside v-show="!bare">
      <template v-if="a">
        <h2>{{ titleOf(a) }}</h2>
        <div class="acts three">
          <button class="btn" title="导出到文件夹" @click="exportOne"><ico i="down" :s="16" /> 导出 <kbd>E</kbd></button>
          <button class="btn" :aria-pressed="picked.has(card.id)" @click="pick(card)"><ico i="check" :s="16" /> 选中 <kbd>S</kbd></button>
          <button class="btn" :aria-pressed="!!a.favorite" @click="toggleFav"><ico i="star" :s="16" /> 收藏 <kbd>F</kbd></button>
        </div>
        <button v-if="a.category === 'seq' || a.model" class="btn white" @click="sheet = !sheet">{{ a.model ? (sheet ? '看 3D 模型' : '看贴图') : sheet ? '播放动画' : '看整张图' }}</button>

        <div v-if="a.versions.length > 1">
          <h3>{{ a.model ? '这个模型的贴图' : '这张图的全部版本' }}</h3>
          <div class="vers">
            <button v-for="v in a.versions" :key="v.id" :aria-pressed="isCurrent(v)" :title="`${v.folder}/${v.name}\n${v.width}×${v.height}`" @click="pickVersion(v)">
              <span><img v-tone :src="thumbUrl(v)" loading="lazy" alt="" /></span><small class="ellipsis">{{ versionLabel(v) || `${v.width}×${v.height}` }}</small>
            </button>
          </div>
        </div>

        <div class="acts">
          <template v-if="a.category === 'seq' && anim">
            <button class="plain" :disabled="!!making" @click="downloadVideo('mp4')">{{ making === 'mp4' ? '正在生成…' : '下载视频' }}</button>
            <button class="plain" :disabled="!!making" title="webp 格式，保留透明背景" @click="downloadVideo('webp')">{{ making === 'webp' ? '正在生成…' : '下载动图' }}</button>
          </template>
          <a class="plain" :href="`${fileUrl(a.id)}?download=true`">{{ a.kind === 'video' ? (a.video_playable ? '下载 mp4' : '下载原始 .usm') : a.category === 'seq' ? '下载原图' : '下载' }}</a>
          <a v-if="a.kind === 'video' && a.video_playable" class="plain" :href="`${fileUrl(a.id)}?download=true&raw=true`">下载原始 .usm</a>
          <button v-if="a.kind !== 'audio'" class="plain" @click="reveal">在资源管理器中显示</button>
        </div>

        <label>备注名<n-input v-model:value="note" placeholder="会用作导出文件名" @blur="saveNote" @keyup.enter="saveNote" /></label>
        <label>标签<n-select :value="a.tags.map((t) => t.name)" multiple filterable tag :options="tags.map((t) => ({ label: t.name, value: t.name }))" placeholder="选择或输入新标签" @update:value="setTags" /></label>

        <dl>
          <template v-for="[k, v] in facts" :key="k"><dt>{{ k }}</dt><dd>{{ v }}</dd></template>
        </dl>
      </template>
      <p v-else-if="failed">{{ failed }}</p>
    </aside>

    <div class="strip" @wheel.prevent="onStripWheel">
      <button v-for="x in near" :key="x.id" :aria-current="x === card || null" :aria-label="titleOf(x)" @click="step(view.list.indexOf(x) - view.i)">
        <img v-if="x.kind === 'image'" v-tone :src="x.model?.thumb ? `/api/models/${encodeURIComponent(x.model.name)}/thumb?v=${x.model.thumb}` : thumbUrl(x)" alt="" /><video-thumb v-else-if="x.kind === 'video'" :asset="x" /><ico v-else i="audio" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue'
import { NInput, NSelect } from 'naive-ui'
import { api, fileUrl, formatDuration, formatSize, IMAGE_CATEGORIES, seqFormat, thumbUrl, titleOf, topicLabel } from '../api'
import { decoding, loadTags, merge, msg, pick, picked, playing, tags, togglePlay, view } from '../store'
import { Ico, move, seat, vTone } from '../ui'
import FramePlayer from './FramePlayer.vue'
import VideoPlayer from './VideoPlayer.vue'
import VideoThumb from './VideoThumb.vue'
import ZoomImage from './ZoomImage.vue'

const card = computed(() => view.value.list[view.value.i]) // 列表里的那一项
const id = ref(null) // 正在看的素材，可能是同一张图的其他版本
const a = ref(null)
const failed = ref('')
const note = ref('')
const player = ref(null) // 正在播放的视频或序列帧
const bare = ref(localStorage.getItem('zzz.bare') === '1') // 收起信息栏
watch(bare, (v) => localStorage.setItem('zzz.bare', v ? '1' : '0'))
const sheet = ref(false) // 看整张图：序列帧不播放，3D 贴图不显示模型
const in3d = computed(() => !!a.value?.model && !sheet.value)
const ModelViewer = defineAsyncComponent({ // 3D 库比较大，用到才加载
  loader: () => import('./ModelViewer.vue'),
  onError: (_e, _retry, fail) => {
    sheet.value = true
    msg.error('没有加载成功，请刷新页面再试')
    fail()
  },
})

// ---- 打开和切换
const near = computed(() => {
  const { list, i } = view.value
  const from = Math.max(0, Math.min(i - 7, list.length - 15))
  return list.slice(from, from + 15)
})
const close = () => { view.value = null }
const inList = (d) => !!view.value.list[view.value.i + d]
const can = (d) => inList(d) || !!view.value.pager?.can(d)
async function step(d) {
  const v = view.value
  if (v.turning || !can(d)) return
  if (inList(d)) { view.value = { ...v, i: v.i + d }; return }
  // 这一页看完了，翻到前一页或后一页接着看
  v.turning = true
  const list = await v.pager.turn(d)
  v.turning = false
  if (view.value === v && list.length) view.value = { ...v, list, from: v.pager.before(), i: d > 0 ? 0 : list.length - 1 }
}
let rolled = 0
function onStripWheel(e) {
  rolled += e.deltaMode ? e.deltaY * 30 : e.deltaY
  if (Math.abs(rolled) < 60) return
  step(Math.sign(rolled))
  rolled = 0
}

let byVersion = false // 点的是这个模型的某张贴图
async function load(v) {
  // 列表里是一张张贴图时先看贴图；是模型卡片时直接看 3D
  const flat = byVersion || !merge.value
  byVersion = false
  failed.value = ''
  anim.value = null
  try {
    const asset = await api.get(`/api/assets/${v}`)
    if (id.value !== v || !view.value) return // 连续切换时丢掉过时的结果
    sheet.value = !!asset.model && flat
    a.value = asset
    note.value = asset.note
  } catch (e) {
    a.value = null
    failed.value = e.message
  }
}

// ---- 同一张图的其他版本
function pickVersion(v) {
  if (a.value.model) {
    if (v.id === a.value.id) sheet.value = true
    else byVersion = true
  }
  id.value = v.id
}
// 完全一样的版本只列一个，所以按内容而不是 id 判断
const isCurrent = (v) => !in3d.value && ['name', 'width', 'height', 'size'].every((k) => v[k] === a.value[k])
function versionLabel(v) {
  if (a.value.category === 'ui') {
    const part = v.name.match(/^Mindscape_\d{4}_(.+)\.png$/)?.[1] // 意象影画是几张不同的图，标上编号
    const cut = v.folder.includes('/Texture2D/') ? '带透明边' : v.folder.includes('/Sprite/') ? '裁好的' : ''
    return [part, cut].filter(Boolean).join(' · ')
  }
  // 序列帧显示名字里不同的部分，如 BagBig
  const names = a.value.versions.map((x) => x.name.replace(/\.png$/, ''))
  let n = 0
  while (names.every((x) => x[n] && x[n] === names[0][n])) n++
  return v.name.replace(/\.png$/, '').slice(n).replace(/^_/, '') || '原图'
}

// ---- 序列帧下载
const anim = ref(null) // 认出格子后的播放速度 { fps }
const making = ref('') // 正在生成的格式
async function downloadVideo(fmt) {
  const url = `/api/assets/${a.value.id}/video?fps=${anim.value.fps}&fmt=${fmt}`
  const fallback = `${a.value.name.replace(/\.png$/, '')}.${fmt}`
  making.value = fmt
  try {
    // 先等文件生成好，出错时能看到原因
    const r = await fetch(url)
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '生成失败')
    const blob = URL.createObjectURL(await r.blob())
    const name = /filename(?:\*=utf-8''|=")([^;"]+)/i.exec(r.headers.get('content-disposition'))?.[1]
    Object.assign(document.createElement('a'), { href: blob, download: name ? decodeURIComponent(name) : fallback }).click()
    setTimeout(() => URL.revokeObjectURL(blob), 60000)
  } catch (e) {
    msg.error(e.message)
  } finally {
    making.value = ''
  }
}

// ---- 改动，同时更新列表里的那一项
function accept(asset) {
  if (a.value?.id === asset.id) a.value = asset
  const item = view.value?.list.find((x) => x.id === asset.id)
  if (item) Object.assign(item, { favorite: asset.favorite, note: asset.note, tags: asset.tags, frames: asset.frames })
}
async function work(fn) {
  try { return await fn() } catch (e) { msg.error(e.message) }
}
const refresh = () => work(async () => accept(await api.get(`/api/assets/${a.value.id}`)))
const patch = (data, x = a.value) => work(async () => accept(await api.patch(`/api/assets/${x.id}`, data)))
function toggleFav() {
  const x = a.value?.id === id.value ? a.value : card.value // 刚切过来还没读完时，不能收藏到上一个
  patch({ favorite: !x.favorite }, x)
}
const saveNote = () => { if (a.value && note.value !== a.value.note) patch({ note: note.value }) }
const setTags = (names) => work(async () => {
  const { id: now, tags: old } = a.value
  const have = old.map((t) => t.name)
  await api.post('/api/assets/batch', { ids: [now], add_tags: names.filter((n) => !have.includes(n)), remove_tag_ids: old.filter((t) => !names.includes(t.name)).map((t) => t.id) })
  accept(await api.get(`/api/assets/${now}`))
  loadTags()
})
const exportOne = () => work(async () => {
  const r = await api.post('/api/export/folder', { ids: [a.value.id], seq: seqFormat.value })
  if (r.failed?.length) msg.error(r.failed[0].error)
  else msg.success('已导出到 ' + r.target)
})
const reveal = () => work(() => api.post('/api/open-folder', { which: 'asset', id: a.value.id }))

const facts = computed(() => {
  const x = a.value
  const [top, sub] = (x.topic || '').split('/')
  const cat = IMAGE_CATEGORIES.find((c) => c.value === x.category)?.label || x.category
  return [
    [x.kind === 'audio' ? '说话人' : '角色', x.speaker], ['台词', x.text], ['种类', [...new Set([cat, topicLabel(top), sub])].filter(Boolean).join(' / ')],
    ['尺寸', x.kind !== 'audio' && `${x.width}×${x.height}`], ['时长', x.kind === 'video' && formatDuration(x.duration)], ['大小', formatSize(x.size)],
    [x.kind === 'audio' ? 'Wwise ID' : '文件名', x.name], ['原名', x.title], ['目录', x.folder], ['语言', x.kind === 'audio' && x.lang], ['所在 Bank', x.bank_id],
    ['来源文件', x.source?.key], ['首次出现', x.first_version], ['最近改动', x.updated_version], ['导出文件名', x.export_name], ['状态', x.removed && '游戏中已移除'],
  ].filter((f) => f[1])
})

watch(() => card.value?.id, (v) => { byVersion = false; id.value = v }, { immediate: true })
watch(id, load, { immediate: true })

// ---- 快捷键
const root = ref(null)
// 空格：能播放的就播放或暂停，图片就选中
function playOrPick() {
  if (a.value?.kind === 'audio') togglePlay(a.value)
  else if (player.value) player.value.toggle()
  else if (card.value.kind === 'image') pick(card.value)
}
function onKey(e) {
  if (e.ctrlKey || e.altKey || e.metaKey || document.querySelector('.pal')) return
  if (e.target.closest?.('input, textarea, [contenteditable], [role=slider], .n-slider, .n-base-selection')) return
  const act = {
    ArrowLeft: () => step(-1), ArrowRight: () => step(1), Escape: close, ' ': playOrPick,
    s: () => pick(card.value), f: toggleFav, e: () => a.value?.id === id.value && exportOne(), i: () => { bare.value = !bare.value },
  }[e.key]
  if (!act) return
  e.preventDefault()
  e.stopPropagation()
  if (!e.repeat || e.key.startsWith('Arrow')) act() // 按住时只有切换会连续
}
const back = document.activeElement
const first = card.value
let seen = first
// 普通图片在列表里的位置。看不见的不算
function spot(x) {
  const img = x.kind === 'image' && x.category !== 'seq' && !x.model && document.querySelector(`.shelves [data-id="${x.id}"] .main img`)
  const b = img && img.getBoundingClientRect()
  if (!b?.width || b.bottom < 58 || b.top > innerHeight) return null
  return { x: b.left + b.width / 2, y: b.top + b.height / 2, w: x.width * Math.min(b.width / x.width, b.height / x.height), src: img.currentSrc }
}
let from = spot(first)
watch(card, (v) => { from = null; if (v) seen = v })
let el
onMounted(() => { el = root.value; el.focus({ preventScroll: true }); addEventListener('keydown', onKey, true) })
onUnmounted(() => {
  removeEventListener('keydown', onKey, true)
  // 列表停在刚看到的那一个
  const tile = seen !== first && document.querySelector(`.shelves [data-id="${seen.id}"]`)
  tile?.scrollIntoView?.({ block: 'center' })
  ;((tile && tile.querySelector('button')) || back)?.focus?.({ preventScroll: true })
  // 图片缩回列表里的位置，其他的淡出
  const plate = el.querySelector('.plate'), to = plate && spot(seen)
  if (to) move(plate, { transform: seat(plate, to) }, 240)
  else move(el.querySelector('.stage'), { opacity: 0 }, 160)
})
</script>

<style scoped>
.viewer { --side: 152px; position: fixed; inset: 0; z-index: 60; display: grid; grid: minmax(0, 1fr) auto / minmax(0, 1fr) 360px; outline: none; box-shadow: none; color: #fff; }
.viewer::before { content: ""; position: absolute; inset: 0; z-index: -1; background: var(--hatch); }
/* 打开和关闭：底色淡入淡出，信息栏和胶片条从边上进出，图片盖在它们上面飞 */
.v-leave-active { pointer-events: none; }
.v-enter-active::before, .v-leave-active::before, :is(.v-enter-active, .v-leave-active) :is(.head, .nav) { transition: opacity .14s; }
:is(.v-enter-active, .v-leave-active) :is(aside, .strip) { transition: translate .24s cubic-bezier(.2, .8, .2, 1); }
:is(.v-enter-active, .v-leave-active) :is(.stage, .zoomer) { z-index: 2; overflow: visible; }
.v-enter-from::before, .v-leave-to::before, :is(.v-enter-from, .v-leave-to) :is(.head, .nav) { opacity: 0; }
:is(.v-enter-from, .v-leave-to) aside { translate: 100% 0; }
:is(.v-enter-from, .v-leave-to) .strip { translate: 0 100%; }
.viewer.bare { grid-template-columns: minmax(0, 1fr); }
.stage { position: relative; display: grid; place-items: center; overflow: hidden; container-type: size; }
.stage > div:not(.zoomer) { width: calc(100% - 152px); height: calc(100% - 48px); }
.why { max-width: 30em; font-size: 17px; font-weight: 700; text-align: center; }
.why a { color: var(--lime); }
.wait { position: absolute; bottom: 14px; color: #ccc; }
.voice { display: grid; place-content: center; justify-items: center; gap: 26px; font-size: 20px; font-weight: 800; text-align: center; }
.voice button { display: grid; place-items: center; width: 120px; height: 120px; border-radius: 60px; background: var(--lime); color: #111; }
.nav { position: absolute; top: calc(50% - 22px); display: grid; place-items: center; width: 52px; height: 44px; border-radius: 12px; transform: skewX(-18deg); background: #fff; color: #111; }
.nav .ico { transform: skewX(18deg); }
.nav:hover:enabled { background: var(--lime); }
.prev { left: 16px; }
.next { right: 16px; }

/* 信息栏滚动时，编号和按钮留在上面 */
.head { position: absolute; right: 0; top: 0; z-index: 1; display: flex; gap: 8px; width: 360px; padding: 18px 18px 0 22px; color: #111; pointer-events: none; }
.head b { margin-right: auto; font: 56px/.9 var(--num); }
.head button { display: grid; place-items: center; width: 38px; height: 38px; border-radius: 19px; background: #111; color: #fff; pointer-events: auto; }
.head button:hover { background: #444; }
.head button[aria-pressed=true] { color: var(--lime); }
.bare .head { width: auto; }
.bare .head b { display: none; }
.bare .head button { background: #fff; color: #111; }
.bare .head button:hover { background: var(--lime); }
aside { display: flex; flex-direction: column; gap: 14px; overflow: auto; padding: 4px 22px 22px; border-top: 76px solid var(--lime); border-radius: 34px 0 0 0; background: var(--lime); color: #111; }
aside > * { flex: none; }
h2 { font-size: 22px; line-height: 1.25; overflow-wrap: anywhere; }
h3, label { font-size: 13px; font-weight: 800; }
label { display: grid; gap: 4px; }
.acts { display: flex; flex-wrap: wrap; gap: 7px; }
.three { display: grid; grid-template-columns: repeat(3, 1fr); }
.three .btn { justify-content: center; padding: 0; }
.btn[aria-pressed=true] { color: var(--lime); }
.white { background: #fff; color: #111; box-shadow: none; }
.white:hover { background: #f3f3f3; }
a.plain { color: inherit; text-decoration: none; }
a.plain:hover { color: #fff; }
.vers { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; max-height: 220px; margin-top: 6px; padding: 3px; overflow: auto; }
.vers span { display: block; aspect-ratio: 1; overflow: hidden; border-radius: 10px; background: #fff; }
.vers span[data-tone=dark] { background: #2c2c2c; }
.vers img { width: 100%; height: 100%; object-fit: contain; }
.vers small { display: block; font-size: 11px; }
.vers button[aria-pressed=true] span { box-shadow: 0 0 0 3px #111; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 3px 14px; font-size: 13px; }
dt { white-space: nowrap; }
dd { font-weight: 700; overflow-wrap: anywhere; }

.strip { grid-column: 1 / -1; display: flex; justify-content: center; gap: 6px; overflow: hidden; padding: 22px 12px; background: var(--hole) 0 5px / 26px 12px repeat-x, var(--hole) 0 calc(100% - 4px) / 26px 12px repeat-x, #0b0b0b; }
.strip button { flex: 0 1 92px; display: grid; place-items: center; height: 56px; overflow: hidden; border-radius: 8px; background: #222; opacity: .55; }
.strip button[data-tone=light] { background: #dcdcdc; }
.strip img { width: 100%; height: 56px; object-fit: cover; }
.strip button:hover { opacity: 1; }
.strip button[aria-current] { opacity: 1; box-shadow: 0 0 0 3px var(--lime); }
@media (max-width: 800px) {
  .viewer { --side: 16px; grid: minmax(0, 1fr) 42vh / minmax(0, 1fr); }
  .viewer.bare { grid-template-rows: minmax(0, 1fr) auto; }
  .stage > div:not(.zoomer) { width: 100%; height: 100%; }
  .nav { width: 42px; }
  .prev { left: 8px; }
  .next { right: 8px; }
  .head { width: auto; }
  .head button { background: #fff; color: #111; }
  .head button[aria-pressed=true] { color: #111; }
  aside { padding: 16px; border-top: 0; border-radius: 24px 24px 0 0; }
  .head b, .viewer:not(.bare) .strip { display: none; }
}
</style>
