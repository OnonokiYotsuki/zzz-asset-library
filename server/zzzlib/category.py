"""图片种类：普通图片、3D 贴图、特效、序列帧……

图片文件本身不带种类信息，主要靠两点判断：
  1. 游戏为界面用图都做了 Sprite，所以 Sprite 和与它同名的 Texture2D 就是普通图片
  2. 其余的看文件名

每个种类再按文件名分成小类（topic）。
普通图片和序列帧里，同一张图的不同版本归到一组（group_id），3D 贴图里，同一个模型的贴图归到一组，其他种类只合并完全一样的图。
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import PurePosixPath

from . import frames
from .items import item_name
from .roles import role_of

CATEGORIES = ("ui", "seq", "atlas", "map", "fx", "model", "light", "other")

# 改了规则就把版本加一，打开素材库时会自动重新分类
RULES_VERSION = "25"

# 按顺序匹配，先命中先算。这些正则也会传给 AnimeStudio（.NET），只用两边通用的写法
NAME_RULES = [
    ("light", r"^(Lightmap|HeightMap|ReflectionProbe)|SpecularLut|skyoc|CloudMap"),
    ("atlas", r"^(sactx|UISpine)"),
    ("fx", r"^(Eff|VX|FX|VFX)_"),
    ("seq", r"^(EventIcon|EvenIcon|EventState|EventEState|EventVideo|BigTV|TV_)|_[0-9]+f$|_size_[0-9]+_[0-9]+_[0-9]+f(?:_|\s)"),
    ("map", r"^Map3D"),
    ("model", r"_HLOD_|_[DNMAHCB]$"),
    ("seq", r"^(Seq|(?:AbyssS2|Zenkov|Coop)_Relic_|VR_|HollowItem|SquareScreen|InterKnotPostSeq|Gen_|InLevel_|MainStreet_"
            r"|Bomberman|Railroad|ActivityHadalZone|NepsScreen|Zenkov_Collection_|(Ex)?(Small|Big)Boss[0-9]|Gacha_)|_Seq(_|$)|_(Idle|Loop|Start|End)$"),
    ("ui", r"^(Chapter|Icon|item_|GeneralPageBG|InterKnotPageBG|Mindscape|MainStoryBackground)"),
]
_compiled = [(cat, re.compile(rx)) for cat, rx in NAME_RULES]
_sprite_folder = re.compile(r"(^|/)(Sprite|UI)(/|$)")

# 每个种类的小类，按顺序匹配，都不匹配的归到“其他”。斜杠后面是再往下分的一层；
# 有括号的规则用括号里的内容分，如 story/C02a
TOPIC_RULES = {cat: [(topic, re.compile(rx)) for topic, rx in rules] for cat, rules in {
    "ui": [
        ("story", r"^((?:C|O|OVA)\d\d[a-z]?)_\d"),
        ("story", r"^(Ellen|Imop|Koleda|Lucia|Lycaon|SilverAnby|SliverAnby)\d\d_\d"),
        ("story", r"^((?:S\d)?Chapter\d+)"),
        ("dialog", r"^Gal[Gg]ame_(?:Stage_)?([A-Za-z]+?)(?=Cam\d|[_\d]|$)"),
        ("scene/加载图", r"^Loading_"),
        ("scene/白天", r"_Daytime$"),
        ("scene/傍晚", r"_Evening$"),
        ("scene/夜晚", r"_Night$"),
        ("scene/地图图标", r"^Map\d+_Pic$"),
        ("scene/其他", r"^(?:Stage|Roscaelifer)_"),
        ("role/全身立绘", r"^IconRole(?:Twins_)?\d+(?!.*GaCha)"),
        ("role/半身像", r"^IconRoleSelect"),
        ("role/意象影画", r"^Mindscape_"),
        ("role/圆形头像", r"^IconRoleCircle"),
        ("role/横条头像", r"^IconRoleGeneral"),
        ("role/Q版头像", r"^IconInterKnotRole"),
        ("role/抽卡头像", r"^IconRole\d+.*GaCha"),
        ("role/聊天头像", r"^IconMessageRole"),
        ("role/角色碎片", r"^IconRole(?:Piece|Awaken)"),
        ("role/名片", r"^ImgCardRole"),
        ("role/时装图标", r"^Skin_"),
        ("role/NPC 半身像", r"^IconNPC\d"),
        ("role/NPC 头像", r"^IconNPCCircle"),
        ("role/证件照", r"^IDPhoto"),
        ("role/阵营图标", r"^IconCamp|^SocialCircle_HeadIcon"),
        ("role/其他", r"^(?:IconRole|Role\d)"),
        ("bubble/NPC 气泡", r"^IconN[Pp][Cc]Bubble"),
        ("bubble/任务气泡", r"^IconMissionBubble"),
        ("bangboo/立绘", r"^BangbooGarageRole\d+$"),
        ("bangboo/头像", r"^Bangboo(?:MicroWeb(?:Bangboo|Role)Circle|Merch)"),
        ("bangboo/照片", r"^BangbooMicroWeb(?:Bangboo|Role\d)"),
        ("bangboo/抽卡图", r"^BangbooGarageRole"),
        ("bangboo/碎片", r"^IconBangbooPiece"),
        ("bangboo/换装部件", r"^RidubooPart"),
        ("bangboo/其他", r"^(?:Icon)?Bangboo(?!MicroWeb)"),
        ("collect/名片", r"^ImgCard[A-Z].*\d$"),
        ("collect/名片图标", r"^Callingcard"),
        ("collect/勋章", r"^(?:Assault(?:Hard)?|Shiyu|Tower|TowerS|Void|ZenkovS)\d+$|^HardCoreBoss"),
        ("collect/壁纸", r"^(?:LiveWallpaper|IconWallpaperPiece)"),
        ("collect/表情", r"^IconEmoji"),
        ("collect/头像道具", r"^ItemProfile"),
        ("collect/挂件", r"^IconPendantPiece"),
        ("collect/徽章", r"^CardDailyUse"),
        ("collect/收藏品", r"^Collection_"),
        ("collect/遗物", r"^Relic\d"),
        ("monster/立绘", r"^Monster_"),
        ("monster/横条头像", r"^IconMonster"),
        ("weapon/音擎", r"^Weapon_(?!.*GachaEF)"),
        ("weapon/音擎抽卡图", r"^Weapon_"),
        ("weapon/驱动盘", r"^ItemSuit|^Suit(?!Bg|Tab|Edit|Label|Mark|Patten|Position)[A-Z]"),
        ("tutorial", r"^Tutorial"),
        ("interknot/帖子配图", r"^InterKnotPost"),
        ("interknot/头像", r"^IconInterKnot|^IconInterknotActivity"),
    ],
    "seq": [
        ("空洞电视", r"^(?:EventIcon|EvenIcon|EventState|EventEState|EventVideo|BigTV|TV_|HollowItem|Railroad)"),
        ("藏品", r"^Zenkov_Collection"),
        ("遗物", r"^(?:AbyssS2|Zenkov|Coop)_Relic_"),
        ("小游戏", r"_size_[0-9]+_[0-9]+_[0-9]+f(?:_|\s|$)|^Bomberman"
                   r"|^(?:BOSS_[0-9]+_(?:END|LOOP)|Avatar_[0-9]+_(?:idle|move)|Bullet_Common[0-9]+_Loop|Monster_(?:Boss|Common|Mob)[0-9]+_Loop)$"),
        ("首领", r"^(?:Ex)?(?:Small|Big)Boss"),
        ("抽卡", r"^Gacha_"),
        ("表情", r"^Mach[0-9]|_(?:Pose|Facial)_|emoji"),
        ("VR", r"^VR_"),
        ("屏幕画面", r"Screen|^InLevel_|Seq|^MainStreet_"),
    ],
    "model": [
        ("场景远景", r"_HLOD_"),
        ("NPC/女性", r"^NPC_Female"),
        ("NPC/男性", r"^NPC_Male"),
        ("NPC/小孩", r"^NPC_Child"),
        ("NPC/邦布", r"^NPC_Bangboo"),
        ("NPC/其他", r"^NPC"),
        ("敌人", r"^Monster_"),
        ("邦布", r"^Bangboo_"),
        ("音擎和武器", r"^Weapon_"),
        ("道具", r"^(?:Device|QuestItem|CollectionCabinet|Item|ltem|Quest\w*?|Quset\w*?)_"),
        ("场景", r"^(Activity)[A-Z0-9]"),
        ("场景", r"^([A-Za-z]+)_(?:Prop|Building|Object|Ground|Wall|Decal|Vehicle|Plant|Mountain|Stair|Bridge|Construction"
                 r"|Ceiling|PCG|Door|Pillar|Roofing|Stone)"),
        ("角色", r"^([A-Z][A-Za-z]+?)_(?:\w+_)?(?:Body|Face|Hair|Eye|Cloth|Cloak|Leg|Ear|Tail|Head|Part|Weapon|Map[0-9])"),
    ],
    "fx": [
        ("动画数据", r"_(?:VAT|RBD)_|_(?:Position|Rotation|Pos|Rot)$"),
        ("遮罩", r"^[A-Za-z]+_Mask"),
        ("噪声", r"^[A-Za-z]+_(?:Noise|Distortion)"),
        ("烟雾和火焰", r"^[A-Za-z]+_(?:Smoke|Fire|Blaze)"),
        ("拖尾", r"^[A-Za-z]+_(?:Melee)?Trail"),
        ("光效", r"^[A-Za-z]+_(?:Flare|Lightning|Particle|Hit)"),
        ("裂纹", r"^[A-Za-z]+_(?:Crack|Destruction)"),
        ("打击画面", r"^[A-Za-z]+_(?:ImpactFrames|ImapctFrames)"),
        ("战斗文字", r"^Eff_(?:SpecialDamageText|Shatter|Burn|Disorder|Shock|Totalize|Assault|Abloom|Corrupted|Impaired|Exiled|Jolt)_"),
        ("色彩", r"^[A-Za-z]+_(?:Color|Mat[Cc]ap)"),
        ("图案", r"^[A-Za-z]+_Objects"),
    ],
    "map": [
        ("关卡", r"^Map3D_Stage_([A-Za-z]+)"),
        ("街区", r"^Map3D_([A-Za-z]+)"),
    ],
    "atlas": [
        ("界面图集", r"^sactx"),
        ("角色动画", r"^UISpine"),
    ],
    "light": [
        ("天光", r"skyoc"),
        ("光照贴图", r"^Lightmap"),
        ("高度图", r"^HeightMap"),
        ("反射", r"SpecularLut|^ReflectionProbe"),
        ("云和天气", r"CloudMap|^Weather"),
    ],
    "other": [
        ("动画数据", r"^Clip_|^scare_"),
        ("水面", r"^Water"),
        ("色带", r"Ramp|LUT|Lut|Lookup|^Color"),
        ("噪声", r"[Nn]oise|^LDR_"),
        ("圆和对勾", r"^Circle[0-9]|^HookMask"),
        ("云", r"Cloud"),
        ("无名", r"^Texture2D|^[0-9_]"),
    ],
}.items()}
MODEL_TOPICS = {"Avatar": "角色模型", "Monster": "敌人模型", "Bangboo": "邦布模型", "NPC": "NPC 模型"}  # 能看 3D 的贴图，见 models.py
# 界面上按规则的顺序排，常看的提前，看不出内容的放后面
_last = ("场景远景", "动画数据")
_topics = [t for rules in TOPIC_RULES.values() for t, _ in rules if t not in _last]
TOPIC_ORDER = {topic: i for i, topic in enumerate(dict.fromkeys([*MODEL_TOPICS.values(), "角色", *_topics, *_last]))}
# 解包时能单独选的小类：种类 → ["ui/story", …]，只分到第一层
UNITS = {cat: [f"{cat}/{t}" for t in dict.fromkeys([*(t.split("/")[0] for t, _ in TOPIC_RULES[cat]), "misc" if cat == "ui" else "其他"])]
         for cat in CATEGORIES}
ALL = frozenset(u for units in UNITS.values() for u in units)
SHARED_TOPICS = {"role", "collect", "weapon"}  # 这些名字很独特，不同来源文件里同名的也是同一张图
_size_word = re.compile(r"_?([Bb]ig|[Ss]mall?)(?=\d*(_\d+)?$|_[SABC]$)")
_mindscape = re.compile(r"^(Mindscape_\d{4})_(?:\w+_)?\d$")  # 同一角色的三张意象影画，有的还带背景图
_weapon_gacha = re.compile(r"^(Weapon_.+)_GaCha$")  # 抽卡界面用的音擎小图，和音擎图是同一张
# 序列帧的版本：藏品的背包图、待机、无背景、展示动画，首领的 Big / Small，空洞电视的 Mini
_seq_version = re.compile(r"(?<=^Zenkov_Collection_\d{3})(_0)?_(Bag|Idle|Pro).*$|_?(Big|Small|Mini)$")


def stem(name: str) -> str:
    """素材原名：去掉扩展名和 AnimeStudio 给重名素材加的 #数字。"""
    return re.sub(r"#\d+$", "", PurePosixPath(name).stem)


