<template>
  <n-drawer :show="id != null" @update:show="(v) => !v && emit('update:id', null)" :width="460" placement="right">
    <n-drawer-content v-if="a" :title="a.note || a.name" closable>
      <div v-if="a.kind === 'image'" class="preview checker" :class="{ zoom }" @click="zoom = !zoom">
        <img :src="`/api/assets/${a.id}/file`" :alt="a.name" />
      </div>
      <div v-else-if="a.kind === 'video'" class="video-box">
        <div class="big">🎬</div>
        <div>{{ a.width }} × {{ a.height }} · {{ formatDuration(a.duration) }}</div>
        <div class="dim small">
          游戏视频是加密的 CRI USM 格式，网页里不能直接播放。可以下载原始 .usm，用支持解密的第三方工具转换。
        </div>
      </div>
      <div v-else class="audio-box">
        <n-button type="primary" round @click="emit('play', a)">
          {{ playingId === a.id ? '❚❚ 暂停' : '▶ 播放' }}
        </n-button>
        <span class="dim">首次播放需要解码，稍等一下</span>
      </div>

      <div class="actions">
        <n-button size="small" :type="a.favorite ? 'primary' : 'default'" @click="toggleFav">
          {{ a.favorite ? '★ 已收藏' : '☆ 收藏' }}
        </n-button>
        <n-button size="small" tag="a" :href="`/api/assets/${a.id}/file?download=true`">{{ a.kind === 'video' ? '下载原始 .usm' : '下载' }}</n-button>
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
        <n-descriptions-item label="名称"><span class="mono">{{ a.name }}</span></n-descriptions-item>
        <n-descriptions-item label="目录"><span class="mono brk">{{ a.folder || '（根目录）' }}</span></n-descriptions-item>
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
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import {
  NButton, NDescriptions, NDescriptionsItem, NDrawer, NDrawerContent, NInput, NSelect, NTag, useMessage,
} from 'naive-ui'
import { api, formatDuration, formatSize } from '../api'

const props = defineProps({ id: Number, tags: Array, playingId: Number })
const emit = defineEmits(['update:id', 'changed', 'tags-changed', 'play'])
const msg = useMessage()
const a = ref(null)
const note = ref('')
const zoom = ref(false)
const tagOptions = computed(() => (props.tags || []).map((t) => ({ label: t.name, value: t.name })))

watch(() => props.id, async (id) => {
  zoom.value = false
  if (id == null) return
  try {
    a.value = await api.get(`/api/assets/${id}`)
    note.value = a.value.note
  } catch (e) {
    msg.error(e.message)
  }
})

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
    const r = await api.post('/api/export/folder', { ids: [a.value.id] })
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
.video-box { text-align: center; padding: 24px 12px; background: var(--panel-2); border-radius: 8px; display: flex; flex-direction: column; gap: 8px; }
.video-box .big { font-size: 40px; }
.small { font-size: 12px; line-height: 1.6; }
.audio-box { display: flex; align-items: center; gap: 12px; padding: 20px 0; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0; }
.field { margin-bottom: 14px; }
.label { font-size: 12px; color: var(--text-dim); margin-bottom: 4px; }
.desc { margin-top: 8px; }
.brk { word-break: break-all; }
</style>
