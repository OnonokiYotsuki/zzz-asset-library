<template>
  <div class="lib">
    <!-- 左侧：类型、筛选、目录 -->
    <aside class="side">
      <div class="kinds">
        <button :class="{ on: kind === 'image' }" @click="setKind('image')">
          图片 <span>{{ counts.image || 0 }}</span>
        </button>
        <button :class="{ on: kind === 'audio' }" @click="setKind('audio')">
          音频 <span>{{ counts.audio || 0 }}</span>
        </button>
        <button :class="{ on: kind === 'video' }" @click="setKind('video')">
          视频 <span>{{ counts.video || 0 }}</span>
        </button>
      </div>

      <div class="section">
        <div class="item" :class="{ on: isAll }" @click="resetFilters(); category = ''">全部</div>
        <div class="item" :class="{ on: fav }" @click="resetFilters(); category = ''; fav = true">
          ★ 收藏 <span class="dim">{{ stats.favorites || 0 }}</span>
        </div>
      </div>

      <div class="section" v-if="kind !== 'video' && roles.length">
        <div class="item" :class="{ on: role }" @click="pickRole = true">
          {{ role ? `角色：${roleName}` : '按角色看…' }}
          <n-button v-if="role" text size="tiny" title="取消角色筛选" @click.stop="setRole('')">✕</n-button>
        </div>
      </div>

      <div class="section" v-if="categoryList.length">
        <div class="title">种类</div>
        <template v-for="c in categoryList" :key="c.value">
          <div
            class="item" :title="c.hint" :class="{ on: category === c.value && !activeTopic }"
            @click="setCategory(c.value)"
          >
            {{ c.label }} <span class="dim">{{ stats.categories?.[c.value] || 0 }}</span>
          </div>
          <div v-if="category === c.value && topicTree.length > 1" class="topics">
            <template v-for="t in topicTree" :key="t.value">
              <div
                class="item" :title="t.hint" :class="{ on: activeTopic === t.value }"
                @click="setTopic(activeTopic === t.value ? '' : t.value)"
              >
                {{ t.label }} <span class="dim">{{ t.n }}</span>
              </div>
              <div v-if="t.children.length && activeTopic.split('/')[0] === t.value" class="chips">
                <button
                  v-for="s in t.children" :key="s.value" :class="{ on: activeTopic === s.value }" :title="`${s.n} 个`"
                  @click="setTopic(activeTopic === s.value ? t.value : s.value)"
                >{{ s.label }}</button>
              </div>
            </template>
          </div>
        </template>
      </div>

      <div class="section" v-if="newVersions.length">
        <div class="title">版本新增</div>
        <div
          v-for="v in newVersions" :key="v.version" class="item"
          :class="{ on: newIn === v.version }" @click="resetFilters(); newIn = v.version"
        >
          {{ v.version }} 新增 <span class="dim">{{ v.added }}</span>
        </div>
        <div
          v-for="v in newVersions" :key="'u' + v.version" class="item"
          :class="{ on: updatedIn === v.version }" @click="resetFilters(); updatedIn = v.version"
        >
          {{ v.version }} 有改动
        </div>
      </div>

      <div class="section">
        <div class="title">
          标签
          <n-button text size="tiny" @click="manageTags = true">管理</n-button>
        </div>
        <div
          v-for="t in tags" :key="t.id" class="item"
          :class="{ on: tag === t.id }" @click="resetFilters(); category = ''; tag = t.id"
        >
          <i class="dot" :style="{ background: t.color }"></i>{{ t.name }} <span class="dim">{{ t.n }}</span>
        </div>
        <div v-if="!tags.length" class="dim hint">选中素材后可以打标签</div>
      </div>

      <div class="section tree">
        <div class="title">目录</div>
        <FolderTree :kind="kind" :category="category" :topic="activeTopic" :role="activeRole" :reload-key="reloadKey" v-model="folder" />
      </div>
    </aside>

    <!-- 右侧：工具栏 + 网格 -->
    <section class="content">
      <div class="toolbar">
        <n-input
          v-model:value="qInput" clearable round placeholder="搜索名称、路径、备注（空格分隔多个关键词）"
          style="max-width: 420px"
        >
          <template #prefix>🔍</template>
        </n-input>
        <n-select v-model:value="sort" :options="sortOptions" style="width: 140px" size="medium" />
        <n-checkbox v-model:checked="showRemoved">显示已移除</n-checkbox>
        <n-checkbox v-if="kind === 'image'" v-model:checked="merge" title="同一张图的不同版本、同一个 3D 模型的贴图只显示一张，点开可以看全部">合并同图</n-checkbox>
        <span class="dim count">{{ total }} 个</span>
        <span v-if="folder" class="crumb">
          📁 {{ folder }} <n-button text size="tiny" @click="folder = ''">✕</n-button>
        </span>
        <div class="spacer"></div>
        <n-button size="small" :type="selectMode ? 'primary' : 'default'" @click="toggleSelectMode">
          {{ selectMode ? '退出多选' : '多选' }}
        </n-button>
      </div>

      <div v-if="selected.size" class="batch">
        <span>已选 <b>{{ selected.size }}</b> 个</span>
        <n-button size="small" @click="selectAllFiltered" :loading="selectingAll">全选当前筛选（{{ total }}）</n-button>
        <n-button size="small" @click="selected = new Set()">清空</n-button>
        <div class="spacer"></div>
        <n-button size="small" @click="tagDialog = true">打标签</n-button>
        <n-button size="small" @click="batchFav(true)">★ 收藏</n-button>
        <n-button size="small" @click="batchFav(false)">取消收藏</n-button>
        <n-select
          v-if="hasSeq" v-model:value="seqFormat" size="small" style="width: 150px" :options="SEQ_FORMATS"
        />
        <n-button size="small" type="primary" @click="exportFolder([...selected])">导出到文件夹</n-button>
        <n-button size="small" @click="exportZip([...selected])" :loading="zipping">打包下载</n-button>
      </div>

      <div class="scroller" ref="scroller">
        <div v-if="!loading && !items.length" class="empty">
          <template v-if="!counts.image && !counts.audio && !counts.video">
            <p>素材库还是空的。</p>
            <p class="dim">先到 <router-link to="/settings">设置</router-link> 填好游戏路径和工具，再去 <router-link to="/unpack">解包</router-link>。</p>
          </template>
          <p v-else class="dim">没有符合条件的素材</p>
        </div>

        <!-- 图片网格 -->
        <div v-if="kind === 'image'" class="grid">
          <div
            v-for="a in items" :key="a.id" :data-id="a.id" class="card"
            v-memo="[a, a.favorite, a.frames, a.note, a.tags, a.removed, a.sizes, a.model, selected.has(a.id), selectMode || selected.size > 0]"
            :class="{ sel: selected.has(a.id), removed: a.removed }"
            @click="onClick(a, $event)"
          >
            <div class="thumb checker">
              <model-thumb v-if="a.model" :asset="a" />
              <img v-else :src="cardUrl(a)" loading="lazy" :alt="a.name" :class="{ seq: a.category === 'seq' }" />
              <span v-if="a.favorite" class="fav">★</span>
              <span v-if="a.sizes > 1" class="sizes">{{ a.sizes }} {{ a.model ? '张贴图' : a.category === 'seq' ? '个版本' : a.topic === 'role/意象影画' ? '张' : '种大小' }}</span>
              <span v-if="selectMode || selected.size" class="check">{{ selected.has(a.id) ? '✓' : '' }}</span>
            </div>
            <div class="meta">
              <div class="name ellipsis" :title="a.name">{{ a.note || a.title || a.model?.name || a.name }}</div>
              <div class="sub dim">
                {{ a.model ? `3D 模型${a.speaker ? ' · ' + a.speaker : ''}` : `${a.width}×${a.height}` }}
                <i v-for="t in a.tags" :key="t.id" class="dot" :style="{ background: t.color }" :title="t.name"></i>
              </div>
            </div>
          </div>
        </div>

        <!-- 音频列表 -->
        <div v-else-if="kind === 'audio'" class="alist">
          <div
            v-for="a in items" :key="a.id" :data-id="a.id" class="arow"
            :class="{ sel: selected.has(a.id), playing: playingId === a.id, removed: a.removed }"
            @click="onClick(a, $event)"
          >
            <button class="play" @click.stop="togglePlay(a)">
              <n-spin v-if="loadingAudio === a.id" :size="14" />
              <template v-else>{{ playingId === a.id ? '❚❚' : '▶' }}</template>
            </button>
            <span class="check" :style="{ visibility: selectMode || selected.size ? 'visible' : 'hidden' }">{{ selected.has(a.id) ? '✓' : '' }}</span>
            <span class="aname ellipsis">
              <span v-if="a.favorite" class="star">★</span>
              <b v-if="a.note">{{ a.note }}</b>
              <span v-if="a.title" class="ellipsis" :class="{ dim: a.note }" :title="`${a.text}\n${a.title}`">
                <span v-if="a.speaker" class="dim">{{ a.speaker }}：</span>{{ a.text || a.title }}
              </span>
              <span v-else class="mono" :class="{ dim: a.note }">{{ a.name }}</span>
            </span>
            <span class="afolder dim ellipsis">{{ a.folder }}</span>
            <span class="atags">
              <n-tag v-for="t in a.tags" :key="t.id" size="tiny" round :color="{ color: t.color + '33', textColor: t.color, borderColor: t.color }">{{ t.name }}</n-tag>
            </span>
            <span class="asize dim">{{ formatSize(a.size) }}</span>
          </div>
        </div>

        <!-- 视频列表 -->
        <div v-if="kind === 'video'" class="alist">
          <div
            v-for="a in items" :key="a.id" :data-id="a.id" class="arow vrow"
            :class="{ sel: selected.has(a.id), removed: a.removed }"
            @click="onClick(a, $event)"
          >
            <span class="vicon">🎬</span>
            <span class="check" :style="{ visibility: selectMode || selected.size ? 'visible' : 'hidden' }">{{ selected.has(a.id) ? '✓' : '' }}</span>
            <span class="aname ellipsis">
              <span v-if="a.favorite" class="star">★</span>
              <b v-if="a.note">{{ a.note }}</b>
              <span v-if="a.title" :class="{ dim: a.note }">{{ a.title }}</span>
              <span :class="{ dim: a.note || a.title }">{{ a.name }}</span>
            </span>
            <span class="afolder dim ellipsis">{{ a.folder }}</span>
            <span class="atags">
              <span class="dim vmeta">{{ a.width }}×{{ a.height }} · {{ formatDuration(a.duration) }}</span>
              <n-tag v-for="t in a.tags" :key="t.id" size="tiny" round :color="{ color: t.color + '33', textColor: t.color, borderColor: t.color }">{{ t.name }}</n-tag>
            </span>
            <span class="asize dim">{{ formatSize(a.size) }}</span>
          </div>
        </div>

        <div ref="sentinel" class="sentinel">
          <n-spin v-if="loading" size="small" />
        </div>
      </div>
    </section>

    <AssetDetail
      :merge="merge"
      v-model:id="detailId" :tags="tags" @changed="onDetailChanged" @tags-changed="loadTags"
      @play="togglePlay" :playing-id="playingId" @step="stepDetail"
    />

    <audio ref="player" @ended="playingId = null" @pause="onPause" />

    <!-- 批量打标签 -->
    <n-modal v-model:show="tagDialog" preset="card" title="给选中素材打标签" style="width: 420px">
      <n-select
        v-model:value="batchTags" multiple filterable tag :options="tagOptions"
        placeholder="选择已有标签，或输入新标签后回车"
      />
      <template #footer>
        <n-space justify="end">
          <n-button @click="applyBatchTags('remove')" :disabled="!batchTags.length">从选中素材移除这些标签</n-button>
          <n-button type="primary" @click="applyBatchTags('add')" :disabled="!batchTags.length">添加</n-button>
        </n-space>
      </template>
    </n-modal>

    <RolePicker v-model:show="pickRole" :roles="roles" :value="role" @pick="setRole" />
    <TagManager v-model:show="manageTags" :tags="tags" @changed="loadTags(); reload()" />
  </div>
