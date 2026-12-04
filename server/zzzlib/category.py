"""图片种类：普通图片、3D 贴图、特效、序列帧……

图片文件本身不带种类信息，主要靠两点判断：
  1. 游戏为界面用图都做了 Sprite，所以 Sprite 和与它同名的 Texture2D 就是普通图片
  2. 其余的看文件名
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

CATEGORIES = ("ui", "seq", "atlas", "map", "fx", "model", "light", "other")
ALL = frozenset(CATEGORIES)

# 改了规则就把版本加一，打开素材库时会自动重新分类
RULES_VERSION = "1"

# 按顺序匹配，先命中先算。这些正则也会传给 AnimeStudio（.NET），只用两边通用的写法
NAME_RULES = [
    ("light", r"^(Lightmap|HeightMap|ReflectionProbe)|SpecularLut|skyoc|CloudMap"),
    ("atlas", r"^(sactx|UISpine)"),
    ("fx", r"^(Eff|VX|FX|VFX)_"),
    ("seq", r"^(EventIcon|EvenIcon|EventState|EventEState|EventVideo|BigTV|TV_)|_[0-9]+f$"),
    ("model", r"_HLOD_|_[DNMAHCB]$"),
    ("map", r"^Map3D"),
    ("seq", r"^(Seq|AbyssS2_Relic|VR_|HollowItem|SquareScreen|InterKnotPostSeq|Gen_|InLevel_|MainStreet_"
            r"|Bomberman|Railroad|ActivityHadalZone|NepsScreen|Zenkov_Collection_)|_Seq(_|$)|_(Idle|Loop|Start|End)$"),
    ("ui", r"^(Chapter|Icon|item_|GeneralPageBG|InterKnotPageBG|Mindscape|MainStoryBackground)"),
]
_compiled = [(cat, re.compile(rx)) for cat, rx in NAME_RULES]
_sprite_folder = re.compile(r"(^|/)(Sprite|UI)(/|$)")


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


def texture_name_filters(want: frozenset[str], sprites: set[str]) -> list[str] | None:
    """给 AnimeStudio --names 用的正则，只导出可能属于 want 的贴图；None 表示没法筛选，全部导出。

    只求不漏，多导出来的会在入库前按 classify 丢掉。
    """
    if "other" in want:
        return None
    rules = [rx for cat, rx in NAME_RULES if cat in want]
    if "ui" in want and sprites:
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
    for r in db.query("SELECT id, name, folder, source_id, category FROM assets WHERE kind='image'"):
        by_source.setdefault(r["source_id"], []).append(r)
    changes = []
    for rows in by_source.values():
        sprites = sprite_names((r["folder"], r["name"]) for r in rows)
        for r in rows:
            cat = classify(r["folder"], r["name"], sprites)
            if cat != r["category"]:
                changes.append((cat, r["id"]))
    with db.write() as c:
        c.executemany("UPDATE assets SET category=? WHERE id=?", changes)
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('category_rules', ?)", (RULES_VERSION,))
