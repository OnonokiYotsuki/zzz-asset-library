<template>
  <div class="ft">
    <n-input v-model:value="filter" size="small" clearable placeholder="筛选目录" />
    <div class="tree-wrap">
      <n-tree
        v-if="treeData.length"
        block-line virtual-scroll :data="treeData" :pattern="filter" :show-irrelevant-nodes="false"
        :selected-keys="modelValue ? [modelValue] : []" :expanded-keys="expanded"
        @update:expanded-keys="(k) => (expanded = k)"
        @update:selected-keys="onSelect" :render-label="renderLabel" style="height: 100%"
      />
    </div>
  </div>
</template>

<script setup>
import { h, ref, watch } from 'vue'
import { NInput, NTree } from 'naive-ui'
import { api } from '../api'

const props = defineProps({ kind: String, category: String, topic: String, role: String, lang: String, modelValue: String, reloadKey: Number })
const emit = defineEmits(['update:modelValue'])
const treeData = ref([])
const expanded = ref([])
const filter = ref('')

// 把 “a/b/c” 形式的目录列表合成树；只有一个子目录的链会被合并成一层，避免太深
function build(rows) {
  const root = { children: new Map(), count: 0 }
  for (const { path, count } of rows) {
    let node = root
    node.count += count
    if (!path) continue
    for (const part of path.split('/')) {
      if (!node.children.has(part)) node.children.set(part, { children: new Map(), count: 0 })
      node = node.children.get(part)
      node.count += count
    }
  }
  function toNodes(node, prefix) {
    const out = []
    for (const [name, child] of [...node.children.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
      let label = name, key = prefix ? `${prefix}/${name}` : name, cur = child
      while (cur.children.size === 1) {
        const [n2, c2] = [...cur.children.entries()][0]
        if (c2.count !== cur.count) break
        label += '/' + n2; key += '/' + n2; cur = c2
      }
      const kids = toNodes(cur, key)
      out.push({ key, label, count: cur.count, children: kids.length ? kids : undefined, isLeaf: !kids.length })
    }
    return out
  }
  return toNodes(root, '')
}

async function load() {
  try {
    const rows = await api.get('/api/folders', { kind: props.kind, category: props.category, topic: props.topic, role: props.role, lang: props.lang })
    treeData.value = build(rows)
    if (treeData.value.length === 1) expanded.value = [treeData.value[0].key]
  } catch {
    treeData.value = []
  }
}

function onSelect(keys) {
  emit('update:modelValue', keys[0] || '')
}

function renderLabel({ option }) {
  return h('span', { class: 'lbl', title: option.key }, [
    h('span', { class: 'n' }, option.label),
    h('span', { class: 'c' }, option.count),
  ])
}

watch(() => [props.kind, props.category, props.topic, props.role, props.lang, props.reloadKey], load, { immediate: true })
</script>

<style scoped>
.ft { display: flex; flex-direction: column; gap: 6px; height: 100%; min-height: 0; padding: 0 4px; }
.tree-wrap { flex: 1; min-height: 0; }
:deep(.lbl) { display: flex; gap: 6px; font-size: 13px; }
:deep(.lbl .n) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
:deep(.lbl .c) { color: var(--text-dim); font-size: 11px; margin-left: auto; padding-right: 4px; }
</style>
