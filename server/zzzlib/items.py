"""音擎、驱动盘和勋章的游戏内名字，键是图片文件名里的代号。来自 Enka 公开的数据：
https://github.com/EnkaNetwork/API-docs/tree/master/store/zzz （weapons.json、equipments.json、medals.json、locs.json）
出了新的就在这里加，再把 category.RULES_VERSION 加一。
"""
from __future__ import annotations

import re

WEAPONS = {
    "A_1011": "德玛拉电池Ⅱ型", "A_1031": "聚宝箱", "A_1061": "家政员", "A_1081": "仿制星徽引擎", "A_1111": "旋钻机-赤轴", "A_1121": "比格气缸",
    "A_1131": "含羞恶面", "A_1151": "好斗的阿炮", "A_1271": "维序者-特化型", "A_1281": "轰鸣座驾", "A_1351": "裁纸刀", "A_1421": "震元奇枢",
    "A_1441": "燔火胧夜", "A_Common_01": "街头巨星", "A_Common_02": "时光切片", "A_Common_03": "雨林饕客", "A_Common_04": "星徽引擎",
    "A_Common_05": "人为刀俎", "A_Common_06": "贵重骨核", "A_Common_07": "正版变身器", "A_Common_08": "双生泣星",
    "A_Common_09": "触电唇彩", "A_Common_10": "兔能环", "A_Common_11": "春日融融", "A_Common_12": "幻变魔方",
    "A_Common_13": "鎏金花信", "A_Common_14": "电波漫步", "A_Common_15": "强音热望", "A_Common_16": "光影刻刀",
    "A_Common_17": "喵运当头", "A_Common_18": "咚哒回声", "A_Common_19": "青漪灵鼎", "A_Common_20": "炎炙沸釜",
    "A_Common_21": "血髓秘匣", "A_Common_22": "烛光诡计", "B_Common_01": "「月相」-望", "B_Common_02": "「月相」-晦",
    "B_Common_03": "「月相」-朔", "B_Common_04": "「残响」-Ⅰ型", "B_Common_05": "「残响」-Ⅱ型", "B_Common_06": "「残响」-Ⅲ型",
    "B_Common_07": "「湍流」-铳型", "B_Common_08": "「湍流」-矢型", "B_Common_09": "「湍流」-斧型", "B_Common_10": "「电磁暴」-壹式",
    "B_Common_11": "「电磁暴」-贰式", "B_Common_12": "「电磁暴」-叁式", "B_Common_13": "「恒等式」-本格", "B_Common_14": "「恒等式」-变格",
    "B_Common_15": "「灰烬」-钴蓝", "B_Common_16": "「月相」-弦", "S_1021": "钢铁肉垫", "S_1041": "硫磺石", "S_1051": "海妖摇篮",
    "S_1071": "奔袭獠牙", "S_1091": "霰落星殿", "S_1101": "燃狱齿轮", "S_1141": "拘缚者", "S_1161": "焰心桂冠", "S_1171": "灼心摇壶",
    "S_1181": "嵌合编译器", "S_1191": "深海访客", "S_1201": "残心青囊", "S_1211": "啜泣摇篮", "S_1221": "时流贤者", "S_1241": "防暴者Ⅵ型",
    "S_1251": "玉壶青冰", "S_1261": "淬锋钳刺", "S_1291": "千面日陨", "S_1301": "嚣枪喧焰", "S_1311": "玲珑妆匣", "S_1321": "心弦夜响",
    "S_1331": "飞鸟星梦", "S_1341": "半糖雪兔", "S_1361": "索魂影眸", "S_1371": "青溟笼舍", "S_1381": "牺牲洁纯", "S_1391": "福虓炉炉",
    "S_1401": "十方锻星", "S_1411": "狸法七变化", "S_1431": "云霓孤光", "S_1451": "铸梦炉歌", "S_1461": "机巧心种", "S_1471": "怒目金刚",
    "S_1481": "昨夜来电", "S_1491": "思络成歌", "S_1501": "壳中之灵", "S_1511": "霓虹妄想", "S_1521": "鳞齿寻踪", "S_1531": "辉骑面铠",
    "S_1541": "朔月裁霜", "S_1561": "琳琅鎏心", "S_1571": "首席跟班", "S_1581": "空羽复归之诗", "S_1591": "骁骑礼赞", "S_1601": "蜃炎梦火",
    "S_1611": "猩红渴望", "S_1621": "绯月银棺", "S_1631": "禁罪囚笼", "S_1641": "涅槃初翎", "S_1651": "蛛蜕遗歌", "S_1661": "星韵流彩",
    "S_Common_01": "加农转子", "S_Common_02": "逍遥游球", "S_Common_03": "左轮转子", "S_Common_04": "日冕遗蜕",
}
SUITS = {
    "AstralVoice": "静听嘉音", "BloodwingNocturne": "赤翼夜曲", "Branch&BladeSong": "折枝剑歌", "BunnyinWonderland": "雪兔梦游仙境",
    "ChaosJazz": "混沌爵士", "ChaosMetal": "混沌重金属", "DawnsBloom": "拂晓生花", "FangedMetal": "獠牙重金属",
    "FeatheredFate": "谶羽之誓", "FreedomBlues": "自由蓝调", "HormonePunk": "激素朋克", "InfernoMetal": "炎狱重金属",
    "KingoftheSummit": "山大王", "MonumentoftheStar": "星之碑", "MoonlightLullaby": "月光骑士颂",
    "NotesFromtheChained": "囚徒手记", "PolarMetal": "极地重金属", "ProtoPunk": "原始朋克", "PufferElectro": "河豚电音",
    "Savior": "法厄同之歌", "Shadow": "如影相随", "ShiningAria": "流光咏叹", "ShockstarDisco": "震星迪斯科", "SoulRock": "灵魂摇滚",
    "SwingJazz": "摇摆爵士", "TheSkyAblaze": "拂晓行纪", "ThornedRose": "荆棘玫瑰", "ThunderMetal": "雷暴重金属",
    "WhiteWaterBallad": "沧浪行歌", "WoodpeckerElectro": "啄木鸟电音", "WutheringSalon": "呼啸沙龙", "YunkuiTales": "云岿如我",
}
MEDALS = {
    "Assault01": "危局强袭·破阵", "Assault02": "危局强袭·崩解", "AssaultHard01": "危局强袭·肃清Ⅰ", "AssaultHard02": "危局强袭·肃清Ⅱ",
    "AssaultHard03": "危局强袭·肃清Ⅲ", "AssaultHard04": "危局强袭·破殛", "AssaultHard05": "危局强袭·破殛",
    "HardCoreBoss01": "拟境湮灭·游刃", "HardCoreBoss_Billy_02": "湮灭·闪耀之誓", "HardCoreBoss_Hayyot": "湮灭·赫由托",
    "HardCoreBoss_HereticHunter": "湮灭·凶魁愚者", "HardCoreBoss_InfernalRevenant": "湮灭·熔狱行赭",
    "HardCoreBoss_Norano_02": "湮灭·溺想者", "HardCoreBoss_Sunbringer_02": "湮灭·太初梦魇", "Shiyu01": "式舆防卫·锚点",
    "Shiyu02": "式舆防卫·应变", "Shiyu03": "式舆防卫·继晷", "Tower01": "无尽攀登Ⅰ", "Tower02": "无尽攀登Ⅱ", "Tower03": "无尽攀登Ⅲ",
    "Tower04": "无尽攀登Ⅳ", "Tower05": "无尽攀登Ⅴ", "Tower06": "无尽攀登·坦途", "TowerS201": "无边末路Ⅰ", "TowerS202": "无边末路Ⅱ",
    "TowerS203": "无边末路Ⅲ", "TowerS204": "无边末路Ⅳ", "TowerS205": "无边末路Ⅴ", "TowerS206": "无边末路·穷途",
    "TowerS301": "荣耀所眷Ⅰ", "TowerS302": "荣耀所眷Ⅱ", "TowerS303": "荣耀所眷Ⅲ", "TowerS304": "荣耀所眷Ⅳ",
    "TowerS305": "荣耀所眷Ⅴ", "TowerS306": "荣耀所眷·冠冕", "TowerS401": "狂澜勋冠Ⅰ", "TowerS402": "狂澜勋冠Ⅱ",
    "TowerS403": "狂澜勋冠Ⅲ", "TowerS404": "狂澜勋冠Ⅳ", "TowerS405": "狂澜勋冠Ⅴ", "TowerS406": "狂澜勋冠·极境", "Void01": "吞没",
    "Void02": "以传奇之名", "Void03": "引领者", "Void04": "歧路 / 千面", "Void06": "侦探不止一个！", "Void07": "真相埋于虚无",
    "ZenkovS101": "贝果计划·殷实", "ZenkovS102": "贝果计划·优渥", "ZenkovS103": "贝果计划·雄厚", "ZenkovS104": "贝果计划·豪客",
    "ZenkovS105": "贝果计划·富翁", "ZenkovS106": "贝果计划·大富豪", "ZenkovS201": "贝果计划 II·殷实", "ZenkovS202": "贝果计划 II·优渥",
    "ZenkovS203": "贝果计划 II·雄厚", "ZenkovS204": "贝果计划 II·豪客", "ZenkovS205": "贝果计划 II·富翁",
    "ZenkovS206": "贝果计划 II·大富豪", "ZenkovS301": "古怪试炼·殷实", "ZenkovS302": "古怪试炼·优渥", "ZenkovS303": "古怪试炼·雄厚",
    "ZenkovS304": "古怪试炼·豪客", "ZenkovS305": "古怪试炼·富翁", "ZenkovS306": "古怪试炼·大富豪", "ZenkovS401": "暗狱求生·殷实",
    "ZenkovS402": "暗狱求生·优渥", "ZenkovS403": "暗狱求生·雄厚", "ZenkovS404": "暗狱求生·豪客", "ZenkovS405": "暗狱求生·富翁",
    "ZenkovS406": "暗狱求生·大富豪",
}
_weapon = re.compile(r"^Weapon_([SAB]_(?:Common_)?\d+)")
_suit = re.compile(r"^(?:Item)?Suit([A-Z][A-Za-z&]*?)(?:Big|Small)?(?:_[SABC])?$")


def item_name(stem: str) -> str | None:
    """音擎图片、音擎视频、驱动盘和勋章图片的名字，认不出返回 None。"""
    if m := _weapon.match(stem):
        return WEAPONS.get(m[1])
    if m := _suit.match(stem):
        return SUITS.get(m[1])
    return MEDALS.get(stem)
