<template>
  <n-drawer :show="show" :width="360" placement="right" @update:show="(v) => emit('update:show', v)">
    <n-drawer-content :title="`筛选：${heading}`" closable body-content-style="display: flex; flex-direction: column; gap: 14px; height: 100%">
      <n-input v-model:value="text" clearable :placeholder="`搜索名称、路径、备注${scope.kind === 'audio' ? '、台词' : ''}`" @keyup.enter="search" @clear="search" @blur="search" />
      <label>排序<n-select v-model:value="sort" :options="SORTS" /></label>
      <label>版本<n-select :value="version" clearable :options="versionOptions" placeholder="不限" @update:value="setVersion" /></label>
      <div class="row">
        <label>标签<n-select :value="Number(route.query.tag) || null" clearable filterable :options="tags.map((t) => ({ label: `${t.name}（${t.n}）`, value: t.id }))" placeholder="不限" @update:value="(v) => emit('set', { tag: v || undefined })" /></label>
        <n-button @click="managing = true">管理标签</n-button>
      </div>
      <n-checkbox :checked="!!route.query.removed" @update:checked="(v) => emit('set', { removed: v ? 1 : undefined })">只看游戏里已移除的</n-checkbox>
      <n-checkbox v-if="scope.kind === 'image'" v-model:checked="merge" title="同一张图的不同版本、同一个 3D 模型的贴图只显示一张，点开可以看全部">合并同图</n-checkbox>
      <folder-tree v-if="show" class="tree" :kind="scope.kind" :category="scope.category" :topic="scope.topic" :role="scope.role" :lang="scope.lang" :model-value="route.query.folder || ''" @update:model-value="(v) => emit('set', { folder: v || undefined })" />
    </n-drawer-content>
  </n-drawer>
  <tag-manager v-model:show="managing" :tags="tags" @changed="loadTags(); touched++" />
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { NButton, NCheckbox, NDrawer, NDrawerContent, NInput, NSelect } from 'naive-ui'
import { loadTags, merge, sort, tags, touched } from '../store'
import FolderTree from './FolderTree.vue'
import TagManager from './TagManager.vue'

const props = defineProps({ show: Boolean, scope: Object, versions: Array, heading: String })
const emit = defineEmits(['update:show', 'set'])
const route = useRoute()
const SORTS = [
  { label: '默认顺序', value: 'folder' }, { label: '按名称', value: 'name' }, { label: '最新入库', value: 'newest' },
  { label: '文件大小', value: 'size' }, { label: '画面尺寸', value: 'area' },
]
const managing = ref(false)

const text = ref('')
watch(() => props.show, (v) => { if (v) { text.value = route.query.q || ''; loadTags() } })
function search() {
  const q = (text.value || '').trim()
  if (q !== (route.query.q || '')) emit('set', { q: q || undefined })
}

const versionOptions = computed(() => props.versions.flatMap(({ version: v, added }) => [
  { label: `${v} 新增（${added}）`, value: `new:${v}` }, { label: `${v} 有改动`, value: `updated:${v}` },
]))
const version = computed(() => (route.query.new ? `new:${route.query.new}` : route.query.updated ? `updated:${route.query.updated}` : null))
function setVersion(v) {
  const [key, value] = (v || ':').split(':')
  emit('set', { new: undefined, updated: undefined, ...(key && { [key]: value }) })
}
</script>

<style scoped>
label { display: grid; gap: 4px; font-weight: 800; }
.row { display: flex; align-items: end; gap: 8px; }
.row label { flex: 1; }
.tree { flex: 1 0 280px; padding: 0; }
</style>
