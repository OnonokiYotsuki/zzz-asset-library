<template>
  <n-modal :show="show" preset="card" title="选择角色" style="width: min(860px, 94vw)" @update:show="(v) => emit('update:show', v)">
    <n-input v-model:value="q" clearable placeholder="搜索名字，如 艾莲 或 Ellen" />
    <div class="roles">
      <button v-for="r in shown" :key="r.id" :class="{ on: r.id === value }" :title="`${r.n} 张`" @click="pick(r)">
        <img v-if="r.icon" :src="thumbUrl(r.icon)" :alt="r.name" loading="lazy" />
        <span v-else class="blank">{{ r.name[0] }}</span>
        {{ r.name }}
      </button>
    </div>
    <p v-if="!shown.length" class="dim">没有找到这个角色</p>
  </n-modal>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { NInput, NModal } from 'naive-ui'
import { thumbUrl } from '../api'

const props = defineProps({ show: Boolean, roles: Array, value: String })
const emit = defineEmits(['update:show', 'pick'])
const q = ref('')
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return props.roles.filter((r) => !s || r.name.includes(s) || r.codes.toLowerCase().includes(s))
})
watch(() => props.show, (v) => { if (v) q.value = '' })
function pick(r) {
  emit('pick', r.id)
  emit('update:show', false)
}
</script>

<style scoped>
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
