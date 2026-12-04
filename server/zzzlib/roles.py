"""按文件名认出图片是哪个角色的。

游戏里同一个角色有三种叫法：角色编号（意象影画 Mindscape_1191）、图标编号（立绘和头像 IconRole21）、
英文代号（3D 贴图 Ellen_Body，有时用内部代号，如猫又是 Tsubaki）。新角色在 ROLES 里加一行，
再把 category.RULES_VERSION 加一。
级别、属性和特性来自 Enka 的 avatars.json，霜烈、玄墨这类特殊属性记成基础属性。
"""
from __future__ import annotations

import re
from typing import NamedTuple


class Role(NamedTuple):
    id: str
    icon: int
    name: str
    codes: str  # 英文代号，正则，用 | 隔开
    rank: str = ""
    element: str = ""
    job: str = ""


ROLES = [Role(*r) for r in [
    ("belle", 33, "铃", "Belle|GeneralBell"),
    ("wise", 34, "哲", "Wise"),
    ("1011", 1, "安比", "Anbi|Anby", "A", "电", "击破"),
    ("1021", 11, "猫又", "Tsubaki|Nekomata", "S", "物理", "强攻"),
    ("1031", 12, "妮可", "Nostradamus|Nicole", "A", "以太", "支援"),
    ("1041", 5, "「11号」", "Longinus|Soldier11", "S", "火", "强攻"),
    ("1051", 52, "伊德海莉", "Yidhari", "S", "冰", "命破"),
    ("1061", 9, "可琳", "Corin", "A", "物理", "强攻"),
    ("1071", 25, "凯撒", "Caesar", "S", "物理", "防护"),
    ("1081", 10, "比利", "Billy", "A", "物理", "强攻"),
    ("1091", 13, "雅", "Unagi(?!Desk)|(?:Hoshimi)?Miyabi", "S", "冰", "异常"),
    ("1101", 14, "珂蕾妲", "OokumaMari|Koleda", "S", "火", "击破"),
    ("1111", 15, "安东", "Anton", "A", "电", "强攻"),
    ("1121", 16, "本", "Ben", "A", "火", "防护"),
    ("1131", 17, "苍角", "Aokaku|Soukaku", "A", "冰", "支援"),
    ("1141", 18, "莱卡恩", "Lycaon", "S", "冰", "击破"),
    ("1151", 27, "露西", "Lucy", "A", "火", "支援"),
    ("1161", 26, "莱特", "Lighter", "S", "火", "击破"),
    ("1171", 32, "柏妮思", "Burnice", "S", "火", "异常"),
    ("1181", 20, "格莉丝", "Lisa|Grace", "S", "电", "异常"),
    ("1191", 21, "艾莲", "Ellen", "S", "冰", "强攻"),
    ("1201", 35, "悠真", "Haru[Mm]asa", "S", "电", "强攻"),
    ("1211", 22, "丽娜", "Rina", "S", "电", "支援"),
    ("1221", 31, "柳", "[Yy]anagi", "S", "电", "异常"),
    ("1241", 23, "朱鸢", "ZhuYuan", "S", "以太", "强攻"),
    ("1251", 29, "青衣", "Qing[Yy]i", "S", "电", "击破"),
    ("1261", 24, "简", "Jane(?:Doe)?", "S", "物理", "异常"),
    ("1271", 30, "赛斯", "Seth", "A", "电", "防护"),
    ("1281", 28, "派派", "Clara|Piper", "A", "物理", "异常"),
    ("1291", 42, "雨果", "Hugo(?:Vlad)?", "S", "冰", "强攻"),
    ("1301", 49, "奥菲丝&「鬼火」", "Brujas|Orphie", "S", "火", "强攻"),
    ("1311", 36, "耀嘉音", "Astra", "S", "以太", "支援"),
    ("1321", 37, "伊芙琳", "Evelyn", "S", "火", "强攻"),
    ("1331", 41, "薇薇安", "Vivian", "S", "以太", "异常"),
    ("1341", 56, "照", "(?:Xiao)?Zhao", "S", "冰", "防护"),
    ("1351", 38, "波可娜", "Pulchra", "A", "物理", "击破"),
    ("1361", 39, "「扳机」", "(?<!Switch)(?<!Directional)(?<!Passive)Trigger", "S", "电", "击破"),
    ("1371", 44, "仪玄", "Yi[Xx]uan", "S", "以太", "命破"),
    ("1381", 40, "零号·安比", "SilverAnby|SliverAnby", "S", "电", "强攻"),
    ("1391", 43, "橘福福", "Ju[Ff]ufu", "S", "火", "击破"),
    ("1401", 46, "爱丽丝", "Alice", "S", "物理", "异常"),
    ("1411", 47, "柚叶", "Yuzuha", "S", "物理", "支援"),
    ("1421", 45, "潘引壶", "PanYinhu", "A", "物理", "防护"),
    ("1431", 55, "叶瞬光", "Zhenzhen|YeShunguang", "S", "物理", "强攻"),
    ("1441", 51, "真斗", "Norano|Manato", "A", "火", "命破"),
    ("1451", 50, "卢西娅", "Lucia", "S", "以太", "支援"),
    ("1461", 48, "「席德」", "Seed", "S", "电", "强攻"),
    ("1471", 53, "般岳", "Ban[Yy]ue", "S", "火", "命破"),
    ("1481", 54, "琉音", "Azural|Dialyn", "S", "物理", "击破"),
    ("1491", 58, "千夏", "^Summer(?=_)|Sunna", "S", "物理", "支援"),
    ("1501", 57, "爱芮", "Aria", "S", "以太", "异常"),
    ("1511", 59, "南宫羽", "Nangong(?:Yu)?", "S", "以太", "击破"),
    ("1521", 60, "希希芙", "Cissia", "S", "电", "强攻"),
    ("1531", 62, "星徽·比利", "SPBil[il]y", "S", "物理", "命破"),
    ("1541", 61, "普罗米娅", "Promeia", "S", "冰", "异常"),
    ("1551", 63, "佩洛伊斯", "Pyrois", "S", "以太", "强攻"),
    ("1561", 64, "维琳娜", "Velina", "S", "风", "异常"),
    ("1571", 65, "诺姆", "Norma", "S", "火", "击破"),
    ("1581", 67, "蕾米埃尔", "Remielle", "S", "流明", "异常"),
    ("1591", 66, "希格莉德", "Sigrid", "S", "冰", "强攻"),
    ("1601", 1601, "挽昼", "Sunbringer", "S", "火", "锋御"),
    ("1611", 1611, "克拉蕾", "Claret", "S", "电", "锋御"),
    ("1621", 68, "洛克茜", "Pryce", "S", "风", "击破"),
    ("1631", 1631, "赛维里安", "Severian", "S", "风", "强攻"),
    ("1641", 1641, "菲欧妮", "Pheony|Phoenix", "S", "火", "异常"),
    ("1651", 1651, "卡芙卡", "Kafka", "S", "电", "异常"),
    ("1661", 1661, "知更鸟", "Robin", "S", "以太", "防护"),
]]

