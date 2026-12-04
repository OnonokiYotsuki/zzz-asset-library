<template>
  <div ref="root" class="viewer" role="dialog" aria-modal="true" :aria-label="titleOf(card)" tabindex="-1">
    <div class="stage" @click.self="close">
      <template v-if="a">
        <frame-player v-if="a.category === 'seq' && !sheet" :key="a.id" :asset="a" @info="(v) => (anim = v)" @edited="refresh" />
        <model-viewer v-else-if="in3d" :key="`3d${a.id}`" :asset-id="a.id" />
        <img v-else-if="a.kind === 'image'" :key="a.id" :class="{ zoom }" :src="imgSrc" :alt="a.name" :style="imgStyle" @click="zoom = !zoom" />
        <template v-else-if="a.kind === 'video'">
          <p v-if="!a.video_playable" class="why">游戏视频是加密的。到 <router-link to="/settings">设置</router-link> 里安装 hoyo-usm 后就能在这里直接播放、导出 mp4；现在可以先下载原始 .usm。</p>
          <p v-else-if="videoError" class="why">{{ videoError }}</p>
          <template v-else>
            <video :key="a.id" :src="fileUrl(a.id)" controls autoplay @loadeddata="videoLoading = false" @error="onVideoError" />
            <p v-if="videoLoading" class="wait">第一次打开需要解密转换，稍等几秒…</p>
          </template>
        </template>
        <div v-else class="voice">
          <button :aria-label="playing === a.id ? '暂停' : '播放'" @click="togglePlay(a)"><ico :i="playing === a.id ? 'pause' : 'play'" :s="44" /></button>
          <p v-if="a.text">{{ a.text }}</p>
          <p v-if="decoding === a.id" class="wait">首次播放需要解码，稍等一下…</p>
        </div>
      </template>
      <button class="nav prev" :disabled="!view.i" aria-label="上一个" @click="step(-1)"><ico i="left" /></button>
      <button class="nav next" :disabled="view.i >= view.list.length - 1" aria-label="下一个" @click="step(1)"><ico i="right" /></button>
    </div>

    <aside>
      <button class="x" aria-label="关闭" @click="close"><ico i="x" /></button>
      <div class="no">{{ view.i + 1 }}</div>
      <template v-if="a">
        <h2>{{ titleOf(a) }}</h2>
        <div class="acts">
          <button class="btn" :aria-pressed="picked.has(card.id)" @click="pick(card)"><ico i="check" :s="16" /> {{ picked.has(card.id) ? '取消选中' : '选中' }} <kbd>空格</kbd></button>
          <button class="btn" :aria-pressed="!!a.favorite" @click="toggleFav"><ico i="star" :s="16" /> {{ a.favorite ? '取消收藏' : '收藏' }} <kbd>F</kbd></button>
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
          <button class="plain" @click="exportOne">导出到文件夹</button>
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

    <div class="strip">
      <button v-for="x in near" :key="x.id" :aria-current="x === card || null" :aria-label="titleOf(x)" @click="goTo(view.list.indexOf(x))">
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
import { Ico, vTone } from '../ui'
import FramePlayer from './FramePlayer.vue'
import VideoThumb from './VideoThumb.vue'

const card = computed(() => view.value.list[view.value.i]) // 列表里的那一项
const id = ref(null) // 正在看的素材，可能是同一张图的其他版本
const a = ref(null)
const failed = ref('')
const note = ref('')
const zoom = ref(false)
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
async function goTo(i) {
  const v = view.value
  if (i < 0 || i >= v.list.length) return
  view.value = { ...v, i }
  // 快看完时接着加载，加载好了再更新一次，后面的才会出现
  if (v.more && v.list.length - i < 12) {
    const n = v.list.length
    await v.more()
    if (view.value?.list === v.list && v.list.length > n) view.value = { ...view.value }
  }
}
const step = (d) => goTo(view.value.i + d)

