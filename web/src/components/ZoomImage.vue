<template>
  <div
    ref="box" class="zoomer" :class="{ zoomed: zoom }"
    @wheel.prevent="onWheel" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="drag = null"
  >
    <span ref="plate" class="plate" :style="style"><img v-tone :src="src" :alt="asset.name" draggable="false" /></span>
    <button v-if="zoom" class="pct" title="恢复到合适大小" @pointerdown.stop @click="zoom = null">{{ Math.round(zoom.k * 100) }}%</button>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { fileUrl, thumbUrl } from '../api'
import { move, seat, vTone } from '../ui'

const props = defineProps({ asset: Object, from: Object }) // from 是列表里那张小图的位置，从那里放大出来
const emit = defineEmits(['close', 'step'])
const { width: w, height: h } = props.asset

// 先显示缩略图，原图加载好再换上
const src = ref(props.from?.src || thumbUrl(props.asset))
const full = new Image()
full.onload = () => { src.value = full.src }
full.src = fileUrl(props.asset.id)

// k 是相对原图的倍数，x、y 是偏离中心的距离；zoom 为空时是合适大小，小图最多放大到 2.5 倍
const box = ref(null)
const area = ref({ width: 0, height: 0 })
const zoom = ref(null)
const fit = computed(() => Math.max(0, Math.min((area.value.width - (area.value.width > 600 ? 152 : 16)) / w, (area.value.height - 48) / h, 2.5)))
const now = computed(() => zoom.value || { k: fit.value, x: 0, y: 0 })
const style = computed(() => ({ width: w * now.value.k + 'px', height: h * now.value.k + 'px', transform: `translate(calc(-50% + ${now.value.x}px), calc(-50% + ${now.value.y}px))` }))

function place(k, x, y) {
  // 最多拖到边缘多露出一点，不会拖丢
  const keep = (v, size, room) => { const max = Math.max(0, (size * k - room) / 2 + 80); return Math.max(-max, Math.min(max, v)) }
  zoom.value = k <= fit.value * 1.01 ? null : { k, x: keep(x, w, area.value.width), y: keep(y, h, area.value.height) }
}
// 鼠标指着的地方保持不动
function zoomTo(k, e) {
  const b = box.value.getBoundingClientRect(), o = now.value
  const cx = e.clientX - b.left - b.width / 2, cy = e.clientY - b.top - b.height / 2
  k = Math.min(k, Math.max(8, fit.value * 4))
  place(k, cx - ((cx - o.x) * k) / o.k, cy - ((cy - o.y) * k) / o.k)
}
const onWheel = (e) => zoomTo(now.value.k * Math.exp(-e.deltaY * (e.deltaMode ? 0.045 : 0.0015)), e)

const drag = ref(null)
function onDown(e) {
  if (e.button) return
  drag.value = { sx: e.clientX, sy: e.clientY, from: now.value, onImage: e.target !== box.value, moved: false }
  box.value.setPointerCapture(e.pointerId)
}
function onMove(e) {
  const d = drag.value
  if (!d) return
  const dx = e.clientX - d.sx, dy = e.clientY - d.sy
  if (Math.hypot(dx, dy) > 5) d.moved = true
  if (d.moved && zoom.value) place(d.from.k, d.from.x + dx, d.from.y + dy)
}
function onUp(e) {
  const d = drag.value
  drag.value = null
  if (!d) return
  const dx = e.clientX - d.sx
  if (d.moved) {
    // 触屏左右滑动切换
    if (!zoom.value && e.pointerType === 'touch' && Math.abs(dx) > 50) emit('step', dx > 0 ? -1 : 1)
  } else if (zoom.value) zoom.value = null
  else if (!d.onImage) emit('close')
  else zoomTo(fit.value < 0.8 ? 1 : fit.value * 2.5, e)
}

const plate = ref(null)
let observer, from = props.from
onMounted(() => {
  observer = new ResizeObserver(([e]) => {
    area.value = e.contentRect; if (zoom.value) place(zoom.value.k, zoom.value.x, zoom.value.y)
    if (from) nextTick(() => {
      if (from && plate.value?.offsetWidth) move(plate.value, [{ transform: seat(plate.value, from), offset: 0 }], 260).onfinish = (e) => e.target.cancel()
      from = null
    })
  })
  observer.observe(box.value)
})
onUnmounted(() => observer.disconnect())
</script>

<style scoped>
.zoomer { position: absolute; inset: 0; overflow: hidden; touch-action: none; user-select: none; }
.plate { position: absolute; left: 50%; top: 50%; cursor: zoom-in; }
.zoomed { cursor: grab; }
.zoomed .plate { cursor: inherit; }
.zoomed:active { cursor: grabbing; }
/* 几乎全黑的透明图垫浅色，不然在黑底上看不见 */
.plate[data-black] { border-radius: 14px; background: #dcdcdc; }
img { display: block; width: 100%; height: 100%; }
.pct { position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%); padding: 7px 14px; border-radius: 16px; background: #fff; color: #111; font: 16px/1 var(--num); }
.pct:hover { background: var(--lime); }
</style>
