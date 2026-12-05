<template>
  <div class="line" :class="{ on: picked.has(a.id), playing: mine(playing), removed: a.removed }" :data-id="a.id">
    <button class="play" :aria-label="playing === a.id ? '暂停' : '播放'" @click="togglePlay(a)">
      <n-spin v-if="decoding === a.id" :size="14" stroke="#d8fa00" />
      <ico v-else :i="playing === a.id ? 'pause' : 'play'" :s="16" />
    </button>
    <button class="text" :title="[a.text, a.title || a.name].filter(Boolean).join('\n')" @click="go"><b v-if="a.speaker">{{ a.speaker }}</b><span class="ellipsis">{{ titleOf(a) }}</span></button>
    <span v-if="others.length > 1" class="langs">
      <button v-for="[l, id] in others" :key="l" :class="{ cur: id === a.id, on: playing === id || decoding === id }" :title="`听${LANG_NAME[l]?.[1] || l}`" @click="togglePlay({ id })">{{ LANG_NAME[l]?.[0] || l }}</button>
    </span>
    <i v-for="t in a.tags" :key="t.id" class="dot" :style="{ background: t.color }" :title="t.name"></i>
    <small class="ellipsis">{{ (a.topic || a.category || '').split('/').pop() }}</small>
    <button class="act" :aria-pressed="!!a.favorite" title="收藏" @click="toggleFav(a)"><ico i="star" :s="16" /></button>
    <button class="act" title="详情" @click="emit('open', a)"><ico i="more" :s="16" /></button>
    <button class="act" :aria-pressed="picked.has(a.id)" title="选中（Shift 连选）" @click="pick(a, list, $event)"><ico i="check" :s="16" /></button>
  </div>
</template>

<script setup>
import { NSpin } from 'naive-ui'
import { titleOf } from '../api'
import { computed } from 'vue'
import { decoding, LANGS, pick, picked, playing, toggleFav, togglePlay } from '../store'
import { Ico } from '../ui'

const props = defineProps({ a: Object, list: Array })
const emit = defineEmits(['open'])
const LANG_NAME = Object.fromEntries(LANGS.map(([v, s, n]) => [v, [s, n]]))
// 同一句台词的各种语言版本
const others = computed(() => Object.entries(props.a.langs || {}))
const mine = (id) => id === props.a.id || others.value.some(([, x]) => x === id)
function go(e) {
  if (e.ctrlKey || e.metaKey || e.shiftKey) pick(props.a, props.list, e)
  else togglePlay(props.a)
}
</script>

<style scoped>
.line { display: flex; align-items: center; gap: 10px; height: 48px; padding: 0 10px; border-radius: 14px; content-visibility: auto; contain-intrinsic-height: 48px; }
.line:hover { background: #f1f1f1; }
.line.on { background: #f0ffa0; }
.removed { opacity: .45; }
.play { flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 17px; background: #111; color: var(--lime); }
.playing .play { background: var(--lime); color: #111; }
.text { flex: 1; display: flex; gap: 10px; text-align: left; }
.text b { flex: none; font-weight: 800; }
.langs { flex: none; display: flex; gap: 2px; }
.langs button { width: 26px; height: 26px; border-radius: 13px; color: #777; font-size: 12px; font-weight: 800; }
.langs button:hover { background: #e2e2e2; color: #111; }
.langs .cur { color: #111; box-shadow: inset 0 0 0 1.5px #111; }
.langs .on { background: var(--lime); color: #111; }
small { flex: none; max-width: 11em; color: var(--text-dim); }
.act { flex: none; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 15px; opacity: .4; }
.act:hover { opacity: 1; }
.act[aria-pressed=true] { opacity: 1; background: var(--lime); }
.act:last-child[aria-pressed=true] .ico { animation: pop .2s; }
@media (max-width: 700px) {
  .line { gap: 5px; }
  small { display: none; }
}
</style>