let byVersion = false // 点的是这个模型的某张贴图
async function load(v) {
  // 列表里是一张张贴图时先看贴图；是模型卡片时直接看 3D
  const flat = byVersion || !merge.value
  byVersion = false
  zoom.value = false
  videoLoading.value = true
  videoError.value = failed.value = ''
  anim.value = null
  try {
    const asset = await api.get(`/api/assets/${v}`)
    if (id.value !== v || !view.value) return // 连续切换时丢掉过时的结果
    sheet.value = !!asset.model && flat
    a.value = asset
    note.value = asset.note
    if (asset.kind === 'image') showImage(asset)
  } catch (e) {
    a.value = null
    failed.value = e.message
  }
}

// ---- 图片：先显示缩略图，原图加载好再换上；小图最多放大到 2.5 倍
const imgSrc = ref('')
const imgStyle = computed(() => (zoom.value ? {} : { maxWidth: `min(100% - var(--side), ${a.value.width * 2.5}px)`, maxHeight: `min(100% - 48px, ${a.value.height * 2.5}px)` }))
function showImage(asset) {
  imgSrc.value = thumbUrl(asset)
  const img = new Image()
  img.onload = () => { if (a.value?.id === asset.id) imgSrc.value = img.src }
  img.src = fileUrl(asset.id)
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

// ---- 视频
const videoLoading = ref(true)
const videoError = ref('')
async function onVideoError() {
  // <video> 拿不到错误详情，再请求一次读出后端给的原因
  const now = a.value.id
  const r = await fetch(fileUrl(now)).catch(() => null)
  const why = r && !r.ok && (await r.json().catch(() => null))?.detail
  if (a.value?.id === now) videoError.value = why || '浏览器无法播放这个视频'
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
function onKey(e) {
  if (e.ctrlKey || e.altKey || e.metaKey || document.querySelector('.pal')) return
  if (e.target.closest?.('input, textarea, video, [contenteditable], [role=slider], .n-slider, .n-base-selection')) return
  const act = {
    ArrowLeft: () => step(-1), ArrowRight: () => step(1), Escape: close, ' ': () => pick(card.value), f: toggleFav,
  }[e.key]
  if (act) { e.preventDefault(); e.stopPropagation(); act() }
}
const back = document.activeElement // 关掉后把焦点还回去
onMounted(() => { root.value.focus({ preventScroll: true }); addEventListener('keydown', onKey, true) })
onUnmounted(() => { removeEventListener('keydown', onKey, true); back?.focus?.({ preventScroll: true }) })
</script>

<style scoped>
.viewer { --side: 152px; position: fixed; inset: 0; z-index: 60; display: grid; grid: minmax(0, 1fr) auto / minmax(0, 1fr) 360px; outline: none; box-shadow: none; background: var(--hatch); color: #fff; }
.stage { position: relative; display: grid; place-items: center; overflow: auto; }
.stage > img { width: 100%; height: 100%; object-fit: contain; cursor: zoom-in; }
.stage > img.zoom { width: auto; max-width: none; height: auto; cursor: zoom-out; }
.stage > div { width: calc(100% - 152px); height: calc(100% - 48px); }
video { max-width: calc(100% - 152px); max-height: calc(100% - 48px); border-radius: 14px; background: #000; }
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

aside { position: relative; display: flex; flex-direction: column; gap: 14px; overflow: auto; padding: 22px; border-radius: 34px 0 0 0; background: var(--lime); color: #111; }
aside > * { flex: none; }
.x { position: absolute; right: 18px; top: 18px; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 19px; background: #111; color: #fff; }
.no { font: 56px/.9 var(--num); }
h2 { font-size: 22px; line-height: 1.25; overflow-wrap: anywhere; }
h3, label { font-size: 13px; font-weight: 800; }
label { display: grid; gap: 4px; }
.acts { display: flex; flex-wrap: wrap; gap: 7px; }
.btn[aria-pressed=true] .ico { color: var(--lime); }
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
  .stage > div, video { width: 100%; max-width: 100%; height: 100%; }
  .nav { width: 42px; }
  .prev { left: 8px; }
  .next { right: 8px; }
  aside { padding: 16px; border-radius: 24px 24px 0 0; }
  .no, .strip { display: none; }
  h2 { padding-right: 50px; }
}
</style>
