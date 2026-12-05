import { h, onMounted, onUnmounted, ref } from 'vue'

// 颜色取自绝区零官网：荧光黄绿、纯黑、浅灰
export const theme = {
  common: {
    primaryColor: '#111111', primaryColorHover: '#444444', primaryColorPressed: '#000000', primaryColorSuppl: '#444444',
    borderRadius: '10px', fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif', fontWeightStrong: '800',
  },
  Button: { fontWeight: '700' },
  Checkbox: { checkMarkColor: '#d8fa00' },
  Card: { borderRadius: '20px', titleFontWeight: '900' },
}

const LINES = {
  search: 'M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13ZM15.5 15.5 21 21',
  x: 'M5 5l14 14M19 5 5 19', check: 'M4 12.5 9.5 18 20 6.5', left: 'M20 12H5M11 5l-7 7 7 7', right: 'M4 12h15M13 5l7 7-7 7',
  down: 'M12 3v12M6 10l6 6 6-6M4 21h16', image: 'M3 5h18v14H3ZM3 16l5-5 5 5 3-3 5 4', audio: 'M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4',
  video: 'M3 5h18v14H3ZM10 9l5 3-5 3Z', filter: 'M3 6h18M6.5 12h11M10 18h4', more: 'M5 12h.01M12 12h.01M19 12h.01',
  info: 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18ZM12 11v6M12 7.2h.01',
}
const SOLID = {
  star: 'M12 2.6l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.4l-5.9 3.3 1.3-6.6L2.5 9.5l6.6-.8Z', play: 'M7 4l13 8-13 8Z', pause: 'M6 4h4v16H6ZM14 4h4v16h-4Z',
}
export const Ico = ({ i, s = 18 }) => h('svg', { class: 'ico', viewBox: '0 0 24 24', width: s, height: s, 'aria-hidden': 'true' },
  h('path', SOLID[i]
    ? { d: SOLID[i], fill: 'currentColor' }
    : { d: LINES[i], fill: 'none', stroke: 'currentColor', 'stroke-width': i === 'more' ? 4 : 2.4, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }))
Ico.props = ['i', 's']

// 系统设了“减少动态效果”时直接到终点
export const move = (el, frames, duration) => el.animate(frames, {
  duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : duration, easing: 'cubic-bezier(.4, 0, .2, 1)', fill: 'forwards',
})
// 大图摆到列表里小图的位置上，要用的 transform
export function seat(plate, spot) {
  const b = plate.parentElement.getBoundingClientRect()
  const off = (v) => `calc(-50% + ${v}px)`
  return `translate(${off(spot.x - b.left - b.width / 2)}, ${off(spot.y - b.top - b.height / 2)}) scale(${spot.w / plate.offsetWidth})`
}

// 官网那种圆角斜切色块：给出顶点，按实际尺寸画
function roundPoly(pts, r) {
  return pts.map((p, i) => {
    const a = pts.at(i - 1), b = pts[(i + 1) % pts.length]
    const la = Math.hypot(a[0] - p[0], a[1] - p[1]), lb = Math.hypot(b[0] - p[0], b[1] - p[1])
    const k = Math.min(r, la / 2, lb / 2)
    const s = [p[0] + ((a[0] - p[0]) / la) * k, p[1] + ((a[1] - p[1]) / la) * k]
    const e = [p[0] + ((b[0] - p[0]) / lb) * k, p[1] + ((b[1] - p[1]) / lb) * k]
    return `${i ? 'L' : 'M'}${s}Q${p[0]} ${p[1]} ${e}`
  }).join('') + 'Z'
}
export const Cut = {
  props: { pts: Function, r: { type: Number, default: 40 } },
  setup(p) {
    const el = ref(), d = ref('')
    let observer
    onMounted(() => {
      observer = new ResizeObserver(() => {
        const b = el.value?.getBoundingClientRect()
        if (b?.width) d.value = roundPoly(p.pts(b.width, b.height), p.r)
      })
      observer.observe(el.value)
    })
    onUnmounted(() => observer.disconnect())
    return () => h('svg', { ref: el, class: 'cut', 'aria-hidden': 'true' }, h('path', { d: d.value, fill: '#d8fa00' }))
  },
}

// 透明图自动换衬底：浅色图垫深色，深色图垫浅色
function tone(img) {
  const c = document.createElement('canvas')
  c.width = c.height = 24
  const g = c.getContext('2d', { willReadFrequently: true })
  try {
    g.drawImage(img, 0, 0, 24, 24)
    const d = g.getImageData(0, 0, 24, 24).data
    let light = 0, sum = 0, clear = 0
    for (let i = 0; i < d.length; i += 4) {
      const al = d[i + 3] / 255
      if (al < 0.2) clear++
      light += al * (0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2])
      sum += al
    }
    img.parentElement.dataset.tone = clear < 12 ? 'full' : light / (sum || 1) > 150 ? 'dark' : 'light'
    img.parentElement.toggleAttribute('data-black', clear >= 12 && light / (sum || 1) < 30)
  } catch {}
}
export const vTone = {
  mounted(el) {
    if (el.complete && el.naturalWidth) tone(el)
    el.addEventListener('load', () => tone(el))
  },
}
