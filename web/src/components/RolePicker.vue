<template>
  <n-modal :show="show" preset="card" title="选择角色" style="width: min(860px, 94vw)" @update:show="(v) => emit('update:show', v)">
    <div class="filters">
      <n-input v-model:value="q" clearable placeholder="搜索名字，如 艾莲 或 Ellen" />
      <n-select v-for="f in FILTERS" :key="f.key" v-model:value="picked[f.key]" clearable :placeholder="f.label" :options="options[f.key]" />
    </div>
    <div class="roles">
      <button v-for="r in shown" :key="r.id" :class="{ on: r.id === value }" :title="`${r.n} 个`" @click="pick(r)">
        <img v-if="r.icon" :src="thumbUrl(r.icon)" :alt="r.name" loading="lazy" />
        <span v-else class="blank">{{ r.name[0] }}</span>
        {{ r.name }}
      </button>
    </div>
    <p v-if="!shown.length" class="dim">没有符合条件的角色</p>
  </n-modal>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { NInput, NModal, NSelect } from 'naive-ui'
import { thumbUrl } from '../api'

const props = defineProps({ show: Boolean, roles: Array, value: String })
const emit = defineEmits(['update:show', 'pick'])
const FILTERS = [{ key: 'element', label: '属性' }, { key: 'job', label: '特性' }, { key: 'rank', label: '级别' }]
const q = ref('')
const picked = ref({})
const options = computed(() => Object.fromEntries(FILTERS.map(({ key }) => [
  key, [...new Set(props.roles.map((r) => r[key]))].filter(Boolean).map((v) => ({ label: v, value: v })),
])))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return props.roles.filter((r) =>
    (!s || r.name.includes(s) || r.codes.toLowerCase().includes(s))
    && FILTERS.every(({ key }) => !picked.value[key] || r[key] === picked.value[key]))
})
watch(() => props.show, (v) => { if (v) { q.value = ''; picked.value = {} } })
function pick(r) {
  emit('pick', r.id)
  emit('update:show', false)
}
</script>

<style scoped>
.filters { display: flex; flex-wrap: wrap; gap: 8px; }
.filters .n-input { flex: 1 1 240px; }
.filters .n-select { flex: 1 1 100px; max-width: 130px; }
.roles { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; margin-top: 12px; max-height: 60vh; overflow: auto; }
.roles button {
  display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 8px 4px; font-size: 12px;
  border: 1px solid transparent; border-radius: 8px; background: none; color: inherit; cursor: pointer;
}
.roles button:hover { background: var(--panel-2); }
.roles button.on { border-color: var(--accent); }
.roles img, .blank { width: 64px; height: 64px; border-radius: 50%; object-fit: cover; background: var(--panel-2); }
.blank { display: flex; align-items: center; justify-content: center; font-size: 22px; }
</style>
