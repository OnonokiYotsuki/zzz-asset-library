<template>
  <transition><div v-if="picked.size && !view" class="tray" role="region" aria-label="选中的素材">
    <b :key="picked.size">{{ num(picked.size) }}</b>
    <div class="pics">
      <template v-for="a in last" :key="a.id">
        <img v-if="a.kind === 'image'" :src="thumbUrl(a)" alt="" />
        <span v-else><video-thumb v-if="a.kind === 'video'" :asset="a" /><ico v-else i="audio" /></span>
      </template>
    </div>
    <button class="btn" @click="clearPicked">清空</button>
    <n-dropdown trigger="click" placement="top" :options="actions" @select="run"><button class="btn" aria-label="更多操作"><ico i="more" /></button></n-dropdown>
    <button class="btn lime" :disabled="busy" @click="toFolder"><ico i="down" :s="16" /> {{ busy ? '导出中' : '导出' }}</button>
  </div></transition>

  <n-modal v-model:show="tagging" preset="card" title="给选中素材打标签" style="width: 420px">
    <n-select v-model:value="names" multiple filterable tag :options="tags.map((t) => ({ label: t.name, value: t.name }))" placeholder="选择已有标签，或输入新标签后回车" />
    <template #footer>
      <n-space justify="end">
        <n-button :disabled="!names.length" @click="setTags(false)">移除这些标签</n-button>
        <n-button type="primary" :disabled="!names.length" @click="setTags(true)">添加</n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<script setup>
import { computed, ref } from 'vue'
import { NButton, NDropdown, NModal, NSelect, NSpace } from 'naive-ui'
import { api, downloadZip, num, SEQ_FORMATS, seqFormat, thumbUrl } from '../api'
import { clearPicked, loadTags, merge, msg, picked, tags, touched, view } from '../store'
import { Ico } from '../ui'
import VideoThumb from './VideoThumb.vue'

const busy = ref(false)
const tagging = ref(false)
const names = ref([])
const last = computed(() => [...picked.values()].slice(-6))
// 全选时有些还没加载出来，不知道种类的也算可能有
const hasSeq = computed(() => [...picked.values()].some((a) => a.kind === 'image' && (!a.category || a.category === 'seq')))
const actions = computed(() => [
  { key: 'zip', label: '打包下载' },
  ...(hasSeq.value ? [{ type: 'divider', key: 'd1' }, ...SEQ_FORMATS.map((f) => ({ key: `seq:${f.value}`, label: `${seqFormat.value === f.value ? '✓ ' : ''}${f.label}` }))] : []),
  { type: 'divider', key: 'd2' },
  { key: 'tag', label: '打标签' }, { key: 'fav', label: '收藏' }, { key: 'unfav', label: '取消收藏' },
])
const ids = () => [...picked.keys()]

async function work(fn) {
  try { await fn() } catch (e) { msg.error(e.message) }
}
function run(key) {
  if (key.startsWith('seq:')) seqFormat.value = key.slice(4)
  else if (key === 'tag') { names.value = []; tagging.value = true }
  else if (key === 'zip') toZip()
  else work(async () => {
    await api.post('/api/assets/batch', { ids: ids(), favorite: key === 'fav' })
    touched.value++
    msg.success(key === 'fav' ? '已收藏' : '已取消收藏')
  })
}
const setTags = (add) => work(async () => {
  const byName = Object.fromEntries(tags.value.map((t) => [t.name, t.id]))
  await api.post('/api/assets/batch', { ids: ids(), ...(add ? { add_tags: names.value } : { remove_tag_ids: names.value.map((n) => byName[n]).filter(Boolean) }) })
  tagging.value = false
  loadTags()
  touched.value++
  msg.success('标签已更新')
})
async function toFolder() {
  busy.value = true
  await work(async () => {
    const r = await api.post('/api/export/folder', { ids: ids(), seq: seqFormat.value, merge: merge.value })
    if (r.job) msg.info('导出任务已开始，可以在顶部看到进度')
    else if (r.failed.length) msg.warning(`导出 ${r.ok} 个，失败 ${r.failed.length} 个：${r.failed[0].error}`)
    else msg.success(`已导出 ${r.ok} 个到 ${r.target}`)
  })
  busy.value = false
}
async function toZip() {
  busy.value = true
  await work(async () => {
    const failed = await downloadZip(ids(), merge.value)
    if (failed) msg.warning(`有 ${failed} 个素材没能打包`)
  })
  busy.value = false
}
</script>

<style scoped>
.tray { position: fixed; left: 50%; bottom: 22px; z-index: 40; transform: translateX(-50%); display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 24px; border-radius: 34px; background: #000; color: #fff; box-shadow: 0 0 0 3px #000, 0 0 0 5px #8d8d8d; white-space: nowrap; }
.v-enter-active, .v-leave-active { transition: translate .22s cubic-bezier(.2, .8, .2, 1); }
.v-enter-from, .v-leave-to { translate: 0 calc(100% + 30px); }
.tray > b { font: 34px/1 var(--num); color: var(--lime); animation: bump .18s; }
@keyframes bump { from { scale: 1.35; } }
.pics { display: flex; margin-right: 4px; }
.pics > * { flex: none; width: 44px; height: 44px; margin-left: -14px; border: 2px solid #000; border-radius: 12px; background: #555; }
.pics > :first-child { margin-left: 0; }
.pics img { object-fit: cover; }
.pics > span { display: grid; place-items: center; overflow: hidden; color: var(--lime); }
@media (max-width: 620px) { .pics > :nth-child(n + 4) { display: none; } }
</style>
