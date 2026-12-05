# ZZZ 素材库

在自己电脑上解包并管理《绝区零》的图片、音频和视频素材：浏览、搜索、预览、试听、打标签、收藏、批量导出。游戏更新后只处理变化的文件，并能看到每个版本新增了哪些素材。

> 仅供个人学习和二次创作参考。素材版权归原作者所有。

## 功能

- **图片**：贴图、立绘、图标、CG 等（Texture2D / Sprite），自动分成普通图片、3D 贴图、特效、序列帧等种类，可以按种类筛选，解包时也能只选需要的种类；每个种类再按名字细分（剧情插图按剧情，角色图按立绘、头像、意象影画，3D 贴图按角色和场景等），同一张图的不同版本合成一张，点开看全部；点开看原图，也可以在“筛选”里按游戏内的资源路径分目录看。
- **角色**：打开就是角色墙，点一个角色，列出立绘、头像、意象影画、3D 贴图和语音
- 序列帧在列表里直接播放，可以单个或批量导出成 mp4（需要 ffmpeg）或透明背景的动图；每帧的大小自动识别，认错时可以手动调整
- **3D 模型**：“3D 贴图”里的角色、敌人、邦布和 NPC 模型用 3D 图当封面，点开就能转着看贴好图的模型，武器等部件可以单独开关，下面列出它的全部贴图。没解过的会现场从游戏文件里解，也可以在解包页勾选“3D 模型”提前全部解出来（约 1.2 GB）。没有场景和道具；由通用的脸、头发、衣服拼成的路人 NPC 也没有
- **音频**：语音、音乐、音效。在设置里下载语音名单后，剧情语音会显示说话人和台词，可以按章节、角色筛选，也能搜台词。只建索引不预先解码，点播放时才解码并缓存，省时间也省硬盘。
- **视频**：过场动画、角色展示、教程视频等（`.usm`）。按剧情、教学、抽卡、音擎、场景等分类，教学视频还能按角色看。建索引（分辨率、时长、目录、版本），可以打标签、收藏、导出原始 `.usm`。游戏视频是加密的，本程序自己不解密；如果在设置里装上第三方工具 [hoyo-usm](https://github.com/Furina1027/hoyo-usm)（加 ffmpeg），就能在网页里直接播放并导出 mp4，列表里也会显示封面（第一次看到时现场截取）（视频流原样复制，不重新编码）。
- **搜索和筛选**：随时按 Ctrl K 找角色、图片、台词和视频；在列表里按目录、标签、收藏、“某版本新增 / 有改动”筛选。按 ← → 切换子分类。
- **管理**：标签（可改名、换颜色）、收藏、备注名（导出时用作文件名）。支持多选，Ctrl/Shift 点选，“全选”当前列表；不同分类里选的可以一起导出。
- **导出**：导出到文件夹（保持目录结构）或打包成 zip 下载。
- **增量更新**：读取游戏自带的资源清单判断哪些文件变了，没变的跳过。中途关掉也没关系，下次接着做。
- **路径不绑定**：所有路径都在“设置”里，素材库只存相对路径。换游戏安装位置、把素材库搬到别的盘，改设置即可，标签和收藏都保留。

## 使用

需要 Windows 和 [Python 3.10+](https://www.python.org/downloads/)（安装时勾选 “Add python.exe to PATH”）。

1. 双击 `start.bat`。第一次会自动装好依赖，然后在浏览器打开 <http://127.0.0.1:8765>。
2. 进入 **设置**：
   - 填游戏目录，例如 `E:\SteamLibrary\steamapps\common\Zenless Zone Zero`（启动器目录、游戏目录或 `ZenlessZoneZero_Data` 都可以）。
   - 在“工具”里点 **下载缺少的**，会把解包和播放要用的工具都下载好（视频用的 hoyo-usm 需要电脑上有 git，没有的话单独装 AnimeStudio 和 vgmstream 就行）。
   - AnimeStudio 需要 [.NET 10 Desktop Runtime](https://dotnet.microsoft.com/download/dotnet/10.0)，检测提示缺少时安装一下。
   - 点左边的 **保存改动**，没有红色提示就可以了。
3. 进入 **解包**，勾选图片 / 音频，点 **开始解包**。
   - 音频几分钟就能建好索引。
   - 图片第一次要处理约 1 万个 `.blk` 文件，比较久。只想要 UI、头像、图标的话，可以在设置里填“只解包这些路径”，例如 `NapResources/UI`。
4. 点 **角色**、**图片**、**视频** 或 **音频** 浏览。

游戏更新后，再到“解包”页点一次 **检查更新并解包** 即可。

## 文件放在哪里

| 位置 | 内容 |
|---|---|
| `data/settings.json` | 设置 |
| `library/`（可在设置里改） | `library.db` 数据库、`assets/` 解出的图片、`cache/` 缩略图和解码后的音频（可在设置里清理） |
| `exports/`（可在设置里改） | “导出到文件夹”的结果 |
| `tools/` | 下载的 AnimeStudio、vgmstream |

整个素材库目录可以直接复制到别的地方，在设置里改一下路径就能继续用。

## 工作原理

- 游戏资源在 `ZenlessZoneZero_Data/StreamingAssets`（安装包自带）和 `Persistent`（更新下载的，优先）。`Persistent/res_version_persist`、`audio_version_persist` 是当前版本的完整文件清单，带每个文件的哈希，用来判断文件有没有变。
- 图片：对每个 `.blk` 调用 [AnimeStudio](https://github.com/Escartem/AnimeStudio) 命令行（`--game ZZZ --types Texture2D Sprite --group_assets ByContainer`），导出的 PNG 按资源路径存进素材库。
- 3D 模型：`models.json` 记着每个模型由哪些部件拼成、贴哪张图、在哪个 `.blk` 里，看的时候按它解出网格。游戏更新后在解包页勾选“3D 模型”解包一次，会重新扫描游戏文件更新这份表（约半小时）。
- 音频：自己解析 Wwise 的 `.pck`（AKPK）和其中内嵌的 `.bnk`，记录每个 `.wem` 的位置。播放或导出时截出这段数据，用 [vgmstream](https://github.com/vgmstream/vgmstream) 转成 wav 并缓存。剧情语音的编号是原文件路径的哈希值，用语音名单就能查回原名；其他音频只有编号，可以用备注名自己命名。
- 视频：读取 USM 文件头里的 IVF 信息得到分辨率、帧数和帧率，不读取加密的画面数据。
- 素材用稳定标识关联标签和收藏：图片是“资源路径/文件名”，音频是“语言 + Wwise ID”，视频是游戏内路径。游戏更新替换了文件，标签也不会丢；游戏里删掉的素材会标记为“已移除”，在“筛选”里勾选“只看游戏里已移除的”能看到。

## 数据来源

- 剧情语音的原名、说话人和台词：[simon3000/zenless-voice](https://huggingface.co/datasets/simon3000/zenless-voice)。只下载文字部分，存在本地 `data/`，不放进仓库。
- 角色、音擎、驱动盘和勋章的名字，角色的属性和特性：[EnkaNetwork/API-docs](https://github.com/EnkaNetwork/API-docs/tree/master/store/zzz)，整理在 `roles.py` 和 `items.py` 里。

## 开发

```bash
pip install -r requirements.txt pytest httpx
python -m pytest tests            # 后端测试（用假的 AnimeStudio）
python server/run.py --no-browser # 后端 http://127.0.0.1:8765

cd web && npm install
npm run dev                       # 前端开发服务器，/api 代理到 8765
npm run build                     # 构建到 web/dist（已提交到仓库，用户不需要装 Node）
```

目录结构：

```
server/zzzlib/
  app.py       HTTP 接口
  settings.py  设置
  db.py        SQLite 结构
  gamefs.py    找游戏目录、读资源清单
  unpack.py    扫描、增量解包、写库
  akpk.py      Wwise .pck / .bnk 解析
  usm.py       读取 .usm 视频的基本信息
  media.py     缩略图、音频解码、导出
  tools.py     下载和检测外部工具
  category.py  图片分类
  videos.py    视频分类
  voices.py    音频分类、语音名单
  roles.py     角色名单
  items.py     音擎、驱动盘和勋章的名字
  jobs.py      后台任务
web/src/       Vue 3 + Naive UI 前端
tests/         测试
```

## 后续计划

- 音频事件名 / 语音文本对应
- 图片去重、相似图查找
