<template>
  <div class="player">
    <div class="stage">
      <canvas v-show="grid" ref="canvas" title="点击暂停或继续" @click="playing = !playing" />
      <img v-if="!grid && img" :src="img.src" />
    </div>
    <div v-if="!grid" class="small">{{ status }}</div>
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
      <n-button size="small" quaternary :disabled="!img" @click="editing = !editing">调整格子</n-button>
    </div>
    <div v-if="editing" class="bar small">
      每帧
      <n-input-number :value="grid?.w" size="small" :show-button="false" :update-value-on-input="false" :min="1" placeholder="宽" @update:value="(v) => edit({ w: v })" />
      ×
      <n-input-number :value="grid?.h" size="small" :show-button="false" :update-value-on-input="false" :min="1" placeholder="高" @update:value="(v) => edit({ h: v })" />
      共
      <n-input-number :value="grid?.count" size="small" :show-button="false" :update-value-on-input="false" :min="1" :precision="0" placeholder="帧数" @update:value="(v) => edit({ count: v })" />
      帧
      <n-button size="small" quaternary @click="reset">自动识别</n-button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { NButton, NInputNumber, NSelect, NSlider, useMessage } from 'naive-ui'
import { api } from '../api'

const props = defineProps({ asset: Object })
const emit = defineEmits(['info', 'edited'])
const msg = useMessage()
const FPS = [8, 12, 15, 24, 30, 60].map((value) => ({ value, label: `每秒 ${value} 帧` }))
const URL = `/api/assets/${props.asset.id}/frames`

const canvas = ref(null)
const img = shallowRef(null)
const grid = ref(null)
const frame = ref(0)
const playing = ref(true)
const fps = ref(24)
defineExpose({ toggle: () => { playing.value = !playing.value } })
const editing = ref(false)
const status = ref('正在识别每一帧…')

function draw() {
  const g = grid.value, c = canvas.value
  if (!g || !c) return
  const w = Math.round(g.w), h = Math.round(g.h)
  if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h })
  const ctx = c.getContext('2d')
  ctx.clearRect(0, 0, w, h)
  const row = Math.floor(frame.value / g.cols) * g.h
  // flip：从左下角往上排
  ctx.drawImage(img.value, (frame.value % g.cols) * g.w, g.flip ? img.value.naturalHeight - row - g.h : row, g.w, g.h, 0, 0, w, h)
}
watch([grid, frame], draw, { flush: 'post' })
watch([grid, fps], () => emit('info', grid.value && { fps: fps.value }), { immediate: true })

function show(r) {
  grid.value = r.grid
  frame.value = 0
  if (r.grid) fps.value = r.fps
  else status.value = '没认出每一帧的大小，先显示整张图。如果它是动画，可以点“调整格子”填写每帧的宽高。'
}
async function save(data) {
  try {
    show(await api.put(URL, data))
    emit('edited')
  } catch (e) {
    msg.error(e.message)
  }
}
function edit(change) {
  // 改了宽高就重新排满，帧数再另外改
  const { w, h } = { w: props.asset.width, h: props.asset.height, ...grid.value, ...change }
  if (w && h) save({ w, h, count: change.count, flip: grid.value?.flip })
}
const reset = () => save({})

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
  el.onload = async () => {
    try {
      const r = await api.get(URL)
      if (gone) return
      img.value = el
      show(r)
    } catch (e) {
      status.value = e.message
    }
  }
  el.onerror = () => { status.value = '图片读取失败' }
  el.src = `/api/assets/${props.asset.id}/file`
  raf = requestAnimationFrame(tick)
})
onUnmounted(() => { gone = true; cancelAnimationFrame(raf) })
</script>

<style scoped>
.player { display: flex; flex-direction: column; }
/* 画面铺满剩下的空间；不能让画布按自己的比例撑高，不然播放条会被挤出去 */
.stage { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.stage canvas, .stage img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
.stage canvas { cursor: pointer; }
.small { font-size: 12px; line-height: 1.6; }
.bar { display: flex; align-items: center; gap: 8px; width: min(100%, 560px); margin: 8px auto 0; padding: 6px 12px; border-radius: 22px; background: #fff; color: #111; white-space: nowrap; }
.count { white-space: nowrap; font-variant-numeric: tabular-nums; }
.fps { width: 130px; }
</style>
