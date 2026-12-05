// 几个页面共用的状态：选中的素材、正在看的素材、音频播放、角色和标签
import { h, ref, shallowReactive, shallowRef, watch } from 'vue'
import { createDiscreteApi } from 'naive-ui'
import { api, fileUrl } from './api'
import { theme } from './ui'

export const { message: msg } = createDiscreteApi(['message'], { configProviderProps: { themeOverrides: theme } })

export const merge = ref(localStorage.getItem('zzz.merge') !== '0')
watch(merge, (v) => localStorage.setItem('zzz.merge', v ? '1' : '0'))
export const sort = ref('folder')
// 语音只看一种语言，同一句的其他语言在每行后面切换；空字符串是全部语言都列出来
export const LANGS = [['chinese(prc)', '中', '中文'], ['english(en)', '英', '英语'], ['japanese(jp)', '日', '日语'], ['korean(kr)', '韩', '韩语']]
export const voiceLang = ref(localStorage.getItem('zzz.voiceLang') ?? LANGS[0][0])
watch(voiceLang, (v) => localStorage.setItem('zzz.voiceLang', v))

// ---- 角色和标签
export const roles = ref([])
export const portraits = ref({}) // 角色 → 全身立绘
export const busts = ref({}) // 角色 → 半身像
export const tags = ref([])
export const loadError = ref('')
export const castReady = ref(false) // 读过一次，空的就是真的空
export const roleOf = (id) => roles.value.find((r) => r.id === id)

export async function loadCast() {
  const pic = (topic, good) => api.get('/api/assets', { topic, merge: topic === 'role/全身立绘', limit: 500 }).then(({ items }) => {
    const out = {}
    for (const a of items) if (a.role && (good.test(a.name) || (topic === 'role/全身立绘' && !out[a.role]))) out[a.role] = a
    return out
  })
  try {
    // 新角色在前
    ;[roles.value, portraits.value, busts.value] = await Promise.all([
      api.get('/api/roles').then((r) => r.reverse()), pic('role/全身立绘', /^IconRole\d+\.png$/), pic('role/半身像', /^IconRoleSelect\d+\.png$/),
    ])
    loadError.value = ''
  } catch (e) {
    loadError.value = e.message
  }
  castReady.value = true
}
export async function loadTags() {
  try { tags.value = await api.get('/api/tags') } catch {}
}

// ---- 选中
export const picked = shallowReactive(new Map())
export const touched = ref(0) // 批量改过收藏或标签，列表要刷新

let last = null
export function pick(a, list, e) {
  const i = list?.indexOf(a) ?? -1, from = list && last ? list.findIndex((x) => x.id === last) : -1
  if (e?.shiftKey && i >= 0 && from >= 0) {
    for (const x of list.slice(Math.min(i, from), Math.max(i, from) + 1)) picked.set(x.id, x)
  } else if (picked.has(a.id)) picked.delete(a.id)
  else picked.set(a.id, a)
  last = a.id
}
function undoable(text, before) {
  const undo = () => { picked.clear(); for (const [k, v] of before) picked.set(k, v); note.destroy() }
  const note = msg.info(() => h('span', [text, h('button', { style: 'margin-left:14px;font-weight:800;text-decoration:underline', onClick: undo }, '撤销')]), { duration: 6000 })
}
export function pickMany(list) {
  const before = new Map(picked)
  for (const a of list) picked.set(a.id, a)
  if (picked.size > before.size) undoable(`选中了 ${picked.size - before.size} 个`, before)
}
export function clearPicked() {
  const before = new Map(picked)
  picked.clear()
  undoable(`清空了 ${before.size} 个`, before)
}

// ---- 收藏
export async function toggleFav(a) {
  try { a.favorite = (await api.patch(`/api/assets/${a.id}`, { favorite: !a.favorite })).favorite } catch (e) { msg.error(e.message) }
}

// ---- 大图：list 是它所在的列表，pager 用来翻到前后页
export const view = shallowRef(null)
export const openView = (a, list, pager) => { view.value = { list, i: list.indexOf(a), pager, from: pager?.before() || 0 } }

// ---- 音频播放
export const playing = ref(null)
export const decoding = ref(null)
const player = new Audio()
player.onended = () => { playing.value = null }
export function stopAudio() { player.pause(); playing.value = decoding.value = null }
export async function togglePlay(a) {
  if (playing.value === a.id || decoding.value === a.id) return stopAudio()
  stopAudio()
  decoding.value = a.id
  try {
    // 先请求一次，失败时能拿到原因
    const r = await fetch(fileUrl(a.id))
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status)
    const blob = await r.blob()
    if (decoding.value !== a.id) return // 等的时候取消了，或者点了别的
    URL.revokeObjectURL(player.src)
    player.src = URL.createObjectURL(blob)
    playing.value = a.id
    await player.play()
  } catch (e) {
    if (e.name === 'AbortError') return
    if (playing.value === a.id) playing.value = null
    msg.error('播放失败：' + e.message)
  } finally {
    if (decoding.value === a.id) decoding.value = null
  }
}
