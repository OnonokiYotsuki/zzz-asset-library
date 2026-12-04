<template>
  <div class="wall">
    <div class="side">
      <cut :pts="(w, h) => [[-60, -60], [w - 4, -60], [w - 4 - h * 0.176, h + 60], [-60, h + 60]]" />
      <div>
        <h1>角色</h1>
        <div class="count">{{ shown.length }}</div>
        <template v-for="f in FILTERS" :key="f.key">
          <h2>{{ f.name }}</h2>
          <div class="opts"><button v-for="v in options[f.key]" :key="v" :aria-pressed="on[f.key] === v" @click="on[f.key] = on[f.key] === v ? '' : v">{{ v }}</button></div>
        </template>
      </div>
    </div>
    <div ref="box" class="people">
      <router-link v-for="r in shown" :key="r.id" class="man" :to="`/cast/${r.id}`">
        <img v-if="busts[r.id]" class="bust" :src="thumbUrl(busts[r.id])" alt="" />
        <img v-else-if="portraits[r.id]" :src="thumbUrl(portraits[r.id])" alt="" />
        <img v-else-if="r.icon" class="bust" :src="thumbUrl(r.icon)" alt="" />
        <span><i class="ellipsis">{{ r.name }}</i></span>
      </router-link>
      <div v-if="!roles.length && castReady" class="none">
        <p v-if="loadError">{{ loadError }}</p>
        <p v-else>素材库还是空的。先到 <router-link to="/settings">设置</router-link> 填好游戏路径和工具，再去 <router-link to="/unpack">解包</router-link>。</p>
      </div>
      <p v-else-if="roles.length && !shown.length" class="none">没有符合条件的角色</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onActivated, reactive, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { thumbUrl } from '../api'
import { busts, castReady, loadError, portraits, roles } from '../store'
import { Cut } from '../ui'

defineOptions({ name: 'Cast' })
const FILTERS = [{ key: 'element', name: '属性' }, { key: 'job', name: '特性' }, { key: 'rank', name: '级别' }]
const on = reactive({ element: '', job: '', rank: '' })
const options = computed(() => Object.fromEntries(FILTERS.map(({ key }) => [key, [...new Set(roles.value.map((r) => r[key]))].filter(Boolean)])))
const shown = computed(() => roles.value.filter((r) => FILTERS.every(({ key }) => !on[key] || r[key] === on[key])))

const box = ref(null)
let top = 0
onBeforeRouteLeave(() => { top = box.value.scrollTop })
onActivated(() => { box.value.scrollTop = top })
</script>

<style scoped>
.wall { display: grid; grid-template-columns: 300px minmax(0, 1fr); height: 100%; background: var(--hatch); }
.side { position: relative; padding: 62px 70px 24px 28px; }
.side > .cut { z-index: 1; right: -110px; width: calc(100% + 110px); }
.side > div { position: relative; z-index: 2; }
h1 { font-size: 34px; }
.count { font: 110px/.95 var(--num); }
h2 { margin: 18px 0 8px; font-size: 15px; }
.opts { display: flex; flex-wrap: wrap; gap: 6px; }
.opts button { height: 32px; padding: 0 13px; border-radius: 16px; background: rgb(0 0 0 / .1); font-weight: 800; }
.opts button:hover { background: rgb(0 0 0 / .2); }
.opts button[aria-pressed=true] { background: #111; color: var(--lime); }
.people { position: relative; display: grid; grid-template-columns: repeat(auto-fill, minmax(128px, 1fr)); gap: 14px 12px; align-content: start; overflow: hidden auto; padding: 26px 44px 110px 96px; }
.man { position: relative; height: 218px; overflow: hidden; border-radius: 16px; transform: skewX(-10deg); background: #efefef; color: #111; }
.man img { position: absolute; left: 50%; top: 4px; width: 212px; max-width: none; height: 400px; object-fit: contain; object-position: top; transform: translateX(-50%) skewX(10deg); transition: transform .16s; }
.man .bust { top: 0; width: 206px; height: 190px; object-fit: cover; }
.man span { position: absolute; inset: auto 0 0; padding: 9px 14px 8px; background: #111; color: #fff; font-size: 15px; font-weight: 900; }
.man i { display: block; font-style: normal; transform: skewX(10deg); }
.man:hover, .man:focus-visible { background: var(--lime); }
.man:hover span { background: #fff; color: #111; }
.man:hover img { transform: translateX(-50%) skewX(10deg) scale(1.05); }
.none { grid-column: 1 / -1; color: #fff; }
.none a { color: var(--lime); }
@media (max-width: 1000px) {
  .wall { grid-template: auto minmax(0, 1fr) / minmax(0, 1fr); }
  .side { padding: 14px 16px 12px 120px; background: var(--lime); }
  .side > .cut, .count, h1, h2 { display: none; }
  .side > div { display: flex; flex-wrap: wrap; gap: 6px 18px; }
  .people { padding: 20px 26px 110px; }
}
</style>