def sprite_names(items) -> set[str]:
    """items: [(目录, 文件名)]，返回其中 Sprite 的原名。"""
    return {stem(name) for folder, name in items if _sprite_folder.search(folder)}


def classify(folder: str, name: str, sprites: set[str]) -> str:
    """sprites 是同一个来源文件里所有 Sprite 的原名。"""
    s = stem(name)
    if s in sprites or _sprite_folder.search(folder):
        return "ui"
    return next((cat for cat, rx in _compiled if rx.search(s)), "other")


def topic_of(name: str, cat: str = "ui", saved_frames: str | None = None) -> str:
    """saved_frames 是序列帧存下的格子记录：名字认不出的，每帧是电视画面大小就归到空洞电视。"""
    s = stem(name)
    for topic, rx in TOPIC_RULES.get(cat, ()):
        m = rx.search(s)
        if m:
            if not m.groups():
                return topic
            # 同一段剧情的编号有时补零、有时不补
            return f"{topic}/{re.sub(r'(?<=Chapter)0+(?=[0-9])', '', m[1]).replace('Sliver', 'Silver')}"
    if cat == "seq" and frames.is_tv(saved_frames):
        return "空洞电视"
    return "misc" if cat == "ui" else "其他"


def unit_of(name: str, cat: str, saved_frames: str | None = None) -> str:
    return f"{cat}/{topic_of(name, cat, saved_frames).split('/')[0]}"


