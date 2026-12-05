<template>
  <img v-if="covers.get(asset.id)" :src="thumbUrl(asset)" alt="" draggable="false" />
  <span v-else ref="box" class="film"><ico i="play" :s="22" /></span>
</template>

<script>
import { shallowReactive } from 'vue'
import { thumbUrl } from '../api'

// 第一次要现场截图，一次最多做 4 个，免得占满连接、拖慢其他操作
const covers = shallowReactive(new Map()) // 素材 → 有没有封面，截不出来的这次就不再试
const waiting = new Map() // 页面上的位置 → 素材
let running = 0
function next() {
  for (const [el, asset] of waiting) {
    if (running >= 4) return
    waiting.delete(el)
    if (covers.has(asset.id)) continue
    covers.set(asset.id, false)
    running++
    const img = new Image()
    img.onload = img.onerror = (e) => {
      covers.set(asset.id, e.type === 'load')
      running--
      next()
    }
    img.src = thumbUrl(asset)
  }
}
</script>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { Ico } from '../ui'

const props = defineProps({ asset: Object })
const box = ref(null)
let observer, el
onMounted(() => {
  if (covers.has(props.asset.id)) return
  el = box.value
  observer = new IntersectionObserver(([e]) => {
    // 滚走了就先不做
    if (!e.isIntersecting) waiting.delete(el)
    else { waiting.set(el, props.asset); next() }
  }, { rootMargin: '200px' })
  observer.observe(el)
})
onUnmounted(() => { observer?.disconnect(); waiting.delete(el) })
</script>

<style scoped>
img { width: 100%; height: 100%; object-fit: cover; }
.film { display: grid; place-items: center; width: 100%; height: 100%; color: var(--lime); background: #0b0b0b; }
</style>
