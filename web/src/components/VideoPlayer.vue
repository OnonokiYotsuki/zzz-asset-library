<template>
  <p v-if="error" class="why">{{ error }}</p>
  <template v-else>
    <video
      ref="el" :src="src" :poster="thumbUrl(asset)" :style="size" :loop="asset.duration < 30" controls autoplay
      @loadeddata="loading = false" @error="onError" @volumechange="saveVolume"
    />
    <p v-if="loading" class="wait">第一次打开需要解密转换，稍等几秒…</p>
  </template>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { fileUrl, thumbUrl } from '../api'

const props = defineProps({ asset: Object })
const { id, width: w, height: h } = props.asset
const el = ref(null)
const src = ref()
const loading = ref(true)
const error = ref('')
// 铺满空位，小视频最多放大到 2.5 倍
const size = w && h ? { aspectRatio: `${w} / ${h}`, width: `min(100cqw - var(--side), (100cqh - 48px) * ${w / h}, ${w * 2.5}px)` } : {}

function saveVolume() { localStorage.setItem('zzz.volume', el.value.muted ? 0 : el.value.volume) }
async function onError() {
  // <video> 拿不到错误详情，再请求一次读出后端给的原因
  const r = await fetch(fileUrl(id)).catch(() => null)
  error.value = (r && !r.ok && (await r.json().catch(() => null))?.detail) || '浏览器无法播放这个视频'
}
defineExpose({ toggle: () => { if (el.value) el.value.paused ? el.value.play().catch(() => {}) : el.value.pause() } })

let timer
onMounted(() => {
  const v = Number(localStorage.getItem('zzz.volume') ?? 1)
  if (v) el.value.volume = v
  else el.value.muted = true
  // 连续切换时，路过的视频不用转换
  timer = setTimeout(() => { src.value = fileUrl(id) }, 200)
})
onBeforeUnmount(() => {
  clearTimeout(timer)
  // 不主动断开的话，浏览器会继续下载
  el.value?.removeAttribute('src')
  el.value?.load()
})
</script>

<style scoped>
video { max-width: 100%; max-height: 100%; border-radius: 14px; background: #000; }
.why { max-width: 30em; padding: 0 20px; font-size: 17px; font-weight: 700; text-align: center; }
/* 转换过的很快就能播，等一会儿还没好才提示 */
.wait { position: absolute; top: 18px; padding: 6px 16px; border-radius: 16px; background: #000; animation: show .2s .7s both; }
@keyframes show { from { opacity: 0; } }
</style>
