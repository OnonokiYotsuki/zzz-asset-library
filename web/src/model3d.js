// 画 3D 模型的公用部分：详情里的查看器和列表封面都用它
import * as THREE from 'three'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'
import { api } from './api'

export function createStage() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  const scene = new THREE.Scene()
  scene.add(new THREE.HemisphereLight(0xffffff, 0xb0b0c0, 2.6))
  const sun = new THREE.DirectionalLight(0xffffff, 0.8)
  sun.position.set(1, 2, 3)
  scene.add(sun)
  const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 1000)
  const root = new THREE.Group()
  root.rotation.x = -Math.PI / 2 // 游戏模型是 Z 轴朝上
  scene.add(root)
  const textures = new Map() // 贴图素材 id → 加载中的贴图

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

  return {
    renderer,
    camera,
    root,
    draw: () => renderer.render(scene, camera),

    async loadPart(model, part) {
      const [text, ...maps] = await Promise.all([
        api.get(`/api/models/${encodeURIComponent(model)}/${encodeURIComponent(part.name)}`).then((r) => r.text()),
        ...part.textures.map((t) => t && loadTexture(t)),
      ])
      const object = new OBJLoader().parse(text)
      object.name = part.name
      if (part.matrix) object.applyMatrix4(new THREE.Matrix4().set(...part.matrix)) // 有的部件方向和别的不一样，转正
      // 一个部件可以分成几段，每段各用一张贴图
      object.children.forEach((o, i) => {
        const map = maps[Math.min(i, maps.length - 1)] || null
        o.material = new THREE.MeshLambertMaterial({ map, color: map ? 0xffffff : 0x9a9aa4, side: THREE.DoubleSide })
      })
      return object
    },

    // 让镜头正好装下模型，返回模型中心
    fit(margin = 1.15) {
      scene.updateMatrixWorld()
      const box = new THREE.Box3()
      for (const o of root.children) if (o.visible) box.expandByObject(o)
      if (box.isEmpty()) return null
      const center = box.getCenter(new THREE.Vector3())
      const { x, y, z } = box.getSize(new THREE.Vector3())
      const distance = (Math.max(y, Math.max(x, z) / camera.aspect) / 2 / Math.tan((camera.fov * Math.PI) / 360)) * margin + z / 2
      camera.position.set(center.x, center.y, center.z + distance)
      camera.lookAt(center)
      camera.near = distance / 100
      camera.far = distance * 100
      camera.updateProjectionMatrix()
      return center
    },

    clear() {
      root.traverse((o) => {
        o.geometry?.dispose()
        o.material?.dispose()
      })
      for (const t of textures.values()) t.then((map) => map.dispose(), () => {})
      textures.clear()
      root.clear()
    },
  }
}

// ---- 列表封面：一个一个画，画好存到后端，以后直接用
let stage
const waiting = []
let running = false

async function renderThumb(asset) {
  const [model] = await api.get(`/api/assets/${asset}/models`)
  if (!stage) {
    stage = createStage()
    stage.renderer.setSize(480, 480)
  }
  try {
    const parts = await Promise.all(model.parts.filter((p) => p.on).map((p) => stage.loadPart(model.name, p)))
    stage.root.add(...parts)
    stage.fit(1.04)
    stage.draw()
    const blob = await new Promise((resolve) => stage.renderer.domElement.toBlob(resolve))
    const r = await fetch(`/api/models/${encodeURIComponent(model.name)}/thumb`, {
      method: 'PUT', headers: { 'Content-Type': 'image/png' }, body: blob,
    })
    if (!r.ok) throw new Error(r.status)
  } finally {
    stage.clear()
  }
}

// el()：等着封面的格子，不需要了就返回空
export function makeThumb(asset, el) {
  return new Promise((resolve, reject) => {
    waiting.push({ asset, el, resolve, reject })
    if (!running) run()
  })
}

async function run() {
  running = true
  while (waiting.length) {
    // 每次挑最靠上的先画
    const tops = waiting.map((w) => w.el()?.getBoundingClientRect().top ?? -Infinity)
    const [w] = waiting.splice(tops.indexOf(Math.min(...tops)), 1)
    try {
      w.resolve(!!w.el() && (await renderThumb(w.asset).then(() => true)))
    } catch (e) {
      w.reject(e)
    }
  }
  running = false
}