def expand(chosen) -> frozenset[str]:
    """chosen 里可以是整个种类（ui），也可以是小类（ui/story），都换成小类。"""
    return frozenset(u for cat, units in UNITS.items() for u in units if cat in chosen or u in chosen)


def shorten(chosen: frozenset[str]) -> list[str]:
    """整个种类都选了就只写种类，以后规则里多了小类也算选上。"""
    return [x for cat, units in UNITS.items() for x in ([cat] if chosen.issuperset(units) else [u for u in units if u in chosen])]


def find_groups(rows) -> dict[int, list[int]]:
    """同一张图的不同版本：{代表图 id: [全部 id]}，rows 是普通图片。

    四种情况：Sprite 和它的 Texture2D 原图；名字只差 Big / Small、长宽比也接近的图；同一角色的意象影画；
    音擎图和它抽卡用的 _GaCha 小图。
    """
    by_name: dict = defaultdict(list)
    for r in rows:
        by_name[r["source_id"], stem(r["name"])].append(r)
    by_base: dict = defaultdict(list)  # 去掉 Big / Small 的名字 → [(代表图, [同名的图])]
    for (source, name), same in by_name.items():
        same.sort(key=lambda r: not _sprite_folder.search(r["folder"]))
        pair = len(same) == 2 and _sprite_folder.search(same[0]["folder"]) and not _sprite_folder.search(same[1]["folder"])
        if len(same) == 1 or pair:  # 其他重名的是不同的图
            shared = topic_of(name).split("/")[0] in SHARED_TOPICS
            base = _weapon_gacha.sub(r"\1", _mindscape.sub(r"\1", _size_word.sub("", name)))
            by_base[None if shared else source, base].append((same[0], same))
    out: dict = defaultdict(list)
    for images in by_base.values():
        mindscape = bool(_mindscape.match(stem(images[0][0]["name"])))
        # 意象影画前两张是单色的，用彩色的第 3 张当代表图
        images.sort(key=lambda x: (mindscape and not stem(x[0]["name"]).endswith("_3"), -_area(x[0])))
        cover = images[0][0]
        for image, same in images:
            key = cover if mindscape or _similar_shape(image, cover) else image
            out[key["id"]] += [r["id"] for r in same]
    return {k: v for k, v in out.items() if len(v) > 1}


