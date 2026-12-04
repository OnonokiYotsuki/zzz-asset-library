<template>
  <div class="page">
    <h2>设置</h2>
    <p class="dim">
      所有路径都在这里改。素材库只记录相对路径，换了游戏安装位置或把素材库搬到别的盘，改这里的路径就行，不用重新解包，标签和收藏都会保留。
      相对路径以程序所在文件夹为基准。
    </p>

    <n-card v-if="form" size="small" class="card">
      <n-form label-placement="top">
        <n-form-item label="游戏目录">
          <n-input v-model:value="form.game_dir" placeholder="例如 E:\SteamLibrary\steamapps\common\Zenless Zone Zero" />
          <template #feedback>
            <span class="dim">启动器目录、游戏目录或 ZenlessZoneZero_Data 都可以，会自动找到数据目录。</span>
            <Status :s="check?.game" />
          </template>
        </n-form-item>

        <n-form-item label="素材库目录">
          <n-input v-model:value="form.library_dir" placeholder="library" />
          <template #feedback>
            <span class="dim">存放数据库、解包出的图片和缓存。图片全部解包后可能占用十几 GB。</span>
            <Status :s="check?.library" />
          </template>
        </n-form-item>

        <n-form-item label="导出目录">
          <n-input v-model:value="form.export_dir" placeholder="exports" />
          <template #feedback>
            <span class="dim">“导出到文件夹”会把素材按目录结构复制到这里。</span>
            <n-button text size="tiny" type="primary" @click="openExport">打开</n-button>
          </template>
        </n-form-item>

        <n-divider />

        <n-form-item label="AnimeStudio CLI 路径（解包图片用）">
          <n-input v-model:value="form.animestudio_cli" />
          <template #feedback>
            <Status :s="check?.animestudio" />
            <span class="dim">需要 <a href="https://dotnet.microsoft.com/download/dotnet/10.0" target="_blank">.NET 10 Desktop Runtime</a>。</span>
          </template>
        </n-form-item>

        <n-form-item label="vgmstream CLI 路径（播放和导出音频用）">
          <n-input v-model:value="form.vgmstream_cli" />
          <template #feedback><Status :s="check?.vgmstream" /></template>
        </n-form-item>

        <n-form-item label="hoyo-usm（可选，解密播放视频用）">
          <n-input v-model:value="form.hoyo_usm" placeholder="留空表示不启用；可填 hoyo-usm 的 exe 路径或命令名" />
          <template #feedback>
            <Status :s="check?.hoyo_usm" />
            <span class="dim">第三方开源工具 <a href="https://github.com/Furina1027/hoyo-usm" target="_blank">hoyo-usm</a>，自带社区维护的视频密钥库。新版本视频要等它更新密钥库后才能解。</span>
          </template>
        </n-form-item>

        <n-form-item label="ffmpeg 路径（转换视频、下载序列帧视频时需要）">
          <n-input v-model:value="form.ffmpeg" />
          <template #feedback><Status :s="check?.ffmpeg" /></template>
        </n-form-item>

        <n-space>
          <n-button @click="install(['hoyo_usm'])" :disabled="jobRunning">安装 hoyo-usm</n-button>
          <n-button @click="install(['ffmpeg'])" :disabled="jobRunning">下载 ffmpeg</n-button>
        </n-space>
        <p class="dim small">安装 hoyo-usm 需要电脑上装有 git，会通过 pip 装进本程序自己的 Python 环境。</p>

        <n-button @click="install(['voices'])" :disabled="jobRunning">下载语音名单</n-button>
        <p class="dim small">
          给剧情语音补上说话人、章节和台词，约 30 MB。名单来自公开的<a href="https://huggingface.co/datasets/simon3000/zenless-voice" target="_blank">语音数据集</a>，游戏更新后过一阵再下载一次，就能认出新语音。
        </p>

        <n-space>
          <n-button @click="install(['animestudio', 'vgmstream'])" :disabled="jobRunning">一键下载两个工具</n-button>
          <n-button @click="install(['animestudio'])" :disabled="jobRunning" quaternary>只下载 AnimeStudio</n-button>
          <n-button @click="install(['vgmstream'])" :disabled="jobRunning" quaternary>只下载 vgmstream</n-button>
        </n-space>
        <p class="dim small">
          工具会下载到程序目录的 tools 文件夹。AnimeStudio 来自其 GitHub 自动构建，游戏更新后如果解包失败，重新下载一次通常就能解决。
        </p>
        <div v-if="toolJob" class="small">
          {{ toolJob.phase }}
          <span v-if="toolJob.status === 'running' && toolJob.total">{{ (toolJob.done / 1048576).toFixed(1) }} / {{ (toolJob.total / 1048576).toFixed(1) }} MB</span>
          <span v-else-if="toolJob.status === 'done'" class="ok">完成</span>
          <span v-else-if="toolJob.status === 'error'" class="bad">{{ toolJob.log[toolJob.log.length - 2] }}</span>
        </div>

        <n-divider />

        <n-grid :cols="3" :x-gap="16">
          <n-gi>
            <n-form-item label="同时解包的进程数">
              <n-input-number v-model:value="form.workers" :min="1" :max="32" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label="版本号（留空自动识别）">
              <n-input v-model:value="form.version_label" :placeholder="check?.version || ''" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label="要解包的图片类型">
              <n-select v-model:value="form.image_types" multiple :options="typeOptions" />
            </n-form-item>
          </n-gi>
        </n-grid>
        <n-form-item label="只解包这些路径（正则，可选）">
          <n-input v-model:value="form.container_filter" placeholder="例如 NapResources/UI  （留空表示全部）" />
          <template #feedback><span class="dim">只想要 UI、立绘、图标时可以填，能减少解包时间和磁盘占用。改了之后到“解包”页点“全部重新解包”生效。</span></template>
        </n-form-item>
      </n-form>

      <n-space class="mt">
        <n-button type="primary" @click="save" :loading="saving">保存并检测</n-button>
        <n-button @click="loadCheck">重新检测</n-button>
      </n-space>
    </n-card>

    <n-card v-if="cache" size="small" class="card" title="缓存">
      <p class="dim small hint">浏览和下载时生成的文件，删掉后用到时会重新生成，不影响素材、标签和收藏。</p>
      <div v-for="c in cache" :key="c.key" class="cache">
        <span>{{ c.name }}</span>
        <span class="dim">{{ c.files ? `${formatSize(c.size)}，${c.files} 个文件` : '空' }}</span>
        <n-button size="tiny" :disabled="!c.files || jobRunning || !!clearing" :loading="clearing === c.key" @click="clearCache([c.key], c.key)">清理</n-button>
      </div>
      <n-button class="mt" size="small" :disabled="!cacheSize || jobRunning || !!clearing" :loading="clearing === 'all'" @click="clearCache(cache.map((c) => c.key), 'all')">
        全部清理{{ cacheSize ? `（${formatSize(cacheSize)}）` : '' }}
      </n-button>
    </n-card>
  </div>
