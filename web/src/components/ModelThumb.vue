<template>
  <img v-if="src" :src="src" loading="lazy" :alt="asset.model.name" class="model" />
  <span v-else ref="box" class="dim">正在画 3D 封面…</span>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { modelThumbs, thumbUrl } from '../api'

const props = defineProps({ asset: Object })
const box = ref(null)
const failed = ref(false) // 画不出来就显示贴图
const src = computed(() => {
  const { name, thumb } = props.asset.model
  const v = modelThumbs[name] || thumb
  return v ? `/api/models/${encodeURIComponent(name)}/thumb?v=${v}` : failed.value ? thumbUrl(props.asset) : ''
})

let near = false // 在屏幕上或快到了；滚走了就先不画
let observer
async function make() {
  const { name } = props.asset.model
  try {
    const { makeThumb } = await import('../model3d')
    if (await makeThumb(props.asset.id, () => (near && !modelThumbs[name] ? box.value : null))) modelThumbs[name] = Date.now()
  } catch {
    failed.value = true
  }
}
onMounted(() => {
  if (src.value) return
  observer = new IntersectionObserver(([e]) => {
    const before = near
    near = e.isIntersecting
    if (near && !before) make()
  }, { rootMargin: '200px' })
  observer.observe(box.value)
})
onUnmounted(() => { near = false; observer?.disconnect() })
</script>

<style scoped>
span { font-size: 12px; }
</style>
