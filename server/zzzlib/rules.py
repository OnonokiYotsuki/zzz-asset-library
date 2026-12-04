"""视频和音频的分类规则：种类和小类直接用中文名，界面按规则的顺序显示。"""
from __future__ import annotations

import re

from .roles import ROLES

_role_order = {r.name: i for i, r in enumerate(ROLES)}


class Rules:
    def __init__(self, rules: list[tuple[str, str, str]]):
        """(种类, 小类, 正则)，按顺序匹配；有括号的用括号里的内容再往下分一层。最后一条要能匹配所有素材。"""
        self._rules = [(cat, topic, re.compile(rx)) for cat, topic, rx in rules]
        self._order = {key: i for i, key in enumerate(dict.fromkeys((cat, topic) for cat, topic, _ in rules))}

    def classify(self, path: str, role_name) -> tuple[str, str]:
        """role_name 把“角色”小类括号里的内容换成角色名。"""
        for cat, topic, rx in self._rules:
            if m := rx.search(path):
                if not m.groups():
                    return cat, topic
                return cat, f"{topic}/{role_name(m[1]) if topic == '角色' else m[1]}"

    def rank(self, cat: str, topic: str) -> tuple[int, int]:
        """在界面上的顺序。"""
        top, _, sub = topic.partition("/")
        return self._order.get((cat, top), len(self._order)), _role_order.get(sub, len(_role_order))