</template>

<script setup>
import { computed, defineComponent, h, inject, onMounted, ref, watch } from 'vue'
import {
  NButton, NCard, NDivider, NForm, NFormItem, NGi, NGrid, NInput, NInputNumber, NSelect, NSpace, useMessage,
} from 'naive-ui'
import { api, formatSize } from '../api'

const Status = defineComponent({
  props: { s: Object },
  setup: (p) => () => p.s ? h('div', { class: p.s.ok ? 'ok' : 'bad' }, (p.s.ok ? '✓ ' : '✕ ') + (p.s.message || '不可用')) : null,
})

const msg = useMessage()
const job = inject('job')
const form = ref(null)
const check = ref(null)
const saving = ref(false)
const typeOptions = ['Texture2D', 'Sprite'].map((v) => ({ label: v, value: v }))
const jobRunning = computed(() => job.value?.status === 'running')
const toolJob = computed(() => (job.value?.kind === 'tools' ? job.value : null))

const cache = ref(null)
const clearing = ref('')
const total = (list) => list.reduce((n, c) => n + c.size, 0)
const cacheSize = computed(() => total(cache.value))

async function loadCache() {
  try { cache.value = await api.get('/api/cache') } catch (e) { msg.error(e.message) }
}
async function clearCache(keys, name) {
  clearing.value = name
  const before = cacheSize.value
  try {
    cache.value = await api.post('/api/cache/clear', { keys })
    msg.success(`已清理 ${formatSize(Math.max(0, before - cacheSize.value))}`)
  } catch (e) {
    msg.error(e.message)
  } finally {
    clearing.value = ''
  }
}

async function load() {
  form.value = await api.get('/api/settings')
}
async function loadCheck() {
  check.value = null
  try { check.value = await api.get('/api/settings/check') } catch (e) { msg.error(e.message) }
}
async function save() {
  saving.value = true
  try {
    form.value = await api.put('/api/settings', form.value)
    msg.success('已保存')
    await loadCheck()
    loadCache()
  } catch (e) {
    msg.error(e.message)
  } finally {
    saving.value = false
  }
}
async function install(tools) {
  try {
    await api.put('/api/settings', form.value)
    await api.post('/api/tools/install', { tools })
  } catch (e) {
    msg.error(e.message)
  }
}
async function openExport() {
  try { await api.post('/api/open-folder', { which: 'export' }) } catch (e) { msg.error(e.message) }
}
watch(() => toolJob.value?.status, async (s, old) => {
  if (old === 'running' && s !== 'running') { await load(); await loadCheck() }
})
onMounted(async () => { await load(); loadCheck(); loadCache() })
</script>

<style scoped>
.page { max-width: 900px; margin: 0 auto; padding: 20px 24px 60px; height: 100%; overflow: auto; box-sizing: border-box; color: #e8e8ea; }
h2 { margin: 0 0 6px; }
.card { margin-top: 16px; }
.mt { margin-top: 16px; }
.small { font-size: 12px; }
.hint { margin: 0 0 8px; }
.cache { display: grid; grid-template-columns: 110px 1fr auto; align-items: center; padding: 5px 0; }
:deep(.ok) { color: #63e2b7; }
:deep(.n-form-item-feedback-wrapper) { min-height: 0; margin-bottom: 14px; line-height: 1.7; font-size: 12px; }
:deep(.ok), :deep(.bad) { word-break: break-all; }
:deep(.bad) { color: #e88080; }
a { color: var(--accent); }
</style>
