// 序列帧：一段动画的每一帧按格子拼在一张大图里。格子大小没有记录，这里从画面里认出来。
// 原理：相邻两帧很像，所以把图平移正好一格时，和原图的差别会突然变小。
const SIZE = 1024 // 在缩小的图上识别就够准了
const RATIOS = [188 / 256, 1] // 游戏里最常见的格子高宽比

// 找出差别突然变小的平移距离，p 越小越明显；at 精确到小数
function dips(diff, max, min = 8) {
  const d = []
  for (let l = 4; l <= max; l++) d[l] = diff(l)
  const out = []
  for (let l = min; l <= max - 3; l++) {
    if (!(d[l] <= d[l - 1] && d[l] <= d[l + 1])) continue
    const r = Math.max(3, Math.round(l * 0.08))
    let a = 0, b = 0
    for (let k = 2; k <= r; k++) {
      a = Math.max(a, d[l - k] ?? 0)
      b = Math.max(b, d[l + k] ?? 0)
    }
    const p = d[l] / (Math.min(a, b || a) || Infinity)
    // 图上的谷底是 V 形
    const at = l + (d[l - 1] - d[l + 1]) / (2 * (Math.max(d[l - 1], d[l + 1]) - d[l]) || 1)
    if (p < 0.98) out.push({ l, at, p })
  }
  return out
}

// 差不多明显的里面取最小的：平移两格、三格时也会变小
function smallest(list, slack) {
  const best = Math.min(...list.map((x) => x.p))
  return list.find((x) => x.p <= best + slack)
}

// 用平移多格的结果把一格的大小算得更准
function refine(list, first) {
  let size = first.at
  for (let k = 2; ; k++) {
    const hit = list.find((x) => Math.abs(x.l - size * k) <= 1.5 && x.p < 0.85)
    if (!hit) return size
    size = hit.at / k
  }
}

// 离常见尺寸很近就取常见尺寸，免得每格差一点越偏越远
const snap = (x, list) => list.find((y) => Math.abs(x - y) <= y * 0.015) ?? x

// v 是缩小 s 倍后的灰度图（w × h），返回原图上的格子大小和帧数；认不出返回 null
export function findGrid({ v, w, h, s }) {
  const bg = v[w * h - 1]
  let used = h // 去掉底部没用到的空白
  const blankRow = (y) => { for (let x = 0; x < w; x++) if (Math.abs(v[y * w + x] - bg) > 0.02) return false; return true }
  while (used > 1 && blankRow(used - 1)) used--

  const xs = dips((l) => {
    let d = 0, n = 0
    for (let y = 0; y < used; y += 3) {
      for (let x = 0, p = y * w; x + l < w; x++, p++, n++) d += Math.abs(v[p] - v[p + l])
    }
    return d / n
  }, w * 0.52, Math.max(8, Math.round(w / 36))) // 再小的多半是画面里的网点
  const first = smallest(xs, 0.15)
  const tv = [256 / s, 188 / s] // 空洞电视的画面
  const isTv = used < h && w >= tv[0] * 2 && Math.abs(used - Math.max(1, Math.round(used / tv[1])) * tv[1]) <= 2
  const found = first && first.p <= (isTv ? 0.45 : 0.85)
  if (!found && !isTv) return null
  const cw = found ? snap(refine(xs, first), [16, 32, 64, 128, 256, 512, 1024].map((x) => x / s)) : tv[0]
  const cols = Math.floor((w + 1.5) / cw)

  // 一行的最后一帧和下一行的第一帧是连着的，比上下对比更准
  const off = Math.round((cols - 1) * cw)
  const width = Math.min(Math.round(cw), w - off)
  const ys = dips((l) => {
    let d = 0, n = 0
    for (let y = 0; y + l < used; y++) {
      for (let x = 0; x < width; x++, n++) d += Math.abs(v[y * w + x + off] - v[(y + l) * w + x])
    }
    return n ? d / n : 0
  }, used * 0.67)
  const usual = RATIOS.map((r) => r * cw).filter((x) => Math.abs(used - Math.max(1, Math.round(used / x)) * x) <= 2)
  const strong = smallest(ys, 0.12)
  let ch = usual.find((x) => ys.some((y) => Math.abs(y.l - x) <= 1.5 && y.p < 0.95))
  if (isTv && cw === tv[0] && !(strong?.p < 0.3)) ch = tv[1]
  if (!ch && strong?.p < 0.6) ch = refine(ys, strong)
  if (!ch) ch = usual[0] || (strong ? refine(ys, strong) : used)
  ch = snap(ch, RATIOS.map((r) => r * cw))
  const rows = Math.max(1, Math.floor((h + 1.5) / ch))

  // 末尾的空格子不算
  const blank = (i) => {
    const x0 = Math.round((i % cols + 0.05) * cw), y0 = Math.round((Math.floor(i / cols) + 0.05) * ch)
    for (let y = y0; y < Math.min(h, y0 + ch * 0.9); y++) {
      for (let x = x0; x < Math.min(w, x0 + cw * 0.9); x++) if (Math.abs(v[y * w + x] - bg) > 0.02) return false
    }
    return true
  }
  let count = cols * rows
  while (count > 1 && blank(count - 1)) count--
  const px = (x) => Math.round(x * s * 2) / 2
  return count > 1 ? { w: px(cw), h: px(ch), cols, count } : null
}

// 小游戏的图在名字里写了每帧大小和帧数，如 companion_80_idle_size_256_256_8f
export function gridFromName(name, W, H) {
  const m = /_size_(\d+)_(\d+)_(\d+)f(?:\.|$)/.exec(name)
  if (!m) return undefined
  const [fw, fh, count] = m.slice(1).map(Number)
  if (count < 2) return null
  // 图可能被整体缩小过，取放得下全部帧的最大格子
  for (let cols = 1; cols <= count; cols++) {
    const w = W / cols, h = (w * fh) / fw
    if (cols * Math.floor(H / h + 0.01) >= count) return { w, h, cols, count }
  }
  return undefined
}

export function detectFrames(img, name) {
  const W = img.naturalWidth, H = img.naturalHeight
  const named = gridFromName(name, W, H)
  if (named !== undefined) return named
  const s = Math.max(1, Math.ceil(Math.max(W, H) / SIZE))
  const w = Math.floor(W / s), h = Math.floor(H / s)
  const ctx = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d', { willReadFrequently: true })
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(img, 0, 0, w * s, h * s, 0, 0, w, h)
  const px = ctx.getImageData(0, 0, w, h).data
  const v = new Float32Array(w * h)
  for (let i = 0, p = 0; i < v.length; i++, p += 4) v[i] = (px[p + 3] * (px[p] + px[p + 1] + px[p + 2] + 255)) / 260100
  return findGrid({ v, w, h, s })
}
