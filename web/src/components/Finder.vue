<template>
  <div v-if="show" class="veil" @mousedown.self="close">
    <div class="pal" role="dialog" aria-modal="true" aria-label="查找">
      <label>
        <ico i="search" :s="24" />
        <input
          ref="ask" v-model="q" placeholder="艾莲" aria-label="查找" spellcheck="false"
          @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)" @keydown.enter="!$event.isComposing && flat[sel]?.run()" @keydown.esc.stop="close"
        />
        <kbd>Esc</kbd>
      </label>
      <div ref="box" class="hits">
        <template v-for="g in shown" :key="g.name">
          <h3>{{ g.name }}</h3>
          <button v-for="h in g.rows" :key="h.key" class="hit" :aria-selected="flat[sel] === h" @mousemove="sel = flat.indexOf(h)" @click="h.run">
            <i><img v-if="h.img" :src="h.img" alt="" /><video-thumb v-else-if="h.video" :asset="h.video" /><ico v-else :i="h.ico" /></i><span class="ellipsis">{{ h.text }}</span><small>{{ h.note }}</small>
          </button>
        </template>
        <p v-if="!flat.length" class="none">{{ busy ? '正在找…' : '没有找到' }}</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, formatDuration, num, thumbUrl, titleOf } from '../api'
import { openView, roles, togglePlay } from '../store'
import { Ico } from '../ui'
import VideoThumb from './VideoThumb.vue'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show'])
const router = useRouter()
const KINDS = [['image', '图片', 6], ['audio', '音频', 4], ['video', '视频', 4]]
const q = ref('')
const sel = ref(0)
const ask = ref(null)
const box = ref(null)
const found = ref([])
const busy = ref(false)
const close = () => emit('update:show', false)
const goto = (to) => { close(); router.push(to) }

const cast = computed(() => {
  const s = q.value.trim().toLowerCase()
  return roles.value.filter((r) => !s || r.name.toLowerCase().includes(s) || r.codes.toLowerCase().includes(s)).slice(0, 5).map((r) => ({
    key: 'r' + r.id, text: r.name, note: [r.element, r.job].filter(Boolean).join(' / '), img: r.icon && thumbUrl(r.icon), ico: 'image', run: () => goto(`/cast/${r.id}`),
  }))
})
const shown = computed(() => [{ name: '角色', rows: cast.value }, ...found.value].filter((g) => g.rows.length))
const flat = computed(() => shown.value.flatMap((g) => g.rows))
function move(d) {
  sel.value = Math.max(0, Math.min(sel.value + d, flat.value.length - 1))
  nextTick(() => box.value?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }))
}

let back = null // 关掉后把焦点还回去
watch(() => props.show, (v) => {
  if (!v) return back?.focus?.({ preventScroll: true })
  back = document.activeElement
  q.value = ''
  sel.value = 0
  found.value = []
  nextTick(() => ask.value.focus())
})

let timer, ticket = 0
watch(q, () => {
  const mine = ++ticket, text = q.value.trim()
  clearTimeout(timer)
  sel.value = 0
  busy.value = !!text
  if (!text) { found.value = []; return }
  timer = setTimeout(async () => {
    const all = await Promise.all(KINDS.map(([kind, , limit]) => api.get('/api/assets', { kind, q: text, merge: kind === 'image', limit }).catch(() => ({ items: [], total: 0 }))))
    if (mine !== ticket) return
    busy.value = false
    found.value = all.map((d, i) => {
      const [kind, name] = KINDS[i]
      const rows = d.items.map((a) => ({
        key: a.id, text: titleOf(a), note: kind === 'audio' ? a.speaker : kind === 'video' ? formatDuration(a.duration) : `${a.width}×${a.height}`,
        img: kind === 'image' && thumbUrl(a), video: kind === 'video' && a, ico: kind,
        run: () => { if (kind === 'audio') togglePlay(a); else { close(); openView(a, d.items) } },
      }))
      if (d.total > rows.length) rows.push({ key: kind, text: `看全部 ${num(d.total)} 个`, ico: 'right', run: () => goto({ path: `/${kind}/all`, query: { q: text } }) })
      return { name, rows }
    })
  }, 220)
})
</script>

<style scoped>
.veil { position: fixed; inset: 0; z-index: 70; display: grid; justify-items: center; align-items: start; padding: 9vh 16px 16px; background: rgb(0 0 0 / .72); }
.pal { display: flex; flex-direction: column; width: min(760px, 100%); max-height: 80vh; overflow: hidden; border-radius: 28px; background: #fff; }
label { flex: none; display: flex; align-items: center; gap: 12px; padding: 16px 22px; background: var(--lime); }
input { flex: 1; border: 0; outline: none; box-shadow: none; background: none; color: inherit; font: inherit; font-size: 22px; font-weight: 800; }
input::placeholder { color: #111; opacity: .5; }
.hits { overflow-y: auto; padding: 8px 14px 16px; }
h3 { margin: 14px 8px 6px; font-size: 14px; }
.hit { display: flex; align-items: center; gap: 12px; width: 100%; padding: 6px 10px; border-radius: 14px; text-align: left; }
.hit[aria-selected=true] { background: #111; color: #fff; }
.hit i { flex: none; display: grid; place-items: center; width: 46px; height: 46px; overflow: hidden; border-radius: 10px; background: #ddd; color: #111; }
.hit img { width: 100%; height: 100%; object-fit: contain; }
.hit span { flex: 1; font-weight: 700; }
.hit small { flex: none; opacity: .65; }
.none { padding: 40px; }
</style>
