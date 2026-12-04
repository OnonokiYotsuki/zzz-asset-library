<template>
  <div class="wrap">
    <div ref="stage" class="stage">
      <div v-if="status" class="status">{{ status }}</div>
    </div>
    <div class="side">
      <n-select
        v-if="models.length > 1" v-model:value="current" size="small" filterable
        :options="models.map((m, i) => ({ label: m.name, value: i }))"
      />
      <div v-else class="name">{{ models[0]?.name }}</div>
      <n-checkbox v-for="p in parts" :key="p.name" :checked="p.on" :title="p.name" @update:checked="(v) => toggle(p, v)">
        <span :class="{ bad: p.state === 'error' }">{{ partLabel(p.name) }}{{ note(p) }}</span>
      </n-checkbox>
      <p class="dim">左键拖动旋转，滚轮缩放，右键拖动平移</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { NCheckbox, NSelect } from 'naive-ui'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { api } from '../api'
import { createStage } from '../model3d'

const props = defineProps({ assetId: Number })
const stage = ref(null)
const models = ref([])
const current = ref(0)
const parts = ref([])
const message = ref('')
const status = computed(() => {
  const left = parts.value.filter((p) => p.state === 'loading').length
  return message.value || (left ? `正在解模型，还剩 ${left} 个部件…` : parts.value.find((p) => p.on && p.state === 'error')?.error || '')
})
const note = (p) => ({ loading: '（加载中）', error: '（失败）' })[p.state] || (p.textures.some(Boolean) ? '' : '（没有贴图）')

const WORDS = {
  body: '身体', face: '脸', hair: '头发', eyebrow: '眉毛', eyes: '眼睛', weapon: '武器', mask: '面具', hat: '帽子', tail: '尾巴',
  wing: '翅膀', wings: '翅膀', glass: '眼镜', fx: '特效', screen: '屏幕', phone: '手机', shy: '脸红', bag: '包', hand: '手', leg: '腿',
}
// Ellen_Body_1 → 身体 1
function partLabel(name) {
  const words = name.replace(/([a-z])(\d)/gi, '$1_$2').split('_')
  const i = words.findIndex((w) => WORDS[w.toLowerCase()])
  return i < 0 ? name : words.slice(i).map((w) => WORDS[w.toLowerCase()] || w).join(' ')
}

let view = null // createStage 的结果，加上 controls 和 observer
let moved = false // 手动转过视角后，不再自动对准
let run = 0 // 换模型或关窗口后，丢掉还没加载完的旧结果

function open() {
  view = createStage()
  const { renderer, camera, draw } = view
  renderer.setPixelRatio(window.devicePixelRatio)
  view.controls = new OrbitControls(camera, renderer.domElement)
  view.controls.addEventListener('change', draw)
  view.controls.addEventListener('start', () => { moved = true })
  view.observer = new ResizeObserver(() => {
    const { clientWidth: w, clientHeight: h } = stage.value || {}
    if (!w || !h) return
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (moved) draw()
    else fit()
  })
  view.observer.observe(stage.value)
  stage.value.append(renderer.domElement)
}

function fit() {
  const center = view.fit()
  if (center) {
    view.controls.target.copy(center)
    view.controls.update()
  }
  view.draw()
}

async function loadPart(p) {
  const id = run
  p.state = 'loading'
  try {
    const object = await view.loadPart(models.value[current.value].name, p)
    if (id !== run) return
    object.visible = p.on
    view.root.add(object)
    p.state = 'done'
    if (moved) view.draw()
    else fit()
  } catch (e) {
    if (id !== run) return
    p.state = 'error'
    p.error = e.message
  }
}

function load() {
  run++
  moved = false
  view.clear()
  parts.value = models.value[current.value].parts.map((p) => ({ ...p, state: '', error: '' }))
  for (const p of parts.value) if (p.on) loadPart(p)
}

function toggle(p, on) {
  p.on = on
  if (on && (!p.state || p.state === 'error')) return loadPart(p)
  const object = view.root.getObjectByName(p.name)
  if (object) object.visible = on
  view.draw()
}

watch(current, load)
onMounted(async () => {
  message.value = '正在找模型…'
  try {
    open()
    const found = await api.get(`/api/assets/${props.assetId}/models`)
    if (!view) return
    models.value = found
    message.value = ''
    load()
  } catch (e) {
    message.value = e.message
  }
})
onUnmounted(() => {
  run++
  if (!view) return
  view.clear()
  view.observer?.disconnect()
  view.controls?.dispose()
  view.renderer.dispose()
  view.renderer.forceContextLoss() // 浏览器同时只能开十几个，用完马上还
  view = null
})
</script>

<style scoped>
.wrap { display: flex; gap: 10px; }
.stage { position: relative; flex: 1; min-width: 0; border-radius: 20px; overflow: hidden; background: #3a3c42; }
.stage :deep(canvas) { display: block; cursor: grab; }
.status { position: absolute; inset: auto 0 12px; text-align: center; font-size: 13px; pointer-events: none; }
.side { width: 190px; max-height: 100%; align-self: end; padding: 14px; border-radius: 20px; background: #fff; color: #111; display: flex; flex-direction: column; gap: 6px; overflow: auto; font-size: 13px; }
.name { font-weight: 600; word-break: break-all; }
.bad { color: #c62828; }
@media (max-width: 800px) {
  .wrap { flex-direction: column; }
  .side { width: auto; max-height: 30%; align-self: auto; }
}
</style>
