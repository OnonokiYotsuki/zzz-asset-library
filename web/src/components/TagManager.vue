<template>
  <n-modal :show="show" @update:show="(v) => emit('update:show', v)" preset="card" title="管理标签" style="width: 460px">
    <div class="row new">
      <n-input v-model:value="newName" placeholder="新标签名" @keyup.enter="create" />
      <n-color-picker v-model:value="newColor" :show-alpha="false" style="width: 70px" :swatches="swatches" />
      <n-button type="primary" @click="create" :disabled="!newName.trim()">添加</n-button>
    </div>
    <div v-for="t in tags" :key="t.id" class="row">
      <n-color-picker :value="t.color" :show-alpha="false" style="width: 70px" :swatches="swatches"
        @update:value="(c) => update(t, { color: c })" />
      <n-input :default-value="t.name" @change="(v) => update(t, { name: v })" />
      <span class="dim n">{{ t.n }}</span>
      <n-popconfirm @positive-click="remove(t)">
        <template #trigger><n-button quaternary type="error" size="small">删除</n-button></template>
        删除标签“{{ t.name }}”？素材本身不会被删除。
      </n-popconfirm>
    </div>
    <div v-if="!tags.length" class="dim">还没有标签</div>
  </n-modal>
</template>

<script setup>
import { ref } from 'vue'
import { NButton, NColorPicker, NInput, NModal, NPopconfirm, useMessage } from 'naive-ui'
import { api } from '../api'

defineProps({ show: Boolean, tags: Array })
const emit = defineEmits(['update:show', 'changed'])
const msg = useMessage()
const swatches = ['#f5c400', '#ff6b6b', '#4dabf7', '#51cf66', '#cc5de8', '#ff922b', '#20c997', '#adb5bd']
const newName = ref('')
const newColor = ref('#4dabf7')

async function create() {
  if (!newName.value.trim()) return
  await api.post('/api/tags', { name: newName.value.trim(), color: newColor.value })
  newName.value = ''
  emit('changed')
}
async function update(t, data) {
  try {
    await api.patch(`/api/tags/${t.id}`, data)
    emit('changed')
  } catch (e) {
    msg.error(e.message)
  }
}
async function remove(t) {
  await api.del(`/api/tags/${t.id}`)
  emit('changed')
}
</script>

<style scoped>
.row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.row.new { margin-bottom: 16px; }
.n { width: 40px; text-align: right; font-size: 12px; }
</style>
