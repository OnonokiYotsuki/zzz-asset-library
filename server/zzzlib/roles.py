"""按文件名认出图片是哪个角色的。

游戏里同一个角色有三种叫法：角色编号（意象影画 Mindscape_1191）、图标编号（立绘和头像 IconRole21）、
英文代号（3D 贴图 Ellen_Body，有时用内部代号，如猫又是 Tsubaki）。新角色在 ROLES 里加一行，
再把 category.RULES_VERSION 加一。
"""
from __future__ import annotations

import re
from typing import NamedTuple


class Role(NamedTuple):
    id: str
    icon: int
    name: str
    codes: str  # 英文代号，正则，用 | 隔开


ROLES = [Role(*r) for r in [
    ("belle", 33, "铃", "Belle|GeneralBell"),
    ("wise", 34, "哲", "Wise"),
    ("1011", 1, "安比", "Anbi|Anby"),
    ("1021", 11, "猫又", "Tsubaki|Nekomata"),
    ("1031", 12, "妮可", "Nostradamus|Nicole"),
    ("1041", 5, "「11号」", "Longinus|Soldier11"),
    ("1051", 52, "伊德海莉", "Yidhari"),
    ("1061", 9, "可琳", "Corin"),
    ("1071", 25, "凯撒", "Caesar"),
    ("1081", 10, "比利", "Billy"),
    ("1091", 13, "雅", "Unagi(?!Desk)|(?:Hoshimi)?Miyabi"),
    ("1101", 14, "珂蕾妲", "OokumaMari|Koleda"),
    ("1111", 15, "安东", "Anton"),
    ("1121", 16, "本", "Ben"),
    ("1131", 17, "苍角", "Aokaku|Soukaku"),
    ("1141", 18, "莱卡恩", "Lycaon"),
    ("1151", 27, "露西", "Lucy"),
    ("1161", 26, "莱特", "Lighter"),
    ("1171", 32, "柏妮思", "Burnice"),
    ("1181", 20, "格莉丝", "Lisa|Grace"),
    ("1191", 21, "艾莲", "Ellen"),
    ("1201", 35, "悠真", "Haru[Mm]asa"),
    ("1211", 22, "丽娜", "Rina"),
    ("1221", 31, "柳", "[Yy]anagi"),
    ("1241", 23, "朱鸢", "ZhuYuan"),
    ("1251", 29, "青衣", "Qing[Yy]i"),
    ("1261", 24, "简", "Jane(?:Doe)?"),
    ("1271", 30, "赛斯", "Seth"),
    ("1281", 28, "派派", "Clara|Piper"),
    ("1291", 42, "雨果", "Hugo(?:Vlad)?"),
    ("1301", 49, "奥菲丝&「鬼火」", "Brujas|Orphie"),
    ("1311", 36, "耀嘉音", "Astra"),
    ("1321", 37, "伊芙琳", "Evelyn"),
    ("1331", 41, "薇薇安", "Vivian"),
    ("1341", 56, "照", "(?:Xiao)?Zhao"),
    ("1351", 38, "波可娜", "Pulchra"),
    ("1361", 39, "「扳机」", "(?<!Switch)(?<!Directional)(?<!Passive)Trigger"),
    ("1371", 44, "仪玄", "Yi[Xx]uan"),
    ("1381", 40, "零号·安比", "SilverAnby|SliverAnby"),
    ("1391", 43, "橘福福", "Ju[Ff]ufu"),
    ("1401", 46, "爱丽丝", "Alice"),
    ("1411", 47, "柚叶", "Yuzuha"),
    ("1421", 45, "潘引壶", "PanYinhu"),
    ("1431", 55, "叶瞬光", "Zhenzhen|YeShunguang"),
    ("1441", 51, "真斗", "Norano|Manato"),
    ("1451", 50, "卢西娅", "Lucia"),
    ("1461", 48, "「席德」", "Seed"),
    ("1471", 53, "般岳", "Ban[Yy]ue"),
    ("1481", 54, "琉音", "Azural|Dialyn"),
    ("1491", 58, "千夏", "^Summer(?=_)|Sunna"),
    ("1501", 57, "爱芮", "Aria"),
    ("1511", 59, "南宫羽", "Nangong(?:Yu)?"),
    ("1521", 60, "希希芙", "Cissia"),
    ("1531", 62, "星徽·比利", "SPBil[il]y"),
    ("1541", 61, "普罗米娅", "Promeia"),
    ("1551", 63, "佩洛伊斯", "Pyrois"),
    ("1561", 64, "维琳娜", "Velina"),
    ("1571", 65, "诺姆", "Norma"),
    ("1581", 67, "蕾米埃尔", "Remielle"),
    ("1591", 66, "希格莉德", "Sigrid"),
    ("1601", 1601, "挽昼", "Sunbringer"),
    ("1611", 1611, "克拉蕾", "Claret"),
    ("1621", 68, "洛克茜", "Pryce"),
    ("1631", 1631, "赛维里安", "Severian"),
    ("1641", 1641, "菲欧妮", "Pheony|Phoenix"),
    ("1651", 1651, "卡芙卡", "Kafka"),
    ("1661", 1661, "知更鸟", "Robin"),
]]

_by_icon = {r.icon: r.id for r in ROLES} | {1602: "1601", 1603: "1601", 69: "1611"}  # 挽昼有三种形态
_ids = {r.id for r in ROLES}
_icon = re.compile(r"^(?:IconRole(?:Select|Circle|General|PieceBig|PieceSmall|Piece|Twins_)?|ImgCardRoleS?|IconInterKnotRole)(\d{2,4})(?!\d)")
_id = re.compile(r"^(?:Mindscape|IconRoleAwaken)_(\d{4})(?!\d)")
# 代号前后要断开：Ben 不能命中 Bench，Billy 不能命中 SPBilly
_code = re.compile("(?<![A-Z])(?:" + "|".join(f"(?P<r{i}>{r.codes})" for i, r in enumerate(ROLES)) + ")(?![a-z])")


def role_of(stem: str) -> str | None:
    if m := _icon.match(stem):
        return _by_icon.get(int(m[1]))
    if m := _id.match(stem):
        return m[1] if m[1] in _ids else None
    m = _code.search(stem)
    return ROLES[int(m.lastgroup[1:])].id if m else None


def role_name(number: int) -> str:
    """角色编号或图标编号对应的名字，认不出就返回编号。"""
    role_id = str(number) if str(number) in _ids else _by_icon.get(number)
    return next((r.name for r in ROLES if r.id == role_id), str(number))