</template>

<script setup>
import { computed, inject, nextTick, onActivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { NButton, NCheckbox, NInput, NModal, NSelect, NSpace, NSpin, NTag, useMessage } from 'naive-ui'
import { api, downloadZip, formatDuration, formatSize, IMAGE_CATEGORIES, IMAGE_TOPICS, SEQ_FORMATS, cardUrl, seqFormat } from '../api'
import FolderTree from '../components/FolderTree.vue'
import AssetDetail from '../components/AssetDetail.vue'
import ModelThumb from '../components/ModelThumb.vue'
import RolePicker from '../components/RolePicker.vue'
import TagManager from '../components/TagManager.vue'

const msg = useMessage()
const PAGE = 120

const kind = ref(localStorage.getItem('zzz.kind') || 'image')
// 图片、音频、视频各记各的种类
const categories = ref({ image: localStorage.getItem('zzz.category') ?? 'ui', audio: '', video: '' })
const category = computed({
  get: () => categories.value[kind.value],
  set: (v) => { categories.value[kind.value] = v },
})
const topic = ref('') // 当前种类的小类，如 story 或 story/C02a
const activeTopic = computed(() => (category.value ? topic.value : ''))
const roles = ref([])
const role = ref('') // 只看某个角色的图或语音
const pickRole = ref(false)
const activeRole = computed(() => (kind.value === 'video' ? '' : role.value))
const roleName = computed(() => roles.value.find((r) => r.id === role.value)?.name)
const merge = ref(localStorage.getItem('zzz.merge') !== '0')
const qInput = ref('')
const q = ref('')
const folder = ref('')
const tag = ref(null)
const fav = ref(false)
const newIn = ref('')
const updatedIn = ref('')
const showRemoved = ref(false)
const sort = ref('folder')
const sortOptions = [
  { label: '按目录', value: 'folder' },
  { label: '按名称', value: 'name' },
  { label: '最新入库', value: 'newest' },
  { label: '文件大小', value: 'size' },
  { label: '画面尺寸', value: 'area' },
]

const items = ref([])
const total = ref(0)
const loading = ref(false)
const done = ref(false)
const stats = ref({})
const counts = computed(() => stats.value.counts || {})
const tags = ref([])
const reloadKey = ref(0)

const selectMode = ref(false)
const selected = ref(new Set())
const selectingAll = ref(false)
const lastClicked = ref(null)
const detailId = ref(null)
const tagDialog = ref(false)
const batchTags = ref([])
const manageTags = ref(false)
const zipping = ref(false)

const scroller = ref(null)
const sentinel = ref(null)

const isAll = computed(() => !category.value && !activeRole.value && !fav.value && !tag.value && !newIn.value && !updatedIn.value)
// 视频和音频的种类由后端直接给出中文名
const categoryList = computed(() => (kind.value === 'image' ? IMAGE_CATEGORIES
  : Object.keys(stats.value.categories || {}).map((c) => ({ value: c, label: c }))))
const topicTree = computed(() => {
  const tops = new Map()
  for (const [value, n] of Object.entries(stats.value.topics?.[category.value] || {})) {
    const [top, sub] = value.split('/')
    if (!tops.has(top)) {
      tops.set(top, { value: top, label: top, ...IMAGE_TOPICS.find((t) => t.value === top), children: [], n: 0 })
    }
    const t = tops.get(top)
    t.n += n
    if (sub) t.children.push({ value, label: sub, n })
  }
  for (const t of tops.values()) {
    // 剧情、地点、角色名按字母排，中文的后端已经排好
    if (t.children.every((c) => /^[A-Z]\w*$/i.test(c.label))) {
      t.children.sort((x, y) => x.label.localeCompare(y.label, 'en', { numeric: true }))
    }
  }
  return [...tops.values()]
})
const newVersions = computed(() => (stats.value.versions || []).filter((v) => v.version !== stats.value.baseline))
// 全选时有些还没加载出来，按当前种类判断
const hasSeq = computed(() => kind.value === 'image' && (category.value === 'seq'
  || items.value.some((a) => a.category === 'seq' && selected.value.has(a.id))
  || (!category.value && selected.value.size > items.value.length)))
const tagOptions = computed(() => tags.value.map((t) => ({ label: t.name, value: t.name })))

function filters() {
  return {
    kind: kind.value, q: q.value, folder: folder.value, tag: tag.value, fav: fav.value,
    new_in: newIn.value, updated_in: updatedIn.value, removed: showRemoved.value,
    category: category.value, topic: activeTopic.value, role: activeRole.value, merge: kind.value === 'image' && merge.value,
  }
}

function resetFilters() {
  fav.value = false; tag.value = null; newIn.value = ''; updatedIn.value = ''; role.value = ''
}

function setKind(k) {
  if (kind.value === k) return
  kind.value = k
  items.value = []
  localStorage.setItem('zzz.kind', k)
  stats.value = { ...stats.value, categories: {}, topics: {} }
  topic.value = ''
  folder.value = ''
  selected.value = new Set()
}

function setCategory(c) {
  // 在小类里点它所属的种类，先回到整个种类
  if (!(activeTopic.value && category.value === c)) category.value = category.value === c ? '' : c
  topic.value = ''
  folder.value = ''
}

function setRole(id) {
  resetFilters()
  role.value = id
  // 先看这个角色的全部图，再按种类细看
  category.value = id || kind.value !== 'image' ? '' : 'ui'
  topic.value = ''
  folder.value = ''
}

function setTopic(t) {
  topic.value = t
  folder.value = ''
}

let loadToken = 0
async function reload() {
  const token = ++loadToken
  done.value = false
  loading.value = false
  await loadMore(token, true)
}

// reset：换了筛选条件，新结果到了再替换旧列表，避免闪一下空白
async function loadMore(token = loadToken, reset = false) {
  if (loading.value || done.value) return
  loading.value = true
  try {
    const r = await api.get('/api/assets', { ...filters(), sort: sort.value, offset: reset ? 0 : items.value.length, limit: PAGE })
    if (token !== loadToken) return
    if (reset) {
      items.value = r.items
      if (scroller.value) scroller.value.scrollTop = 0
    } else items.value.push(...r.items)
    total.value = r.total
    done.value = items.value.length >= r.total
  } catch (e) {
    if (token !== loadToken) return
    if (reset) items.value = []
    msg.error('加载失败：' + e.message)
    done.value = true
  } finally {
    if (token === loadToken) loading.value = false
  }
  await nextTick()
  // 页面还没铺满就继续加载
  if (token === loadToken && !done.value && sentinel.value && scroller.value?.clientHeight) {
    const r = sentinel.value.getBoundingClientRect()
    if (r.top < scroller.value.getBoundingClientRect().bottom + 400) loadMore(token)
  }
}

async function loadStats() {
  try { stats.value = await api.get('/api/stats', { kind: kind.value, merge: merge.value, role: activeRole.value }) } catch {}
}
async function loadRoles() {
  try { roles.value = await api.get('/api/roles', { kind: kind.value }) } catch {}
}
async function loadTags() {
  try { tags.value = await api.get('/api/tags', { kind: kind.value }) } catch {}
}

let qTimer
watch(qInput, (v) => { clearTimeout(qTimer); qTimer = setTimeout(() => (q.value = v.trim()), 300) })
watch([kind, category, activeTopic, activeRole, merge, q, folder, tag, fav, newIn, updatedIn, showRemoved, sort], reload)
watch(merge, (v) => { localStorage.setItem('zzz.merge', v ? '1' : '0'); loadStats() })
watch(() => categories.value.image, (v) => localStorage.setItem('zzz.category', v))
watch(kind, () => { loadStats(); loadTags(); loadRoles() })
watch(activeRole, loadStats)

// ---- 选择
function toggleSelectMode() {
  selectMode.value = !selectMode.value
  if (!selectMode.value) selected.value = new Set()
}
function onClick(a, ev) {
  const multi = selectMode.value || ev.ctrlKey || ev.metaKey || ev.shiftKey || selected.value.size > 0
  if (!multi) {
    detailId.value = cardId = a.id
    return
  }
  const s = new Set(selected.value)
  if (ev.shiftKey && lastClicked.value != null) {
    const ids = items.value.map((x) => x.id)
    const i1 = ids.indexOf(lastClicked.value), i2 = ids.indexOf(a.id)
    if (i1 >= 0 && i2 >= 0) {
      const [lo, hi] = i1 < i2 ? [i1, i2] : [i2, i1]
      for (let i = lo; i <= hi; i++) s.add(ids[i])
    }
  } else if (s.has(a.id)) s.delete(a.id)
  else s.add(a.id)
  lastClicked.value = a.id
  selected.value = s
}
async function selectAllFiltered() {
  selectingAll.value = true
  try {
    const ids = await api.get('/api/assets/ids', filters())
    selected.value = new Set(ids)
  } finally {
    selectingAll.value = false
  }
}

// ---- 批量操作
async function batchFav(v) {
  await api.post('/api/assets/batch', { ids: [...selected.value], favorite: v })
  items.value.forEach((a) => { if (selected.value.has(a.id)) a.favorite = v ? 1 : 0 })
  msg.success(v ? '已收藏' : '已取消收藏')
  loadStats()
}
async function applyBatchTags(mode) {
  const ids = [...selected.value]
  if (mode === 'add') {
    await api.post('/api/assets/batch', { ids, add_tags: batchTags.value })
  } else {
    const byName = Object.fromEntries(tags.value.map((t) => [t.name, t.id]))
    await api.post('/api/assets/batch', { ids, remove_tag_ids: batchTags.value.map((n) => byName[n]).filter(Boolean) })
  }
  tagDialog.value = false
  batchTags.value = []
  await loadTags()
  refreshTagsOfVisible()
  msg.success('标签已更新')
}
async function refreshTagsOfVisible() {
  // 只刷新当前已加载的条目，不打乱滚动位置
  const r = await api.get('/api/assets', { ...filters(), sort: sort.value, offset: 0, limit: Math.min(500, items.value.length || PAGE) })
  const map = Object.fromEntries(r.items.map((x) => [x.id, x]))
  items.value.forEach((a) => { if (map[a.id]) { a.tags = map[a.id].tags; a.favorite = map[a.id].favorite } })
}
async function exportFolder(ids) {
  try {
    const r = await api.post('/api/export/folder', { ids, seq: seqFormat.value, merge: merge.value })
    if (r.job) msg.info('导出任务已开始，可以在顶部看到进度')
    else if (r.failed.length) msg.warning(`导出 ${r.ok} 个，失败 ${r.failed.length} 个：${r.failed[0].error}`)
    else msg.success(`已导出 ${r.ok} 个到 ${r.target}`)
  } catch (e) {
    msg.error('导出失败：' + e.message)
  }
}
async function exportZip(ids) {
  zipping.value = true
  try {
    const failed = await downloadZip(ids, merge.value)
    if (failed) msg.warning(`有 ${failed} 个素材没能打包`)
  } catch (e) {
    msg.error('打包失败：' + e.message)
  } finally {
    zipping.value = false
  }
}

// ---- 详情回写
function onDetailChanged(a) {
  const it = items.value.find((x) => x.id === a.id)
  if (it) Object.assign(it, { favorite: a.favorite, note: a.note, tags: a.tags, frames: a.frames })
  loadStats()
}

let cardId = null // 详情里可能切到了同一张图的其他版本，上一个、下一个按列表里的卡片算
async function stepDetail(d) {
  const i = items.value.findIndex((x) => x.id === cardId) + d
  if (i >= items.value.length) await loadMore()
  const next = items.value[i]
  if (!next || detailId.value == null) return
  detailId.value = cardId = next.id
  scroller.value?.querySelector(`[data-id="${next.id}"]`)?.scrollIntoView({ block: 'nearest' })
}

// ---- 音频播放
const player = ref(null)
const playingId = ref(null)
const loadingAudio = ref(null)
async function togglePlay(a) {
  const el = player.value
  if (playingId.value === a.id) {
    el.pause()
    playingId.value = null
    return
  }
  loadingAudio.value = a.id
  try {
    // 先请求一次，确保解码成功（失败时能拿到错误信息）
    const url = `/api/assets/${a.id}/file`
    const r = await fetch(url, { method: 'GET' })
    if (!r.ok) {
      const j = await r.json().catch(() => ({}))
      throw new Error(j.detail || r.status)
    }
    const blob = await r.blob()
    if (el.dataset.url) URL.revokeObjectURL(el.dataset.url)
    el.src = el.dataset.url = URL.createObjectURL(blob)
    await el.play()
    playingId.value = a.id
  } catch (e) {
    msg.error('播放失败：' + e.message)
  } finally {
    loadingAudio.value = null
  }
}
function onPause() {
  if (player.value && player.value.ended) playingId.value = null
}

// ---- 切到其他页面再回来时，保留筛选和滚动位置
let savedTop = 0
let savedLibrary = null
onBeforeRouteLeave(() => {
  savedTop = scroller.value?.scrollTop || 0
  savedLibrary = stats.value.library
  detailId.value = null
  player.value?.pause()
  playingId.value = null
})
onActivated(async () => {
  if (savedLibrary === null) return
  scroller.value.scrollTop = savedTop
  await loadStats()
  if (stats.value.library !== savedLibrary) { loadTags(); loadRoles(); reloadKey.value++; reload() } // 换了素材库目录
})

// ---- 无限滚动
let observer
onMounted(async () => {
  loadStats()
  loadTags()
  loadRoles()
  reload()
  observer = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) loadMore()
  }, { root: scroller.value, rootMargin: '600px' })
  observer.observe(sentinel.value)
})
const offJob = inject('onJobFinished')((j) => {
  if (j.kind === 'unpack' || j.kind === 'tools') { loadStats(); loadTags(); loadRoles(); reloadKey.value++; reload() }
})
onUnmounted(() => { observer?.disconnect(); offJob() })
</script>