def find_copies(rows) -> dict[int, list[int]]:
    """其他种类只合并完全一样的图：同一张贴图常在几个来源文件里各存一份。地图同名的常有细微差别，不合并。"""
    same: dict = defaultdict(list)
    for r in rows:
        if r["category"] not in ("ui", "map"):
            same[r["category"], r["name"], r["width"], r["height"], r["size"]].append(r["id"])
    return {ids[0]: ids for ids in same.values() if len(ids) > 1}


def find_seq_groups(rows) -> dict[int, list[int]]:
    """同一段序列帧的不同版本。名字都很独特，又常分散在几个来源文件里，所以跨文件合并。"""
    by_base: dict = defaultdict(list)
    for r in rows:
        name = stem(r["name"])
        by_base[_seq_version.sub(lambda m: m[1] or "", name)].append((name, r))
    out = {}
    for same in by_base.values():
        if len({name for name, _ in same}) > 1:
            # 藏品的展示动画（Pro）最大，但看不清是什么，不当代表图
            same.sort(key=lambda x: (x[0].endswith("_Pro"), -_area(x[1]), x[0]))
            out[same[0][1]["id"]] = [r["id"] for _, r in same]
    return out


def _area(r) -> int:
    return (r["width"] or 0) * (r["height"] or 0)


def _similar_shape(a, b) -> bool:
    return a is b or bool(_area(a) and _area(b) and 0.8 <= a["width"] * b["height"] / (a["height"] * b["width"]) <= 1.25)


