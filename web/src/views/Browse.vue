<template>
  <div class="browse" :class="{ flat: !who }">
    <section v-if="who" class="stage" :style="{ '--d': side }">
      <cut :pts="(w, h) => [[-60, -60], [w + 60, -60], [w + 60, h * 0.2], [w * 0.34, h * 0.74], [w + 60, h * 0.74], [w + 60, h + 60], [-60, h + 60], [-60, h * 0.72], [w * 0.62, h * 0.2], [-60, h * 0.2]]" :r="34" />
      <i :key="who.id" class="sweep" />
      <div :key="`n${who.id}`" class="who"><p>{{ [who.element, who.job, who.rank].filter(Boolean).join(' / ') }}</p><h1>{{ who.name }}</h1></div>
      <transition name="art"><img v-if="portraits[who.id]" :key="who.id" class="art" :src="fileUrl(portraits[who.id].id)" alt="" @load="$event.target.classList.add('in')" /></transition>
      <div class="near">
        <router-link class="btn" :to="`/cast/${near(-1).id}`" @click="side = -1"><ico i="left" :s="16" /> {{ near(-1).name }}</router-link>
        <router-link class="btn" :to="`/cast/${near(1).id}`" @click="side = 1">{{ near(1).name }} <ico i="right" :s="16" /></router-link>
      </div>
    </section>

    <section ref="box" class="shelves" @scroll.passive="onScroll">
      <div ref="panel" class="fade" :class="{ old: building }">
        <nav v-if="groups.length" class="groups" aria-label="分类">
          <router-link v-for="g in have(under(''))" :key="g.id" :to="link(g)" :aria-current="g === upper || null" :title="g.hint">{{ g.name }}</router-link>
          <router-link v-if="lost(under('')).length" class="missing" to="/unpack" :title="unpacked(under(''))">+{{ lost(under('')).length }} 类没解包</router-link>
        </nav>
        <nav v-if="kids.length" class="groups kids" aria-label="小类">
          <router-link :to="link(upper)" :aria-current="group === upper || null">全部</router-link>
          <router-link v-for="g in have(kids)" :key="g.id" :to="link(g)" :aria-current="g === group || null" :title="g.hint">{{ g.name }}</router-link>
          <router-link v-if="lost(kids).length" class="missing" to="/unpack" :title="unpacked(kids)">+{{ lost(kids).length }} 类没解包</router-link>
        </nav>
        <nav v-if="group?.secs.length" class="subs" aria-label="子分类">
          <div class="sec"><router-link :to="link(group)" :aria-current="!topic || null">全部</router-link></div>
          <div v-for="(s, i) in group.secs" :key="i" class="sec">
            <h3 v-if="s.name">{{ s.name }}</h3>
            <router-link v-if="s.all" :to="link(group, s.all.id)" :aria-current="topic === s.all.id || null">全部</router-link>
            <router-link v-for="t in s.subs" :key="t.id" :to="t.count ? link(group, t.id) : '/unpack'" :class="{ missing: !t.count }" :aria-current="topic === t.id || null" :title="t.count ? `${t.name}，${num(t.count)} 个` : MISSING">{{ t.label }}</router-link>
          </div>
        </nav>
      </div>

      <div v-if="group" class="body">
        <header class="bar" :class="{ stuck }">
          <h2 class="ellipsis">{{ heading }}</h2><b class="fade" :class="{ old: waiting }">{{ num(total) }}</b>
          <div>
            <button v-if="stuck" class="plain" @click="box.scrollTop = 0">选分类</button>
            <template v-if="order.length">
              <button class="plain" title="上一个子分类（←）" aria-label="上一个子分类" @click="turn(-1)"><ico i="left" :s="16" /></button>
              <button class="plain" title="下一个子分类（→）" aria-label="下一个子分类" @click="turn(1)"><ico i="right" :s="16" /></button>
            </template>
            <div v-if="group.q.kind === 'audio'" class="langs" role="group" aria-label="语音语言">
              <button v-for="[v, s, n] in LANGS" :key="v" class="plain" :aria-pressed="voiceLang === v" :title="`只看${n}语音`" @click="voiceLang = v">{{ s }}</button>
              <button class="plain" :aria-pressed="!voiceLang" title="各种语言都列出来" @click="voiceLang = ''">全部</button>
            </div>
            <button class="plain" :aria-pressed="!!route.query.fav" title="只看收藏" aria-label="只看收藏" @click="setQuery({ fav: route.query.fav ? undefined : 1 })"><ico i="star" :s="16" /></button>
            <button class="plain" title="搜索、排序、标签、版本和目录" aria-label="筛选" @click="filtering = true"><ico i="filter" :s="16" /><span class="wide">筛选</span></button>
            <button class="plain" :disabled="!total || pickingAll" @click="pickAll">全选</button>
          </div>
        </header>
        <div v-if="chips.length" class="chips">
          <button v-for="c in chips" :key="c.key" :title="`去掉“${c.label}”`" @click="setQuery({ [c.key]: undefined })">{{ c.label }} <ico i="x" :s="12" /></button>
        </div>

        <div class="fade" :class="{ old: waiting }">
          <div v-if="items[0]?.kind === 'audio'" class="lines"><voice-line v-for="a in items" :key="a.id" :a="a" :list="items" @open="open" /></div>
          <rows v-else :items="items" @open="open" />
        </div>
        <div v-if="!loading && !items.length" class="none">
          <p>{{ error || '没有符合条件的素材' }}</p>
          <button v-if="error" class="btn" @click="reload()">再试一次</button>
          <router-link v-else-if="chips.length && group.id !== 'all' && groups[0].id === 'all'" class="btn" :to="link(groups[0])">在全部{{ KIND_NAMES[group.q.kind] }}里找</router-link>
        </div>
        <div class="pages">
          <n-spin v-if="loading && !items.length" size="small" />
          <n-pagination v-else-if="pages > 1" :page="page" :page-count="pages" :theme-overrides="PAGER" show-quick-jumper @update:page="(n) => router.push(atPage(n))" />
        </div>
      </div>
      <div v-else-if="!building" class="none">
        <p v-if="error">{{ error }}</p>
        <p v-else>这里还没有素材。先去 <router-link to="/unpack">解包</router-link>。</p>
      </div>
    </section>

    <filter-panel v-if="group" v-model:show="filtering" :scope="{ ...group.q, topic: topic || group.q.topic, lang: group.q.kind === 'audio' ? voiceLang : '' }" :versions="versions" :heading="heading" @set="setQuery" />
  </div>
