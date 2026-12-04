<template>
  <div>
    <div class="stage checker">
      <canvas v-show="grid" ref="canvas" title="点击暂停或继续" @click="playing = !playing" />
      <img v-if="!grid && img" :src="img.src" />
    </div>
    <div v-if="!grid" class="dim small">{{ status }}</div>
    <div v-if="grid" class="bar">
      <n-button size="small" type="primary" @click="playing = !playing">{{ playing ? '❚❚ 暂停' : '▶ 播放' }}</n-button>
      <n-slider
        :value="frame + 1" :min="1" :max="grid.count" :format-tooltip="(v) => `第 ${v} 帧`"
        @update:value="(v) => { playing = false; frame = v - 1 }"
      />
      <span class="dim small count">{{ frame + 1 }} / {{ grid.count }}</span>
    </div>
    <div class="bar">
      <n-select v-if="grid" v-model:value="fps" size="small" class="fps" :options="FPS" />
      <n-button v-if="grid" size="small" @click="emit('sheet')">看整张图</n-button>
      <n-button size="small" quaternary :disabled="!img" @click="editing = !editing">调整格子</n-button>
    </div>
    <div v-if="editing" class="bar small">
      每帧
      <n-input-number :value="grid?.w" size="small" :show-button="false" :min="1" placeholder="宽" @update:value="(v) => edit({ w: v })" />
      ×
      <n-input-number :value="grid?.h" size="small" :show-button="false" :min="1" placeholder="高" @update:value="(v) => edit({ h: v })" />
      共
      <n-input-number :value="grid?.count" size="small" :show-button="false" :min="1" :precision="0" placeholder="帧数" @update:value="(v) => edit({ count: v })" />
      帧
      <n-button size="small" quaternary @click="reset">自动识别</n-button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { NButton, NInputNumber, NSelect, NSlider } from 'naive-ui'
import { detectFrames } from '../frames'

const props = defineProps({ asset: Object })
const emit = defineEmits(['sheet'])
const FPS = [8, 12, 15, 24, 30, 60].map((value) => ({ value, label: `每秒 ${value} 帧` }))
const KEY = `zzz.frames.${props.asset.id}` // 手动调整过的格子记在浏览器里

const canvas = ref(null)
const img = shallowRef(null)
const grid = ref(null)
const frame = ref(0)
const playing = ref(true)
const fps = ref(24)
const editing = ref(false)
const status = ref('正在识别每一帧…')

function draw() {
  const g = grid.value, c = canvas.value
  if (!g || !c) return
  const w = Math.round(g.w), h = Math.round(g.h)
  if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h })
  const ctx = c.getContext('2d')
  ctx.clearRect(0, 0, w, h)
  ctx.drawImage(img.value, (frame.value % g.cols) * g.w, Math.floor(frame.value / g.cols) * g.h, g.w, g.h, 0, 0, w, h)
}
watch([grid, frame], draw, { flush: 'post' })

function detect() {
  grid.value = detectFrames(img.value, props.asset.name)
  frame.value = 0
  if (!grid.value) {
    status.value = '没认出每一帧的大小，先显示整张图。如果它是动画，可以点“调整格子”填写每帧的宽高。'
  } else fps.value = grid.value.count <= 16 ? 12 : 24
}
function edit(change) {
  const W = img.value.naturalWidth, H = img.value.naturalHeight
  const g = { w: W, h: H, ...grid.value, ...change }
  if (!g.w || !g.h) return
  g.w = Math.min(g.w, W)
  g.h = Math.min(g.h, H)
  g.cols = Math.max(1, Math.floor(W / g.w + 0.01))
  const max = g.cols * Math.max(1, Math.floor(H / g.h + 0.01))
  g.count = Math.min(change.count || (change.w || change.h ? max : g.count), max)
  frame.value = Math.min(frame.value, g.count - 1)
  grid.value = g
  localStorage.setItem(KEY, JSON.stringify(g))
}
function reset() {
  localStorage.removeItem(KEY)
  detect()
}

let raf = 0, last = 0
function tick(now) {
  raf = requestAnimationFrame(tick)
  const step = 1000 / fps.value
  if (!playing.value || !grid.value) last = now
  else if (now - last >= step) {
    last = now - last > step * 4 ? now : last + step
    frame.value = (frame.value + 1) % grid.value.count
  }
}
let gone = false
onMounted(() => {
  const el = new Image()
  el.onload = () => {
    if (gone) return
    img.value = el
    const saved = localStorage.getItem(KEY)
    if (saved) grid.value = JSON.parse(saved)
    else detect()
  }
  el.onerror = () => { status.value = '图片读取失败' }
  el.src = `/api/assets/${props.asset.id}/file`
  raf = requestAnimationFrame(tick)
})
onUnmounted(() => { gone = true; cancelAnimationFrame(raf) })
</script>

<style scoped>
.stage { border-radius: 8px; height: 320px; display: flex; align-items: center; justify-content: center; overflow: hidden; }
.stage canvas { width: 100%; height: 100%; object-fit: contain; cursor: pointer; }
.stage img { max-width: 100%; max-height: 100%; }
.small { font-size: 12px; line-height: 1.6; }
.bar { display: flex; align-items: center; gap: 8px; margin-top: 8px; white-space: nowrap; }
.count { white-space: nowrap; font-variant-numeric: tabular-nums; }
.fps { width: 130px; }
</style>
