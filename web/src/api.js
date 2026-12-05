import { reactive, ref, watch } from 'vue'

async function request(method, url, body) {
  const opts = { method, headers: {} }
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const r = await fetch(url, opts)
  if (!r.ok) {
    let msg = `${r.status}`
    try {
      const j = await r.json()
      msg = j.detail || msg
    } catch {}
    throw new Error(msg)
  }
  const ct = r.headers.get('content-type') || ''
  if (ct.includes('html')) throw new Error('后端还是旧版本，重启后才能用') // 没有的接口会返回网页
  return ct.includes('json') ? r.json() : r
}

export const api = {
  get: (url, params) => {
    if (params) {
      const sp = new URLSearchParams()
      for (const [k, v] of Object.entries(params)) {
        if (v !== '' && v !== null && v !== undefined && v !== false) sp.set(k, v)
      }
      const qs = sp.toString()
      if (qs) url += '?' + qs
    }
    return request('GET', url)
  },
  post: (url, body = {}) => request('POST', url, body),
  put: (url, body) => request('PUT', url, body),
  patch: (url, body) => request('PATCH', url, body),
  del: (url) => request('DELETE', url),
}

export function formatSize(n) {
  if (n == null) return ''
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  if (n < 1024 ** 3) return (n / 1024 / 1024).toFixed(1) + ' MB'
  return (n / 1024 ** 3).toFixed(1) + ' GB'
}

export function formatDuration(sec) {
  if (sec == null) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

// 序列帧的导出格式，多选工具栏里选
export const SEQ_FORMATS = [
  { value: 'mp4', label: '序列帧导出视频' },
  { value: 'webp', label: '序列帧导出动图' },
  { value: 'png', label: '序列帧导出原图' },
]
const savedFormat = localStorage.getItem('zzz.seqFormat')
export const seqFormat = ref(SEQ_FORMATS.some((f) => f.value === savedFormat) ? savedFormat : 'mp4')
watch(seqFormat, (v) => localStorage.setItem('zzz.seqFormat', v))

export async function downloadZip(ids, merge) {
  const r = await fetch('/api/export/zip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids, seq: seqFormat.value, merge }),
  })
  if (!r.ok) {
    let msg = r.status
    try { msg = (await r.json()).detail } catch {}
    throw new Error(msg)
  }
  const failed = Number(r.headers.get('X-Export-Failed') || 0)
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'zzz_assets.zip'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
  return failed
}

// 图片种类，和后端 category.py 对应
export const IMAGE_CATEGORIES = [
  { value: 'ui', label: '普通图片', hint: '图标、立绘、界面、背景' },
  { value: 'seq', label: '序列帧', hint: '动画的每一帧拼在一张图上' },
  { value: 'model', label: '3D 贴图', hint: '角色、场景模型的颜色、法线、材质' },
  { value: 'fx', label: '特效', hint: '烟雾、遮罩、噪声' },
  { value: 'map', label: '地图', hint: '关卡小地图' },
  { value: 'atlas', label: '图集', hint: '很多小图或动画部件拼在一起' },
  { value: 'light', label: '光照和环境', hint: '光照贴图、高度图' },
  { value: 'other', label: '其他', hint: '色带、无名小图和认不出的' },
]

// 普通图片的小类；其他种类的小类名字由后端直接给出（category.py）
export const IMAGE_TOPICS = [
  { value: 'story', label: '剧情插图', hint: '按剧情代号分开' },
  { value: 'dialog', label: '对话背景', hint: '按地点分开' },
  { value: 'scene', label: '场景', hint: '加载图、各时段的街区和关卡' },
  { value: 'role', label: '角色', hint: '立绘、头像、意象影画、NPC' },
  { value: 'bubble', label: '气泡', hint: 'NPC 和任务头顶的标记' },
  { value: 'bangboo', label: '邦布' },
  { value: 'monster', label: '敌人' },
  { value: 'weapon', label: '音擎和驱动盘' },
  { value: 'collect', label: '名片、壁纸、收藏', hint: '还有勋章、表情、挂件、头像道具' },
  { value: 'interknot', label: '绳网' },
  { value: 'tutorial', label: '教程' },
  { value: 'misc', label: '其他界面', hint: '按钮、边框、文字等' },
]

// 这次打开页面后新画好的 3D 封面：模型名 → 画好的时间
export const modelThumbs = reactive({})

// 缩略图长期缓存，图片更新后大小会变，网址也跟着变
export const thumbUrl = (a) => `/api/assets/${a.id}/thumb${a.size ? `?v=${a.size}` : ''}`
// 列表里的横图铺得宽，用更清晰的缩略图；序列帧直接播放；手动改过格子后 frames 会变。f4 对应 frames.py 的 VERSION，一起改，免得浏览器一直用旧动图
export const cardUrl = (a) => (a.category === 'seq' ? `/api/assets/${a.id}/play?v=${a.size}_${a.frames}_f4`
  : a.width > 320 && a.width > a.height * 1.5 ? `/api/assets/${a.id}/wide?v=${a.size}` : thumbUrl(a))

export const num = (v) => (v || 0).toLocaleString('en-US')
export const fileUrl = (id) => `/api/assets/${id}/file`
export const topicLabel = (t) => IMAGE_TOPICS.find((x) => x.value === t)?.label || t

// 游戏里的文件名看不懂，有台词、角色和小类时用它们当名字
export function titleOf(a) {
  if (a.kind === 'audio') return a.note || a.text || a.title || a.name
  if (a.note || a.title) return a.note || a.title
  const model = a.model?.name || a.model
  if (model) return [a.speaker, model].filter(Boolean).join(' ')
  const sub = a.topic?.split('/')[1]
  if (a.speaker && sub && a.topic.startsWith('role/')) return `${a.speaker} ${sub}`
  return a.name.replace(/\.\w+$/, '')
}