_by_icon = {r.icon: r.id for r in ROLES} | {1602: "1601", 1603: "1601", 69: "1611"}  # 挽昼有三种形态
_ids = {r.id for r in ROLES}
_icon = re.compile(r"^(?:IconRole(?:Select|Circle|General|PieceBig|PieceSmall|Piece|Twins_)?|ImgCardRoleS?|IconInterKnotRole)(\d{2,4})(?!\d)")
_id = re.compile(r"^(?:Mindscape|IconRoleAwaken|Weapon_[SA])_(\d{4})(?!\d)")
# 代号前后要断开：Ben 不能命中 Bench，Billy 不能命中 SPBilly
_code = re.compile("(?<![A-Z])(?:" + "|".join(f"(?P<r{i}>{r.codes})" for i, r in enumerate(ROLES)) + ")(?![a-z])")


def role_of(stem: str) -> str | None:
    if m := _icon.match(stem):
        return _by_icon.get(int(m[1]))
    if m := _id.match(stem):
        return m[1] if m[1] in _ids else None
    if stem.startswith("Weapon_S_Common_04"):  # 专属音擎按角色编号命名，只有佩洛伊斯的例外
        return "1551"
    m = _code.search(stem)
    return ROLES[int(m.lastgroup[1:])].id if m else None


def role_name(number: int) -> str:
    """角色编号或图标编号对应的名字，认不出就返回编号。"""
    role_id = str(number) if str(number) in _ids else _by_icon.get(number)
    return next((r.name for r in ROLES if r.id == role_id), str(number))