</template>

<script setup>
import { computed, inject, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { NPagination, NSpin } from 'naive-ui'
import { api, fileUrl, IMAGE_CATEGORIES, IMAGE_TOPICS, num } from '../api'
import { LANGS, merge, msg, openView, pickMany, portraits, roleOf, roles, sort, tags, touched, view, voiceLang } from '../store'
import { sections } from '../topics'
import { Cut, Ico } from '../ui'
import FilterPanel from '../components/FilterPanel.vue'
import Rows from '../components/Rows.vue'
import VoiceLine from '../components/VoiceLine.vue'

defineOptions({ name: 'Browse' })
const PAGE = 100
const PAGER = {
  itemSizeMedium: '36px', itemBorderRadius: '18px', itemPaddingMedium: '0 8px', itemBorder: '0', itemBorderActive: '0', itemBorderDisabled: '0', itemColorDisabled: 'transparent', buttonBorder: '0', buttonBorderHover: '0', buttonBorderPressed: '0',
  itemColorHover: '#d8d8d8', itemColorActive: '#111', itemColorActiveHover: '#111', itemTextColorActive: '#d8fa00', itemTextColorHover: '#111', itemTextColorPressed: '#111',
}
const MISSING = '还没解包，点一下去解包'
const KIND_NAMES = { image: '图片', audio: '音频', video: '视频' }
const route = useRoute()
const router = useRouter()

// ---- 分类
const groups = shallowRef([])
// 第一行是种类；有小类的种类（普通图片）选中后，第二行列出小类。没解包的合成一个按钮
const under = (parent) => groups.value.filter((g) => (g.parent || '') === parent)
const have = (list) => list.filter((g) => !g.missing)
const lost = (list) => list.filter((g) => g.missing)
const unpacked = (list) => `${lost(list).map((g) => g.name).join('、')}还没解包，点一下去解包`
const upper = computed(() => (group.value?.parent ? groups.value.find((g) => g.id === group.value.parent) : group.value))
const kids = computed(() => (upper.value?.kids ? under(upper.value.id) : []))
const group = shallowRef(null)
const topic = ref('')
const versions = ref([])
const building = ref(false)
const role = ref('')
const who = computed(() => roleOf(role.value))
const near = (d) => roles.value[(roles.value.indexOf(who.value) + d + roles.value.length) % roles.value.length]
const side = ref(1) // 新角色从哪边进来
// 前后两个角色的立绘先加载好，切过去不用等
watch([who, portraits], () => {
  for (const d of who.value ? [1, -1] : []) if (portraits.value[near(d).id]) new Image().src = fileUrl(portraits.value[near(d).id].id)
})
const link = (g, t) => ({
  name: role.value ? 'role' : 'kind',
  params: { ...(role.value ? { role: role.value } : { kind: g.q.kind }), group: g.id, topic: t || '' },
  query: { ...route.query, folder: undefined, page: undefined },
})
const order = computed(() => (group.value?.secs.length ? ['', ...group.value.secs.flatMap((s) => s.subs.filter((t) => t.count).map((t) => t.id))] : []))
const turn = (d) => router.push(link(group.value, order.value[(Math.max(0, order.value.indexOf(topic.value)) + d + order.value.length) % order.value.length]))
const heading = computed(() => {
  const all = (group.value?.secs || []).flatMap((s) => [...(s.all ? [s.all] : []), ...s.subs])
  return all.find((t) => t.id === topic.value)?.name || group.value?.name
})

async function build(kind, id) {
  const stats = (k) => api.get('/api/stats', { kind: k, merge: merge.value, role: id, lang: k === 'audio' && voiceLang.value })
  const some = (counts) => Object.entries(counts || {}).filter(([, n]) => n > 0)
  const make = (s, k, c, name, hint) => ({ id: c, name, hint, q: { kind: k, category: c, role: id }, secs: sections(some(s.topics[c])) })
  // 没解包的小类排在后面，数量是 0；整类都没有的只留一个灰色按钮
  const missing = (s, c) => (s.missing || []).filter((u) => u.startsWith(c + '/')).map((u) => [u.slice(c.length + 1), 0])
  const textures = (s) => IMAGE_CATEGORIES.slice(1).map((c) => {
    if (!s.categories[c.value]) return missing(s, c.value).length && { id: c.value, name: c.label, missing: true }
    const g = make(s, 'image', c.value, c.label, c.hint)
    return { ...g, secs: sections([...some(s.topics[c.value]), ...missing(s, c.value)]) }
  }).filter(Boolean)
  const added = (s) => s.versions.filter((v) => v.version !== s.baseline)
  if (id) {
    const [im, au] = await Promise.all([stats('image'), stats('audio')])
    const pics = im.categories.ui ? [make(im, 'image', 'ui', '立绘和头像')] : []
    return { versions: added(im), groups: [...pics, ...Object.keys(au.categories).map((c) => make(au, 'audio', c, c)), ...textures(im)] }
  }
  const s = await stats(kind)
  let out
  if (kind === 'image') {
    // 普通图片先选种类，再在第二行选小类
    const ui = some(s.topics.ui)
    const kids = IMAGE_TOPICS.map((t) => {
      const mine = ui.filter(([x]) => x.split('/')[0] === t.value)
      if (!mine.length) return s.missing?.includes(`ui/${t.value}`) && { id: t.value, name: t.label, parent: 'ui', missing: true }
      return { id: t.value, name: t.label, hint: t.hint, parent: 'ui', q: { kind, category: 'ui', topic: t.value }, secs: sections(mine) }
    }).filter(Boolean)
    const { label, hint } = IMAGE_CATEGORIES[0]
    out = kids.some((g) => !g.missing) ? [{ id: 'ui', name: label, hint, kids: true, q: { kind, category: 'ui' }, secs: [] }, ...kids]
      : kids.length ? [{ id: 'ui', name: label, missing: true }] : []
    out.push(...textures(s))
    if (out.every((g) => g.missing)) out = []
  } else {
    out = Object.keys(s.categories).map((c) => make(s, kind, c, c))
  }
  if (out.length) out.unshift({ id: 'all', name: '全部', q: { kind }, secs: [] })
  return { versions: added(s), groups: out }
}

// ---- 看什么由网址决定，所以能后退、能刷新
let active = false
let built = '' // 分类是按什么算出来的
let shown = '' // 列表里是哪些条件的结果
let shownPage = 0
let pending // 正在加载的那一页
let ticket = 0
function clear() { groups.value = []; group.value = null; items.value = []; total.value = 0 }
async function apply(back) {
  const { kind = '', role: id = '', group: g, topic: t = '' } = route.params
  if (!active || (!kind && !id)) return
  const mine = ++ticket
  const key = [kind, id, merge.value, voiceLang.value].join()
  if (built !== key) {
    const same = built.startsWith([kind, id, ''].join())
    building.value = true
    // 换角色或换标签页时先留着原来的，免得闪一下空白；从别的页面过来就不留
    if (!same && (back || !role.value !== !id)) clear()
    role.value = id
    error.value = ''
    built = shown = ''
    try {
      const r = await build(kind, id)
      if (mine !== ticket) return
      groups.value = r.groups
      versions.value = r.versions
      built = key
    } catch (e) {
      if (mine !== ticket) return
      if (!same) clear()
      error.value = '加载失败：' + e.message
    }
    building.value = false
  }
  // 没指定时先看第一个具体的分类，不看“全部”
  group.value = groups.value.find((x) => x.id === g && !x.missing) || groups.value.find((x) => x.id !== 'all' && !x.missing && !x.kids) || null
  topic.value = group.value?.id === g ? t : ''
  if (!group.value) return
  const now = JSON.stringify([query(), sort.value])
  if (now === shown && page.value === shownPage) return pending
  shown = now
  shownPage = page.value
  pending = reload()
  await pending
}
function query() {
  const { q, folder, tag, fav, new: added, updated, removed } = route.query
  return {
    ...group.value.q, ...(topic.value && { topic: topic.value }),
    q, folder, tag, fav, new_in: added, updated_in: updated, removed, merge: group.value.q.kind === 'image' && merge.value,
    lang: group.value.q.kind === 'audio' && voiceLang.value,
  }
}
const setQuery = (change) => router.push({ query: { ...route.query, page: undefined, ...change } })
const chips = computed(() => {
  const q = route.query
  return [
    ['q', q.q && `“${q.q}”`], ['fav', q.fav && '收藏'], ['tag', q.tag && `标签：${tags.value.find((t) => t.id === Number(q.tag))?.name || ''}`],
    ['new', q.new && `${q.new} 新增`], ['updated', q.updated && `${q.updated} 有改动`], ['removed', q.removed && '已移除的'], ['folder', q.folder],
  ].filter((c) => c[1]).map(([key, label]) => ({ key, label }))
})
// 换了排序或合并方式，从第一页看起
watch([merge, sort, voiceLang], () => { if (active && route.query.page) router.replace(atPage(1)) })
watch(() => [route.fullPath, merge.value, sort.value, voiceLang.value], () => apply())

// ---- 列表
const items = ref([])
const total = ref(0)
const loading = ref(false)
const waiting = computed(() => building.value || loading.value)
const error = ref('')
const pickingAll = ref(false)
const page = computed(() => Math.max(1, Math.floor(Number(route.query.page)) || 1))
const pages = computed(() => Math.ceil(total.value / PAGE))
const atPage = (n) => ({ query: { ...route.query, page: n > 1 ? n : undefined } })
const load = () => api.get('/api/assets', { ...query(), sort: sort.value, offset: (page.value - 1) * PAGE, limit: PAGE })
let token = 0
// 从列表开头看起；往下翻过之后，分类留在上面不露出来
const toStart = () => nextTick(() => { if (box.value) box.value.scrollTop = Math.min(box.value.scrollTop, panel.value.offsetHeight) })
async function reload() {
  const mine = ++token
  error.value = ''
  loading.value = true
  // 新的到了再换掉旧的，免得闪一下空白
  try {
    const r = await load()
    if (mine !== token) return
    items.value = r.items
    total.value = r.total
    toStart()
    if (page.value > Math.max(1, pages.value)) router.replace(atPage(pages.value)) // 条数变少了，这一页已经没有了
  } catch (e) {
    if (mine !== token) return
    items.value = []
    total.value = 0
    error.value = '加载失败：' + e.message
  } finally {
    if (mine === token) loading.value = false
  }
}
async function pickAll() {
  pickingAll.value = true
  try {
    const known = new Map(items.value.map((a) => [a.id, a]))
    const { kind, category } = group.value.q
    const ids = await api.get('/api/assets/ids', query())
    // 其他页的先记个编号
    pickMany(ids.map((id) => known.get(id) || { id, kind, category, name: String(id) }))
  } catch (e) {
    msg.error(e.message)
  } finally {
    pickingAll.value = false
  }
}
// 灯箱看到头时接着翻页
const open = (a) => openView(a, items.value, {
  before: () => (page.value - 1) * PAGE,
  can: (d) => page.value + d >= 1 && page.value + d <= pages.value,
  async turn(d) {
    await router.replace(atPage(page.value + d))
    await apply()
    return items.value
  },
})

// 批量改过收藏或标签：只更新这一页的条目，不打乱滚动位置
watch(touched, async () => {
  if (!group.value) return
  const mine = token
  const r = await load().catch(() => null)
  if (!r || mine !== token) return
  const fresh = new Map(r.items.map((x) => [x.id, x]))
  for (const a of items.value) {
    const b = fresh.get(a.id)
    if (b) Object.assign(a, { tags: b.tags, favorite: b.favorite })
  }
})

// ---- 滚动
const box = ref(null)
const panel = ref(null)
const stuck = ref(false)
const filtering = ref(false)
function onScroll() { stuck.value = box.value.scrollTop > 0 && box.value.scrollTop >= panel.value.offsetHeight }

// 切到其他页面再回来时，保留滚动位置
let top = 0
onBeforeRouteLeave(() => { top = box.value?.scrollTop || 0 })
onActivated(async () => {
  active = true
  const before = shown, at = shownPage
  await apply(true)
  if (before && shown === before && shownPage === at && box.value) box.value.scrollTop = top
})
onDeactivated(() => { active = false; filtering.value = false })

function onKey(e) {
  if (!active || view.value || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return
  if (document.querySelector('[aria-modal=true]') || e.target.closest?.('input, textarea, [contenteditable], [role=dialog], [role=menu]')) return
  const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
  if (d && order.value.length && !building.value) { e.preventDefault(); turn(d) }
}
onMounted(() => addEventListener('keydown', onKey))
const offJob = inject('onJobFinished')((j) => {
  if (j.kind === 'unpack' || j.kind === 'tools') { built = ''; apply() }
})
onUnmounted(() => { removeEventListener('keydown', onKey); offJob() })
</script>

<style scoped>
.browse { display: grid; grid-template: minmax(0, 1fr) / minmax(330px, 33%) minmax(0, 1fr); height: 100%; }
.browse.flat { grid-template-columns: minmax(0, 1fr); }
.stage { position: relative; overflow: hidden; background: var(--hatch); }
.art { position: absolute; left: -4%; top: 118px; width: 108%; max-width: none; height: calc(100% - 100px); object-fit: contain; object-position: center bottom; }
/* 换角色：黄绿斜块扫过，立绘滑进来，名字跟上 */
.art:not(.in) { opacity: 0; }
.in { animation: slide .3s cubic-bezier(.2, .8, .2, 1) both; }
.art-leave-active { animation: leave .14s ease-in both; }
.sweep { position: absolute; inset: -5% 20%; z-index: 1; opacity: 0; background: var(--lime); pointer-events: none; animation: sweep .38s cubic-bezier(.4, .1, .3, 1); }
.who { animation: slide .26s .08s cubic-bezier(.2, .8, .2, 1) both; }
@keyframes slide { from { opacity: 0; translate: calc(var(--d) * 70px) 0; } }
@keyframes leave { to { opacity: 0; translate: calc(var(--d) * -70px) 0; } }
@keyframes sweep {
  from { opacity: 1; transform: translateX(calc(var(--d) * 190%)) skewX(-17deg); }
  to { opacity: 1; transform: translateX(calc(var(--d) * -190%)) skewX(-17deg); }
}
.who { position: absolute; left: 28px; top: 60px; right: 20px; z-index: 2; }
.who h1 { font-size: 46px; }
.who p { font-size: 16px; font-weight: 900; }
.near { position: absolute; inset: auto 24px 22px; z-index: 2; display: flex; justify-content: space-between; }

.shelves { position: relative; overflow-y: auto; overflow-anchor: none; }
/* 分类全部排开，不横向滚动 */
.groups { display: flex; flex-wrap: wrap; gap: 4px; padding: 14px 30px; background: var(--lime); }
.flat .groups { padding-left: 130px; }
.groups a, .subs a { flex: none; color: inherit; text-align: center; text-decoration: none; white-space: nowrap; }
.groups a { height: 36px; padding: 0 15px; border-radius: 18px; font-size: 15px; font-weight: 900; line-height: 36px; }
.groups a:hover { background: rgb(0 0 0 / .12); }
.groups a[aria-current] { background: #111; color: #fff; }
.groups .missing { color: rgb(0 0 0 / .38); }
.kids { gap: 3px; margin-top: -8px; padding-top: 0; }
.kids a { height: 30px; padding: 0 12px; border-radius: 15px; font-size: 14px; font-weight: 800; line-height: 30px; }
.kids a[aria-current] { color: var(--lime); }
.subs .missing { color: #a5a5a5; }
.subs { display: flex; flex-wrap: wrap; gap: 8px 26px; padding: 14px 30px; background: #fff; }
.sec { display: flex; flex-wrap: wrap; align-items: center; gap: 3px; }
.sec h3 { margin-right: 5px; font-size: 14px; color: var(--text-dim); white-space: nowrap; }
.subs a { min-width: 32px; height: 30px; padding: 0 11px; border-radius: 15px; font-weight: 800; line-height: 30px; }
.subs a:hover { background: #e3e3e3; }
.subs a[aria-current] { background: #111; color: var(--lime); }

.body { position: relative; min-height: 100%; padding: 0 30px 110px; }
.bar { position: sticky; top: -1px; z-index: 12; display: flex; align-items: center; gap: 12px; height: 62px; margin: 0 -30px 6px; padding: 0 30px; background: var(--paper); }
.bar.stuck { box-shadow: 0 3px 0 #111; }
.flat .bar.stuck { padding-left: 130px; }
.bar h2 { font-size: 24px; line-height: 1.3; }
.bar > b { font: 24px/1 var(--num); color: #6b6b6b; }
.bar > div { flex: none; display: flex; gap: 7px; margin-left: auto; }
.langs { display: flex; gap: 2px; margin-right: 6px; padding: 3px; border-radius: 21px; background: #e6e6e6; }
.langs .plain { min-width: 36px; height: 30px; padding: 0 9px; justify-content: center; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.chips button { display: flex; align-items: center; gap: 7px; min-height: 30px; padding: 2px 12px; border-radius: 15px; background: #111; color: var(--lime); font-weight: 700; text-align: left; overflow-wrap: anywhere; }
.chips button:hover { background: #444; }
.lines { padding: 8px; border-radius: 20px; background: #fff; }
.none .btn { margin-top: 16px; font-size: 14px; text-decoration: none; }
.fade { transition: opacity .16s; }
.old { opacity: .4; pointer-events: none; }
.pages { display: grid; place-items: center; min-height: 50px; padding-top: 18px; font-weight: 800; }
.pages .n-pagination { flex-wrap: wrap; justify-content: center; gap: 4px 0; }
@media (max-width: 1000px) {
  .browse { grid-template: 210px minmax(0, 1fr) / minmax(0, 1fr); }
  .browse.flat { grid-template-rows: minmax(0, 1fr); }
  .stage { background: var(--lime); }
  .stage > .cut { display: none; }
  .art { left: 40%; top: 0; width: 60%; height: 420px; }
  .who { left: 124px; top: 22px; }
  .near { right: auto; gap: 10px; }
  .groups, .subs { padding: 10px 16px; }
  .flat .groups { padding-left: 116px; }
  .groups a { height: 32px; padding: 0 11px; font-size: 14px; line-height: 32px; }
  .kids { padding-top: 0; }
  .kids a { height: 28px; padding: 0 9px; font-size: 13px; line-height: 28px; }
  .subs { gap: 6px 18px; }
  .subs a { min-width: 28px; height: 28px; padding: 0 8px; line-height: 28px; }
  .body { padding-inline: 16px; }
  .bar { gap: 8px; margin-inline: -16px; padding-inline: 16px; }
  .flat .bar.stuck { padding-left: 110px; }
  .bar .wide { display: none; }
  .bar .plain { padding: 0 11px; }
}
</style>
