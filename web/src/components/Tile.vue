<template>
  <figure class="tile" :class="{ on: picked.has(a.id), removed: a.removed }" :data-id="a.id">
    <button class="main" :aria-label="titleOf(a)" @click="go">
      <template v-if="a.kind === 'video'"><video-thumb :asset="a" /><span class="time"><ico i="play" :s="11" />{{ formatDuration(a.duration) }}</span></template>
      <model-thumb v-else-if="a.model" :asset="a" />
      <img v-else v-tone :src="cardUrl(a)" @error.once="$event.target.src = thumbUrl(a)" loading="lazy" draggable="false" alt="" :style="size" />
    </button>
    <button class="mark pick" :aria-pressed="picked.has(a.id)" title="选中（Shift 连选）" @click="pick(a, list, $event)"><ico i="check" :s="16" /></button>
    <button class="mark fav" :aria-pressed="!!a.favorite" title="收藏" @click="toggleFav(a)"><ico i="star" :s="16" /></button>
    <span v-if="a.sizes > 1" class="sizes" :title="a.model ? `${a.sizes} 张贴图` : `${a.sizes} 个版本`">{{ a.sizes }}</span>
    <figcaption :title="a.name"><i v-for="t in a.tags" :key="t.id" class="dot" :style="{ background: t.color }" :title="t.name"></i><b class="ellipsis">{{ titleOf(a) }}</b></figcaption>
  </figure>
</template>

<script setup>
import { computed } from 'vue'
import { cardUrl, formatDuration, thumbUrl, titleOf } from '../api'
import { pick, picked, toggleFav } from '../store'
import { Ico, vTone } from '../ui'
import ModelThumb from './ModelThumb.vue'
import VideoThumb from './VideoThumb.vue'

const props = defineProps({ a: Object, list: Array })
const emit = defineEmits(['open'])
// 小图标最多放大到 1.5 倍，免得发糊
const size = computed(() => (props.a.category === 'seq' ? null : { maxWidth: props.a.width * 1.5 + 'px', maxHeight: props.a.height * 1.5 + 'px' }))
function go(e) {
  if (e.ctrlKey || e.metaKey || e.shiftKey) pick(props.a, props.list, e)
  else emit('open', props.a)
}
</script>

<style scoped>
.tile { position: relative; flex: none; }
/* 行列定死成整格大小，竖长的图才会缩进格子里，不会按自己的比例撑高被裁掉 */
.main { position: relative; display: grid; grid-template: 100% / 100%; place-items: center; width: 100%; height: var(--h); overflow: hidden; border-radius: 14px; background: #d9d9d9; }
.main::after { content: ""; position: absolute; inset: 0; border-radius: inherit; transition: box-shadow .12s; }
.tile:hover .main::after { box-shadow: inset 0 0 0 3px #111; }
.tile.on .main::after { box-shadow: inset 0 0 0 5px var(--lime), inset 0 0 0 7px #111; }
.main :deep(img) { width: 100%; height: 100%; object-fit: contain; }
.main[data-tone=dark] { background: #2c2c2c; }
.main[data-tone=light] { background: #dcdcdc; }
.main[data-tone=full] { background: none; }
.removed { opacity: .45; }
.time { position: absolute; left: 8px; bottom: 8px; display: flex; align-items: center; gap: 5px; padding: 4px 9px; border-radius: 12px; background: #111; color: #fff; font: 13px/1.2 var(--num); }
.time .ico { color: var(--lime); }
.mark { position: absolute; top: 8px; display: grid; place-items: center; width: 32px; height: 32px; border-radius: 16px; background: #111; color: #fff; opacity: 0; }
.pick { left: 8px; }
.fav { right: 8px; }
.tile:hover .mark, .tile:focus-within .mark, .mark[aria-pressed=true] { opacity: 1; }
.mark:hover { background: #444; }
.pick[aria-pressed=true] { background: var(--lime); color: #111; }
.pick[aria-pressed=true] .ico { animation: pop .2s; }
.fav[aria-pressed=true] { color: var(--lime); }
.sizes { position: absolute; right: 8px; top: calc(var(--h) - 30px); min-width: 24px; padding: 3px 7px; border-radius: 12px; background: #111; color: #fff; font: 13px/1.2 var(--num); text-align: center; }
figcaption { display: flex; align-items: center; gap: 5px; height: 26px; padding: 3px 3px 0; font-size: 13px; }
@media (hover: none) { .mark { opacity: .75; } }
</style>
