<!-- 左边黄绿斜切面板，右边是内容。角色、解包、设置三页共用 -->
<template>
  <div class="wall">
    <div class="side">
      <cut :pts="(w, h) => [[-60, -60], [w - 4 - h * 0.176, -60], [w - 4, h + 60], [-60, h + 60]]" />
      <div><slot name="side" /></div>
    </div>
    <slot />
  </div>
</template>

<script setup>
import { Cut } from '../ui'
</script>

<style scoped>
.wall { display: grid; grid-template: minmax(0, 1fr) / 300px minmax(0, 1fr); height: 100%; background: var(--hatch); }
.side { position: relative; padding: 62px 70px 24px 28px; }
.side > .cut { z-index: 1; right: -110px; width: calc(100% + 110px); }
.side > div { position: relative; z-index: 2; }
:slotted(h1) { font-size: 34px; }
:slotted(.count) { font: 110px/.95 var(--num); }
@media (max-width: 1000px) {
  .wall { grid-template: auto minmax(0, 1fr) / minmax(0, 1fr); }
  .side { padding: 14px 16px 12px 120px; background: var(--lime); }
  .side > .cut { display: none; }
  .side > div { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px; }
}
</style>
