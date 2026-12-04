<template>
  <n-drawer :show="id != null" @update:show="(v) => !v && emit('update:id', null)" :width="460" placement="right">
    <n-drawer-content v-if="a" closable>
      <template #header>
        <div class="head">
          <n-button size="tiny" quaternary title="上一个（←）" @click="emit('step', -1)">‹</n-button>
          <n-button size="tiny" quaternary title="下一个（→）" @click="emit('step', 1)">›</n-button>
          <span class="ellipsis" :title="a.name">{{ a.note || a.title || (in3d && a.model) || a.name }}</span>
        </div>
      </template>
      <frame-player v-if="a.category === 'seq' && !sheet" :key="a.id" :asset="a" @sheet="sheet = true" @info="(v) => (anim = v)" @edited="refresh" />
      <model-viewer v-else-if="in3d && !big" :key="`3d${a.id}`" compact :asset-id="a.id" @big="big = true" />
      <div v-else-if="in3d" class="preview dim">正在大窗口里看</div>
      <div v-else-if="a.kind === 'image'" class="preview checker" :class="{ zoom }" @click="zoom = !zoom">
        <img :key="a.id" :src="imgSrc" :alt="a.name" :style="imgStyle" />
      </div>
      <template v-else-if="a.kind === 'video'">
        <div v-if="a.video_playable" class="video-wrap">
          <video
            v-if="!videoError" :key="a.id" :src="`/api/assets/${a.id}/file`" controls preload="metadata"
            @loadeddata="videoLoading = false" @error="onVideoError"
          />
          <div v-if="videoLoading && !videoError" class="dim small center">第一次打开需要解密转换，稍等几秒…</div>
          <div v-if="videoError" class="video-box bad small">{{ videoError }}</div>
        </div>
        <div v-else class="video-box">
          <div class="big">🎬</div>
          <div>{{ a.width }} × {{ a.height }} · {{ formatDuration(a.duration) }}</div>
          <div class="dim small">
            游戏视频是加密的 CRI USM 格式。到「设置」里安装 hoyo-usm 后就能在这里直接播放、导出 mp4；现在可以先下载原始 .usm。
          </div>
        </div>
      </template>
      <div v-else class="audio-box">
        <n-button type="primary" round @click="emit('play', a)">
          {{ playingId === a.id ? '❚❚ 暂停' : '▶ 播放' }}
        </n-button>
        <span class="dim">首次播放需要解码，稍等一下</span>
      </div>

      <n-button v-if="a.category === 'seq' && sheet" size="small" class="replay" @click="sheet = false">▶ 播放动画</n-button>

      <n-button v-if="a.model && sheet" size="small" type="primary" ghost class="replay" @click="sheet = false">看 3D 模型</n-button>

      <div v-if="a.versions.length > 1" class="versions">
        <div class="label">{{ a.model ? '这个模型的贴图（点击查看）' : '这张图的全部版本（点击切换）' }}</div>
        <button v-for="v in a.versions" :key="v.id" :class="{ on: isCurrent(v) }" :title="v.folder + '/' + v.name" @click="pickVersion(v)">
          <span class="checker"><img :src="thumbUrl(v)" /></span>
          {{ v.width }}×{{ v.height }}
          <small class="dim">{{ versionLabel(v) }}</small>
        </button>
      </div>

      <div class="actions">
        <n-button size="small" :type="a.favorite ? 'primary' : 'default'" @click="toggleFav">
          {{ a.favorite ? '★ 已收藏' : '☆ 收藏' }}
        </n-button>
        <n-button v-if="a.category === 'seq' && anim" size="small" :loading="making === 'mp4'" :disabled="!!making" @click="downloadVideo('mp4')">下载视频</n-button>
        <n-button
          v-if="a.category === 'seq' && anim" size="small" :loading="making === 'webp'" :disabled="!!making"
          title="webp 格式，保留透明背景" @click="downloadVideo('webp')"
        >下载动图</n-button>
        <n-button size="small" tag="a" :href="`/api/assets/${a.id}/file?download=true`">
          {{ a.kind === 'video' ? (a.video_playable ? '下载 mp4' : '下载原始 .usm') : a.category === 'seq' ? '下载原图' : '下载' }}
        </n-button>
        <n-button v-if="a.kind === 'video' && a.video_playable" size="small" tag="a" :href="`/api/assets/${a.id}/file?download=true&raw=true`">
          下载原始 .usm
        </n-button>
        <n-button size="small" @click="exportOne">导出到文件夹</n-button>
        <n-button v-if="a.kind !== 'audio'" size="small" @click="reveal">在资源管理器中显示</n-button>
      </div>

      <div class="field">
        <div class="label">备注名</div>
        <n-input v-model:value="note" placeholder="给素材起个好认的名字（会用作导出文件名）" @blur="saveNote" @keyup.enter="saveNote" />
      </div>

      <div class="field">
        <div class="label">标签</div>
        <n-select
          :value="a.tags.map((t) => t.name)" multiple filterable tag :options="tagOptions"
          placeholder="选择或输入新标签" @update:value="setTags"
        />
      </div>

      <n-descriptions :column="1" label-placement="left" size="small" bordered class="desc">
        <n-descriptions-item v-if="a.speaker" :label="a.kind === 'audio' ? '说话人' : '角色'">{{ a.speaker }}</n-descriptions-item>
        <n-descriptions-item v-if="a.text" label="台词">{{ a.text }}</n-descriptions-item>
        <n-descriptions-item label="名称"><span class="mono brk">{{ a.title || a.name }}</span></n-descriptions-item>
        <n-descriptions-item v-if="a.title && a.kind !== 'audio'" label="文件名"><span class="mono brk">{{ a.name }}</span></n-descriptions-item>
        <n-descriptions-item label="目录"><span class="mono brk">{{ a.folder || '（根目录）' }}</span></n-descriptions-item>
        <n-descriptions-item v-if="a.category" label="种类">{{ categoryLabel }}</n-descriptions-item>
        <n-descriptions-item v-if="a.kind !== 'audio'" label="尺寸">{{ a.width }} × {{ a.height }}</n-descriptions-item>
        <n-descriptions-item v-if="a.kind === 'video'" label="时长">{{ formatDuration(a.duration) }}</n-descriptions-item>
        <n-descriptions-item v-if="a.kind === 'audio'" label="Wwise ID"><span class="mono">{{ a.name }}</span></n-descriptions-item>
        <n-descriptions-item v-if="a.kind === 'audio'" label="语言">{{ a.lang }}</n-descriptions-item>
        <n-descriptions-item v-if="a.bank_id" label="所在 Bank"><span class="mono">{{ a.bank_id }}</span></n-descriptions-item>
        <n-descriptions-item label="大小">{{ formatSize(a.size) }}</n-descriptions-item>
        <n-descriptions-item label="来源文件"><span class="mono brk">{{ a.source?.key }}</span></n-descriptions-item>
        <n-descriptions-item label="首次出现">{{ a.first_version }}</n-descriptions-item>
        <n-descriptions-item label="最近改动">{{ a.updated_version }}</n-descriptions-item>
        <n-descriptions-item label="导出文件名"><span class="mono brk">{{ a.export_name }}</span></n-descriptions-item>
        <n-descriptions-item v-if="a.removed" label="状态"><n-tag type="warning" size="small">游戏中已移除</n-tag></n-descriptions-item>
      </n-descriptions>
      <n-modal v-model:show="big" preset="card" :title="a.model" style="width: min(1100px, 96vw)">
        <model-viewer :asset-id="a.id" />
      </n-modal>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  NButton, NDescriptions, NDescriptionsItem, NDrawer, NDrawerContent, NInput, NModal, NSelect, NTag, useMessage,
} from 'naive-ui'
import FramePlayer from './FramePlayer.vue'
import { api, formatDuration, formatSize, IMAGE_CATEGORIES, IMAGE_TOPICS, seqFormat, thumbUrl } from '../api'