def regroup(db) -> None:
    """重算所有图片的小类、角色、名字和分组。解包后、规则变化后调用。"""
    from . import models  # 它也要用这里的函数，放在开头会互相等

    rows = db.query(
        "SELECT id, name, folder, source_id, width, height, size, category, topic, role, title, group_id, frames FROM assets"
        " WHERE kind='image' AND removed=0"
    )
    names = {r["id"]: r["name"] for r in rows}
    saved = {r["id"]: r["frames"] for r in rows}
    cover = {}
    for groups in (
        find_copies(rows),
        find_groups(r for r in rows if r["category"] == "ui"),
        find_seq_groups(r for r in rows if r["category"] == "seq"),
        models.find_groups((r for r in rows if r["category"] == "model"), db.path.parent),
    ):
        cover.update((i, k) for k, ids in groups.items() for i in ids)
    in_models = models.topics(db.path.parent, (r for r in rows if r["category"] == "model"))
    topics = {}
    for r in rows:
        group = cover.get(r["id"])
        topics[r["id"]] = in_models.get(r["id"]) or topic_of(names[group or r["id"]], r["category"], saved[group or r["id"]])
    # 小游戏的图常放在一个来源文件里，其中名字认不出的序列帧（BOSS_1_END 这种）也算小游戏
    games = {r["source_id"] for r in rows if r["category"] == "seq" and topics[r["id"]] == "小游戏"}
    changes = []
    for r in rows:
        group = cover.get(r["id"])
        name = names[group or r["id"]]
        topic = topics[r["id"]]
        if topic == "其他" and r["category"] == "seq" and r["source_id"] in games:
            topic = "小游戏"
        new = (topic, role_of(stem(name)), item_name(stem(name)), group)
        if new != (r["topic"], r["role"], r["title"], r["group_id"]):
            changes.append((*new, r["id"]))
    with db.write() as c:
        c.execute(
            "UPDATE assets SET topic=NULL, role=NULL, group_id=NULL WHERE kind='image' AND removed<>0"
            " AND (topic IS NOT NULL OR group_id IS NOT NULL)"
        )
        c.executemany("UPDATE assets SET topic=?, role=?, title=?, group_id=? WHERE id=?", changes)


def texture_name_filters(want: frozenset[str], sprites: set[str]) -> list[str] | None:
    """给 AnimeStudio --names 用的正则，只导出可能属于 want 的贴图；None 表示没法筛选，全部导出。

    只求不漏，多导出来的会在入库前按 classify 丢掉。
    """
    if "seq/空洞电视" in want:  # 有些空洞电视的图名字认不出，要看了内容才知道
        return None
    rules = []
    for cat, units in UNITS.items():
        if units[-1] not in want:  # 没选“其他”，直接用小类的规则
            rules += [rx.pattern for topic, rx in TOPIC_RULES[cat] if f"{cat}/{topic.split('/')[0]}" in want]
        elif cat in ("other", "seq"):  # 名字认不出的序列帧也在“序列帧 / 其他”里，要看了内容才知道
            return None
        else:
            rules += [rx for c, rx in NAME_RULES if c == cat]
            if cat == "ui" and sprites:
                # 文件名里的特殊字符可能被替换过，统一用 . 匹配
                rules.append("^(" + "|".join(sorted(re.sub(r"\W|_", ".", s) for s in sprites)) + ")$")
    if sum(map(len, rules)) > 20000:  # Windows 命令行最长约 32000 字符
        return None
    return rules


def rebuild(db) -> None:
    """规则有变化（或旧素材库还没分类）时，给所有图片重新分类。"""
    row = db.one("SELECT value FROM meta WHERE key='category_rules'")
    if row and row["value"] == RULES_VERSION:
        return
    by_source: dict = {}
    for r in db.query("SELECT id, name, folder, source_id, category, frames FROM assets WHERE kind='image'"):
        by_source.setdefault(r["source_id"], []).append(r)
    changes = []
    for rows in by_source.values():
        sprites = sprite_names((r["folder"], r["name"]) for r in rows)
        for r in rows:
            cat = classify(r["folder"], r["name"], sprites)
            if cat == "other" and frames.is_seq(r["name"], r["frames"]):  # 解包时看内容认出的序列帧
                cat = "seq"
            if cat != r["category"]:
                changes.append((cat, r["id"]))
    with db.write() as c:
        c.executemany("UPDATE assets SET category=? WHERE id=?", changes)
    regroup(db)
    with db.write() as c:
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('category_rules', ?)", (RULES_VERSION,))
