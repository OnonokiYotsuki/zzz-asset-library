<template>
  <n-modal :show="show" preset="card" title="看 3D" style="width: min(1100px, 96vw)" @update:show="(v) => emit('update:show', v)">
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
  </n-modal>
</template>

<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { NCheckbox, NModal, NSelect } from 'naive-ui'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'
import { api } from '../api'

const props = defineProps({ show: Boolean, assetId: Number })
const emit = defineEmits(['update:show'])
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

let view = null // { renderer, scene, camera, controls, root, observer }
let moved = false // 手动转过视角后，不再自动对准
const textures = new Map() // 贴图素材 id → 加载中的贴图
let run = 0 // 换模型或关窗口后，丢掉还没加载完的旧结果

function open() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(window.devicePixelRatio)
  const scene = new THREE.Scene()
  scene.add(new THREE.HemisphereLight(0xffffff, 0xb0b0c0, 2.6))
  const sun = new THREE.DirectionalLight(0xffffff, 0.8)
  sun.position.set(1, 2, 3)
  scene.add(sun)
  const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 1000)
  const controls = new OrbitControls(camera, renderer.domElement)
  const root = new THREE.Group()
  root.rotation.x = -Math.PI / 2 // 游戏模型是 Z 轴朝上
  scene.add(root)
  const draw = () => renderer.render(scene, camera)
  controls.addEventListener('change', draw)
  const resize = () => {
    const { clientWidth: w, clientHeight: h } = stage.value || {}
    if (!w || !h) return
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    draw()
  }
  controls.addEventListener('start', () => { moved = true })
  const observer = new ResizeObserver(resize)
  observer.observe(stage.value)
  stage.value.append(renderer.domElement)
  view = { renderer, camera, controls, root, observer, draw }
  resize()
}

function clear() {
  view.root.traverse((o) => {
    o.geometry?.dispose()
    o.material?.dispose()
  })
  for (const t of textures.values()) t.then((map) => map.dispose(), () => {})
  textures.clear()
  view.root.clear()
}

function close() {
  run++
  if (!view) return
  clear()
  view.observer.disconnect()
  view.controls.dispose()
  view.renderer.dispose()
  view.renderer.domElement.remove()
  view = null
}

function fit() {
  const box = new THREE.Box3()
  for (const o of view.root.children) if (o.visible) box.expandByObject(o)
  if (box.isEmpty()) return
  const center = box.getCenter(new THREE.Vector3())
  const { x, y, z } = box.getSize(new THREE.Vector3())
  const distance = (Math.max(y, Math.max(x, z) / view.camera.aspect) / 2 / Math.tan((view.camera.fov * Math.PI) / 360)) * 1.15 + z / 2
  view.controls.target.copy(center)
  view.camera.position.set(center.x, center.y, center.z + distance)
  view.camera.near = distance / 100
  view.camera.far = distance * 100
  view.camera.updateProjectionMatrix()
  view.controls.update()
}

function loadTexture(asset) {
  if (!textures.has(asset)) {
    textures.set(asset, new THREE.TextureLoader().loadAsync(`/api/assets/${asset}/file`).then((map) => {
      map.colorSpace = THREE.SRGBColorSpace
      map.wrapS = map.wrapT = THREE.RepeatWrapping
      map.anisotropy = 8
      return map
    }))
  }
  return textures.get(asset)
}

async function loadPart(p) {
  const id = run
  p.state = 'loading'
  try {
    const [text, ...maps] = await Promise.all([
      api.get(`/api/models/${encodeURIComponent(models.value[current.value].name)}/${encodeURIComponent(p.name)}`).then((r) => r.text()),
      ...p.textures.map((t) => t && loadTexture(t)),
    ])
    if (id !== run) return
    const object = new OBJLoader().parse(text)
    object.name = p.name
    if (p.matrix) object.applyMatrix4(new THREE.Matrix4().set(...p.matrix)) // 有的部件方向和别的不一样，转正
    // 一个部件可以分成几段，每段各用一张贴图
    object.children.forEach((o, i) => {
      const map = maps[Math.min(i, maps.length - 1)] || null
      o.material = new THREE.MeshLambertMaterial({ map, color: map ? 0xffffff : 0x9a9aa4, side: THREE.DoubleSide })
    })
    object.visible = p.on
    view.root.add(object)
    p.state = 'done'
    if (!moved) fit()
    view.draw()
  } catch (e) {
    if (id !== run) return
    p.state = 'error'
    p.error = e.message
  }
}

function load() {
  run++
  moved = false
  clear()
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

watch(current, () => view && load())
watch(() => props.show, async (show) => {
  if (!show) return close()
  models.value = []
  parts.value = []
  current.value = 0
  message.value = '正在找模型…'
  const id = ++run
  try {
    const found = await api.get(`/api/assets/${props.assetId}/models`)
    await nextTick()
    if (id !== run) return
    open()
    models.value = found
    message.value = ''
    load()
  } catch (e) {
    if (id === run) message.value = e.message
  }
}, { immediate: true })
onUnmounted(close)
</script>

<style scoped>
.wrap { display: flex; gap: 14px; height: min(70vh, 720px); }
.stage { position: relative; flex: 1; min-width: 0; border-radius: 8px; overflow: hidden; background: #3a3c42; }
.stage :deep(canvas) { display: block; cursor: grab; }
.status { position: absolute; inset: auto 0 12px; text-align: center; font-size: 13px; pointer-events: none; }
.side { width: 210px; display: flex; flex-direction: column; gap: 6px; overflow: auto; font-size: 13px; }
.name { font-weight: 600; word-break: break-all; }
.bad { color: #e88080; }
@media (max-width: 700px) {
  .wrap { flex-direction: column; height: 78vh; }
  .side { width: auto; max-height: 30%; }
}
</style>