const props = defineProps({ id: Number, merge: Boolean, tags: Array, playingId: Number })
const emit = defineEmits(['update:id', 'changed', 'tags-changed', 'play', 'step'])
const msg = useMessage()
const a = ref(null)
const note = ref('')
const zoom = ref(false)
const sheet = ref(false) // 看整张图：序列帧不播放，3D 贴图不显示模型
const in3d = computed(() => !!a.value?.model && !sheet.value)
const big = ref(false) // 在大窗口里看 3D
const ModelViewer = defineAsyncComponent({ // 3D 库比较大，用到才加载
  loader: () => import('./ModelViewer.vue'),
  onError: (_e, _retry, fail) => {
    big.value = false
    sheet.value = true
    msg.error('没有加载成功，请刷新页面再试')
    fail()
  },
})
const anim = ref(null) // 序列帧认出格子后的播放速度 { fps }
const making = ref('') // 正在生成的格式
async function downloadVideo(fmt) {
  const url = `/api/assets/${a.value.id}/video?fps=${anim.value.fps}&fmt=${fmt}`
  making.value = fmt
  try {
    // 先等文件生成好，出错时能看到原因
    const r = await fetch(url)
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '生成失败')
    const blob = URL.createObjectURL(await r.blob())
    const name = /filename(?:\*=utf-8''|=")([^;"]+)/i.exec(r.headers.get('content-disposition'))?.[1]
    const link = Object.assign(document.createElement('a'), {
      href: blob, download: name ? decodeURIComponent(name) : `${a.value.name.replace(/\.png$/, '')}.${fmt}`,
    })
    link.click()
    setTimeout(() => URL.revokeObjectURL(blob), 60000)
  } catch (e) {
    msg.error(e.message)
  } finally {
    making.value = ''
  }
}
const videoLoading = ref(true)
const videoError = ref('')
async function onVideoError() {
  // <video> 拿不到错误详情，再请求一次读出后端给的原因
  try {
    const r = await fetch(`/api/assets/${a.value.id}/file`)
    const j = await r.json().catch(() => ({}))
    videoError.value = j.detail || '浏览器无法播放这个视频'
  } catch (e) {
    videoError.value = e.message
  }
}
const categoryLabel = computed(() => {
  const [topic, sub] = (a.value?.topic || '').split('/')
  const label = (list, v) => list.find((c) => c.value === v)?.label
  const cat = label(IMAGE_CATEGORIES, a.value?.category) || a.value?.category
  return [...new Set([cat, label(IMAGE_TOPICS, topic) || topic, sub])].filter(Boolean).join(' / ')
})
let picked = false // 点的是这个模型的某张贴图
function pickVersion(v) {
  if (a.value.model) {
    if (v.id === a.value.id) sheet.value = true
    else picked = true
  }
  emit('update:id', v.id)
}
// 完全一样的版本只列一个，所以按内容而不是 id 判断
const isCurrent = (v) => !in3d.value && ['name', 'width', 'height', 'size'].every((k) => v[k] === a.value[k])
function versionLabel(v) {
  if (a.value.category === 'ui') {
    const part = v.name.match(/^Mindscape_\d{4}_(.+)\.png$/)?.[1] // 意象影画是几张不同的图，标上编号
    const cut = v.folder.includes('/Texture2D/') ? '带透明边的原图' : v.folder.includes('/Sprite/') ? '裁好的图' : ''
    return [part, cut].filter(Boolean).join(' · ')
  }
  // 序列帧显示名字里不同的部分，如 BagBig
  const names = a.value.versions.map((x) => x.name.replace(/\.png$/, ''))
  let n = 0
  while (names.every((x) => x[n] && x[n] === names[0][n])) n++
  return v.name.replace(/\.png$/, '').slice(n).replace(/^_/, '') || '原图'
}
const tagOptions = computed(() => (props.tags || []).map((t) => ({ label: t.name, value: t.name })))

