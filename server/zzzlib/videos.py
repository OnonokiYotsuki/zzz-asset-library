"""视频分类：看目录和文件名。种类和小类直接用中文名，界面按规则的顺序显示。"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from .roles import ROLES, role_name

# (种类, 小类, 匹配“目录/文件名”的正则)，按顺序匹配；有括号的用括号里的内容再往下分一层
RULES = [(cat, topic, re.compile(rx)) for cat, topic, rx in [
    ("剧情", "过场动画", r"/(?:Csr?_|TL_)?(C777|C888|C\d\d)\d?_[^/]*$"),
    ("剧情", "过场动画", r"/Cut[Ss]cene_(Chapter\d)"),
    ("剧情", "过场动画", r"/Procedure/"),
    ("剧情", "章节动画", r"/PageVideo/(\w+)/"),
    ("剧情", "其他", r"/(?:BackFlow|BranchingStories)/"),
    ("教学", "角色", r"/(?:TutorialAvatarVideo|StrategyGuide/Role)(\d+)_"),
    ("教学", "战斗", r"/Battle/"),
    ("教学", "玩法", r"/AllroundGeneralTutorial/|/Arcade/Guide/|Tutorial[^/]*$"),
    ("抽卡", "开场", r"/Gacha_OP_"),
    ("抽卡", "音擎", r"/Gacha_Weapon"),
    ("抽卡", "角色", r"/Gacha/"),
    ("音擎", "S 级", r"/Weapon_S_"),
    ("音擎", "A 级", r"/Weapon_A_"),
    ("音擎", "B 级", r"/Weapon_B_"),
    ("音擎", "其他", r"/Weapon/"),
    ("敌人", "敌人", r"/(?:CommonMonsterVideo|HardCore)/"),
    ("场景", "委托地点", r"/Yorozuya/(\w+)/"),
    ("场景", "委托地点", r"/Yorozuya/"),
    ("场景", "空洞入口", r"/HollowLoading/(\w+)/"),
    ("场景", "空洞背景", r"/Hollow/Background/(\w+)/"),
    ("场景", "转场", r"/Transfer/"),
    ("空洞", "人物", r"/Hollow/(?:Avatar|Event/Actor)/"),
    ("空洞", "Fairy", r"/Hollow/Event/Fairy/"),
    ("空洞", "道具", r"/Hollow/Event/HollowItem/"),
    ("空洞", "事件", r"/Hollow/"),
    ("活动", "电影", r"/ActivityCinema/"),
    ("活动", "街机", r"/Arcade/"),
    ("活动", "挑战", r"/(?:BabelTower|DailyChallenge)/"),
    ("活动", "其他", r"/(?:Activity|SummerTide|RAB)/"),
    ("绳网", "绳网", r"/InterKnotPost/"),
    ("其他", "电视节目", r"/LoginBangumi/"),
    ("其他", "登录", r"/(?:Launch|CreateRole)/"),
    ("其他", "街区", r"/MainCity/"),
    ("其他", "其他", r""),
]]
_order = {key: i for i, key in enumerate(dict.fromkeys((cat, topic) for cat, topic, _ in RULES))}
_role_order = {r.name: i for i, r in enumerate(ROLES)}


def classify(folder: str, name: str) -> tuple[str, str]:
    path = f"/{folder}/{PurePosixPath(name).stem}"
    for cat, topic, rx in RULES:
        if m := rx.search(path):
            if not m.groups():
                return cat, topic
            return cat, f"{topic}/{role_name(int(m[1])) if topic == '角色' else m[1]}"


def rank(cat: str, topic: str) -> tuple[int, int]:
    """在界面上的顺序。"""
    top, _, sub = topic.partition("/")
    return _order.get((cat, top), len(_order)), _role_order.get(sub, len(_role_order))


def update(db) -> None:
    """给所有视频分类。视频不多，每次打开素材库都算一遍，改了规则不用另外处理。"""
    changes = []
    for r in db.query("SELECT id, name, folder, category, topic FROM assets WHERE kind='video'"):
        new = classify(r["folder"], r["name"])
        if new != (r["category"], r["topic"]):
            changes.append((*new, r["id"]))
    if changes:
        with db.write() as c:
            c.executemany("UPDATE assets SET category=?, topic=? WHERE id=?", changes)