<style scoped>
.lib { display: flex; height: 100%; color: #e8e8ea; }
.side {
  width: 260px; flex-shrink: 0; border-right: 1px solid var(--border); background: var(--panel);
  display: flex; flex-direction: column; overflow: hidden auto;
}
.side > * { flex-shrink: 0; }
.side, .scroller { scrollbar-color: #555 transparent; }
.kinds { display: flex; gap: 6px; padding: 12px; }
.kinds button {
  flex: 1; padding: 8px 0; border: 1px solid var(--border); border-radius: 6px; background: var(--panel-2);
  color: var(--text-dim); cursor: pointer; font-size: 14px;
}
.kinds button span { font-size: 12px; opacity: .7; margin-left: 4px; }
.kinds button.on { background: var(--accent); color: #111; border-color: var(--accent); font-weight: 600; }
.section { padding: 4px 8px 10px; border-bottom: 1px solid var(--border); }
.section.tree { flex: 1 0 280px; min-height: 0; display: flex; flex-direction: column; border-bottom: 0; }
.title {
  display: flex; justify-content: space-between; align-items: center;
  font-size: 12px; color: var(--text-dim); padding: 8px 8px 4px; letter-spacing: 1px;
}
.item {
  padding: 5px 8px; border-radius: 5px; cursor: pointer; font-size: 13px; display: flex; align-items: center; gap: 6px;
}
.item .dim { margin-left: auto; font-size: 12px; }
.topics { margin: 2px 0 4px 10px; padding-left: 4px; border-left: 1px solid var(--border); }
.chips { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px 6px 8px; max-height: 190px; overflow: auto; scrollbar-width: thin; }
.chips button {
  border: 1px solid var(--border); border-radius: 4px; background: var(--panel-2); color: var(--text-dim);
  font-size: 11px; padding: 2px 6px; cursor: pointer;
}
.chips button.on { background: var(--accent); color: #111; }
.sizes {
  position: absolute; right: 6px; bottom: 6px; font-size: 11px; padding: 1px 6px; border-radius: 8px;
  background: #000a; color: #fff;
}
.item:hover { background: var(--panel-2); }
.item.on { background: #f5c40022; color: var(--accent); }
.hint { font-size: 12px; padding: 2px 8px; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }

.content { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.toolbar { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-bottom: 1px solid var(--border); }
.count { font-size: 13px; }
.crumb { font-size: 12px; color: var(--accent); max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spacer { flex: 1; }
.batch {
  display: flex; align-items: center; gap: 8px; padding: 8px 16px; background: #f5c40014;
  border-bottom: 1px solid #f5c40044; font-size: 13px;
}
.batch b { color: var(--accent); }
.scroller { flex: 1; overflow: auto; padding: 16px; }
.empty { text-align: center; margin-top: 80px; font-size: 15px; }
.empty a { color: var(--accent); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
.card {
  background: var(--panel); border: 2px solid transparent; border-radius: 8px; overflow: hidden; cursor: pointer;
  transition: border-color .12s, transform .12s;
}
.card:hover { border-color: #f5c40088; }
/* 屏幕外的卡片不渲染 */
.card, .arow { content-visibility: auto; }
.card { contain-intrinsic-size: auto 150px auto 200px; }
.arow { contain-intrinsic-size: auto 600px auto 44px; }
.card.sel { border-color: var(--accent); }
.card.removed { opacity: .45; }
.thumb { position: relative; aspect-ratio: 1; display: flex; align-items: center; justify-content: center; }
.thumb img { max-width: 100%; max-height: 100%; object-fit: contain; }
.thumb img.seq, .thumb img.model { width: 100%; height: 100%; }
.fav { position: absolute; top: 4px; right: 6px; color: var(--accent); text-shadow: 0 0 3px #000; }
.check {
  position: absolute; top: 6px; left: 6px; width: 18px; height: 18px; border-radius: 4px; border: 2px solid #fff8;
  background: #0008; color: var(--accent); font-size: 12px; display: flex; align-items: center; justify-content: center; font-weight: 700;
}
.card.sel .check { background: var(--accent); color: #111; border-color: var(--accent); }
.meta { padding: 6px 8px; }
.name { font-size: 12px; }
.sub { font-size: 11px; display: flex; align-items: center; gap: 4px; margin-top: 2px; }

.alist { display: flex; flex-direction: column; gap: 2px; }
.arow {
  display: grid; grid-template-columns: 34px 18px minmax(140px, 1fr) minmax(120px, 1.2fr) minmax(0, 1fr) 70px;
  align-items: center; gap: 12px; padding: 6px 10px; border-radius: 6px; cursor: pointer; background: var(--panel);
  border: 1px solid transparent; font-size: 13px;
}
.arow:not(.vrow) { grid-template-columns: 34px 18px minmax(140px, 5fr) minmax(90px, 1fr) minmax(0, 1fr) 70px; }
.arow:hover { border-color: #f5c40066; }
.arow.sel { border-color: var(--accent); background: #f5c40012; }
.arow.playing { background: #f5c40020; }
.arow.removed { opacity: .45; }
.arow .check { position: static; }
.arow.sel .check { background: var(--accent); color: #111; border-color: var(--accent); }
.play {
  width: 30px; height: 30px; border-radius: 50%; border: 0; background: var(--panel-2); color: var(--accent);
  cursor: pointer; font-size: 11px; display: flex; align-items: center; justify-content: center;
}
.play:hover { background: var(--accent); color: #111; }
.aname { display: flex; gap: 8px; align-items: center; }
.star { color: var(--accent); }
.afolder { font-size: 12px; }
.atags { display: flex; gap: 4px; overflow: hidden; }
.asize { text-align: right; font-size: 12px; }
.vicon { width: 30px; text-align: center; font-size: 16px; }
.vmeta { font-size: 12px; white-space: nowrap; margin-right: 6px; }
.sentinel { height: 40px; display: flex; justify-content: center; align-items: center; }
</style>