// 大图先显示缩略图，原图加载好再换上
const imgSrc = ref('')
const imgStyle = computed(() => {
  const { width: w, height: h } = a.value
  return zoom.value || !w || !h ? {} : { width: `min(100%, ${w}px, ${Math.round((420 * w) / h)}px)` }
})
function showImage(asset) {
  const full = `/api/assets/${asset.id}/file`
  imgSrc.value = thumbUrl(asset)
  const img = new Image()
  img.onload = () => { if (a.value?.id === asset.id) imgSrc.value = full }
  img.src = full
}

function onKey(e) {
  if (props.id == null || big.value || e.ctrlKey || e.altKey || e.metaKey) return
  if (e.target.closest?.('input, textarea, video, [contenteditable]')) return
  const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
  if (d) { e.preventDefault(); emit('step', d) }
}
onMounted(() => window.addEventListener('keydown', onKey))
onUnmounted(() => window.removeEventListener('keydown', onKey))

watch(() => props.id, async (id) => {
  zoom.value = false
  // 列表里是一张张贴图时先看贴图；是模型卡片时直接看 3D
  const flat = picked || !props.merge
  picked = false
  big.value = false
  videoLoading.value = true
  videoError.value = ''
  if (id == null) return
  try {
    const asset = await api.get(`/api/assets/${id}`)
    if (props.id !== id) return // 连续切换时丢掉过时的结果
    sheet.value = !!asset.model && flat
    a.value = asset
    note.value = asset.note
    if (asset.kind === 'image') showImage(asset)
  } catch (e) {
    msg.error(e.message)
  }
})

