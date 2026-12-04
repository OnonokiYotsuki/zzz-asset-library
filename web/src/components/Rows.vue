<template>
  <div ref="el">
    <div v-for="r in rows" :key="r.tiles[0].id" class="row" :style="{ '--h': r.h + 'px', containIntrinsicHeight: r.h + 26 + 'px' }">
      <tile v-for="a in r.tiles" :key="a.id" :a="a" :list="items" :style="{ width: shape(a) * r.h + 'px' }" @open="(x) => emit('open', x)" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import Tile from './Tile.vue'

const props = defineProps({ items: Array })
const emit = defineEmits(['open'])
const el = ref(null)
const width = ref(0)
const GAP = 10

// 序列帧和 3D 封面都按方形放，和原图比例无关
const shape = (a) => (a.model || a.category === 'seq' ? 1 : Math.min(11, Math.max(0.62, (a.width || 16) / (a.height || 9))))

// 每一行刚好铺满宽度，最后一行不拉大
const rows = computed(() => {
  if (!width.value) return []
  const want = width.value < 700 ? 130 : 170
  const out = []
  let tiles = [], sum = 0, wide = []
  const fit = (s, n) => (width.value - 0.5 - GAP * (n - 1)) / s
  const end = (h) => {
    if (tiles.length) out.push({ tiles, h })
    for (const a of wide) out.push({ tiles: [a], h: Math.min(want, fit(shape(a), 1)) })
    tiles = []
    wide = []
    sum = 0
  }
  for (const a of props.items) {
    const r = shape(a)
    // 长条图单独占一行，排在当前这行后面，免得把同行的图压得很小
    if (r > 5) {
      wide.push(a)
      if (!tiles.length) end()
      continue
    }
    // 加进来会太矮，就在这里换行
    if (tiles.length && fit(sum, tiles.length) < want * 1.5 && fit(sum + r, tiles.length + 1) < want * 0.8) end(fit(sum, tiles.length))
    tiles.push(a)
    sum += r
    if (fit(sum, tiles.length) <= want) end(fit(sum, tiles.length))
  }
  end(tiles.length && Math.min(want, fit(sum, tiles.length)))
  return out
})

let observer
onMounted(() => {
  // 切到别的页面时宽度是 0，先不重排
  observer = new ResizeObserver(() => { width.value = el.value?.clientWidth || width.value })
  observer.observe(el.value)
})
onUnmounted(() => observer.disconnect())
</script>

<style scoped>
/* 屏幕外的行不渲染 */
.row { display: flex; gap: 10px; margin-bottom: 10px; content-visibility: auto; }
</style>