async function refresh() {
  a.value = await api.get(`/api/assets/${a.value.id}`)
  emit('changed', a.value)
}
async function patch(data) {
  a.value = await api.patch(`/api/assets/${a.value.id}`, data)
  emit('changed', a.value)
}
const toggleFav = () => patch({ favorite: !a.value.favorite })
async function saveNote() {
  if (note.value !== a.value.note) await patch({ note: note.value })
}
async function setTags(names) {
  const cur = a.value.tags.map((t) => t.name)
  const add = names.filter((n) => !cur.includes(n))
  const remove = a.value.tags.filter((t) => !names.includes(t.name)).map((t) => t.id)
  await api.post('/api/assets/batch', { ids: [a.value.id], add_tags: add, remove_tag_ids: remove })
  a.value = await api.get(`/api/assets/${a.value.id}`)
  emit('changed', a.value)
  emit('tags-changed')
}
async function exportOne() {
  try {
    const r = await api.post('/api/export/folder', { ids: [a.value.id], seq: seqFormat.value })
    if (r.failed?.length) msg.error(r.failed[0].error)
    else msg.success('已导出到 ' + r.target)
  } catch (e) {
    msg.error(e.message)
  }
}
async function reveal() {
  try { await api.post('/api/open-folder', { which: 'asset', id: a.value.id }) } catch (e) { msg.error(e.message) }
}
</script>

<style scoped>
.preview {
  border-radius: 8px; min-height: 200px; max-height: 420px; display: flex; align-items: center; justify-content: center;
  overflow: hidden; cursor: zoom-in;
}
.preview img { max-width: 100%; max-height: 420px; object-fit: contain; }
.preview.zoom { max-height: none; overflow: auto; cursor: zoom-out; display: block; }
.preview.zoom img { max-width: none; max-height: none; }
.replay { margin-top: 8px; }
.head { display: flex; align-items: center; gap: 4px; max-width: 370px; }
.video-wrap video { width: 100%; max-height: 420px; background: #000; border-radius: 8px; }
.center { text-align: center; padding: 6px; }
.bad { color: #e88080; }
.video-box { text-align: center; padding: 24px 12px; background: var(--panel-2); border-radius: 8px; display: flex; flex-direction: column; gap: 8px; }
.video-box .big { font-size: 40px; }
.small { font-size: 12px; line-height: 1.6; }
.audio-box { display: flex; align-items: center; gap: 12px; padding: 20px 0; }
.versions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.versions .label { width: 100%; margin: 0; }
.versions button {
  display: flex; flex-direction: column; align-items: center; gap: 2px; width: 98px; padding: 6px 2px; font-size: 12px;
  border: 1px solid var(--border); border-radius: 6px; background: var(--panel-2); color: inherit; cursor: pointer;
}
.versions button.on { border-color: var(--accent); }
.versions .checker { width: 64px; height: 48px; display: flex; align-items: center; justify-content: center; border-radius: 4px; }
.versions img { max-width: 100%; max-height: 100%; }
.versions small { font-size: 10px; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0; }
.field { margin-bottom: 14px; }
.label { font-size: 12px; color: var(--text-dim); margin-bottom: 4px; }
.desc { margin-top: 8px; }
.brk { word-break: break-all; }
</style>
