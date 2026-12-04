"""音频分类，以及剧情语音的原名、说话人和台词。

游戏里的剧情语音只有数字编号，编号是原文件路径的哈希值。原文件名和台词来自公开的语音数据集，
在设置里下载，存成 data/voices.json.gz。没有名单时只能分出剧情语音、战斗语音和音效。
"""
from __future__ import annotations

import gzip
import http.client
import importlib
import io
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

from . import settings as settings_mod
from . import tools
from .roles import ROLES, role_of
from .rules import Rules

VERSION = "1"  # 改了下面的规则就加一，打开素材库时会重新分类
NAMES_FILE = settings_mod.DATA_DIR / "voices.json.gz"
DATASET = "https://datasets-server.huggingface.co/parquet?dataset=simon3000/zenless-voice"
COLUMNS = ["ingame_filename", "transcription", "language", "speaker"]

# 匹配原文件路径；没有名字的用 ?story、?voice、?sfx 代替
RULES = Rules([
    ("剧情对话", "主线", r"/VO_Galgame/.*/[^/_]*_(Chapter\d+)[^/]*$"),
    ("剧情对话", "角色", r"/VO_Galgame/.*/[^/_]*_(?:Partner|Reliability|Chapter)([A-Za-z]+)[^/]*$"),
    ("剧情对话", "活动", r"/VO_Galgame/"),
    ("关卡对话", "主线", r"/VO_(?:Level|Ongoing|Chessboard)/.*/[^/_]*_(Chapter\d+)[^/]*$"),
    ("关卡对话", "其他", r"/VO_(?:Level|Ongoing|Chessboard|Clue)/"),
    ("漫画和过场", "漫画", r"/VO_Comic/"),
    ("漫画和过场", "过场", r"/VO_(?:Cinema|TL|VoiceOnly)/"),
    ("日常", "陪伴", r"/VO_Accompany/"),
    ("日常", "聊天", r"/VO_(?:Chat|ChatPlus|Message)/"),
    ("日常", "街区", r"/VO_(?:Bubble|Maincity)"),
    ("日常", "提示", r"/VO_Tips/"),
    ("日常", "语气", r"/VO_Breath/"),
    ("其他语音", "战斗和角色", r"^\?voice"),
    ("其他语音", "没查到名字", r"^\?story|/"),
    ("音效", "音效", r""),
])
# 语音里的说话人有时用别的代号
ALIASES = {"Orpheus": "Orphie", "Bruxas": "Orphie", "Ariaidol": "Aria", "Roxy": "Pryce", "Panyinhu": "PanYinhu",
           "FuFuJu": "JuFufu", "Nekomiya": "Nekomata", "UnleashGuang": "YeShunguang", "Nroma": "Norma"}
ROLE_NAMES = {r.id: r.name for r in ROLES}
PACK_LANGS = {"Cn": "chinese(prc)", "En": "english(en)", "Jp": "japanese(jp)", "Kr": "korean(kr)"}


def wem_id(path: str) -> int:
    """剧情语音的编号：小写路径的 64 位 FNV-1。返回有符号数，和数据库里一致。"""
    h = 0xCBF29CE484222325
    for b in path.lower().encode():
        h = (h * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF) ^ b
    return h - (1 << 64) if h >> 63 else h


def clean_text(text: str) -> str:
    """去掉颜色标记；主角男女台词不同时两句都留。"""
    text = re.sub(r"<[^>]*>", "", text)
    return re.sub(r"\{[FM]#(.*?)\}\{[FM]#(.*?)\}", lambda m: m[1] if m[1] == m[2] else f"{m[1]} / {m[2]}", text).strip()


def _role(code: str) -> str | None:
    return role_of(ALIASES.get(code, code))


def _info(path: str, speaker: str) -> tuple:
    """(种类, 小类, 原名, 说话人代号, 角色)"""
    parts = path.removesuffix(".wem").split("/")
    if parts[-2].startswith("VO_") and len(parts) > 3:
        speaker = parts[-2][3:]
    cat, topic = RULES.classify(path, lambda code: ROLE_NAMES.get(_role(code), code))
    return cat, topic, parts[-1], speaker, _role(speaker)


def _load_names() -> list:
    try:
        return json.loads(gzip.decompress(NAMES_FILE.read_bytes()))
    except FileNotFoundError:
        return []


def rebuild(db) -> None:
    """名单或规则有变化时重新分类。"""
    stamp = f"{VERSION}:{NAMES_FILE.stat().st_mtime_ns if NAMES_FILE.exists() else ''}"
    row = db.one("SELECT value FROM meta WHERE key='voices'")
    if not row or row["value"] != stamp:
        update(db)
        with db.write() as c:
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('voices', ?)", (stamp,))


def update(db) -> None:
    rows = db.query(
        "SELECT a.id, a.wem_id, a.bank_id, a.lang, a.folder, a.category, a.topic, a.title, a.speaker, a.role, a.text, s.key"
        " FROM assets a LEFT JOIN sources s ON s.id=a.source_id WHERE a.kind='audio'"
    )
    if not rows:
        return
    story = {r["id"]: _pack_lang(r) for r in rows if r["bank_id"] is None and not 0 <= r["wem_id"] < 1 << 32}
    langs = set(story.values())
    names: dict = {}
    for path, speaker, text in _load_names():
        info = (*_info(path, speaker), text)
        for lang in langs:
            names[wem_id(f"{lang}/{path}")] = info
    changes = []
    for r in rows:
        lang = story.get(r["id"], r["lang"])
        info = names.get(r["wem_id"]) if r["id"] in story else None
        if not info:
            kind = "?story" if r["id"] in story else "?sfx" if lang == "sfx" else "?voice"
            info = (*RULES.classify(kind, str), None, None, None, None)
        folder = r["folder"]
        if lang != r["lang"]:  # 剧情语音在音频包里没标语言，解包时被当成了音效
            folder = folder.replace("音效/", "中文/" if lang == PACK_LANGS["Cn"] else f"{lang}/", 1)
        new = (lang, folder, *info)
        if new != tuple(r[k] for k in ("lang", "folder", "category", "topic", "title", "speaker", "role", "text")):
            changes.append((*new, r["id"]))
    with db.write() as c:
        c.executemany("UPDATE assets SET lang=?, folder=?, category=?, topic=?, title=?, speaker=?, role=?, text=? WHERE id=?", changes)


def _pack_lang(r) -> str:
    """按音频包所在的目录判断语言，如 Audio/Windows/Full/Cn/10101.pck。"""
    parts = (r["key"] or "").split("/")
    return next((PACK_LANGS[p] for p in parts if p in PACK_LANGS), r["lang"])


# ------------------------------------------------------------------ 下载名单
# 数据集有一百多 GB，绝大部分是音频。parquet 按列存放，只下载文字那几列，约 30 MB。

class _Ranges(io.RawIOBase):
    """只有一部分内容的文件，给 pyarrow 读。"""

    def __init__(self, size: int, start: int, data: bytes):
        self.size, self.start, self.data, self.pos = size, start, data, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n < 0 else n
        if not (self.start <= self.pos and self.pos + n <= self.start + len(self.data)):
            raise OSError("读取了没下载的部分")
        out = self.data[self.pos - self.start:self.pos - self.start + n]
        self.pos += n
        return out


class _Client:
    """复用连接，断线自动重试。数据集要请求两千多次，每次重新连接会非常慢。"""

    def __init__(self, job):
        self.job = job
        self.local = threading.local()
        self.links: dict[str, str] = {}
        self.proxy = urllib.request.getproxies().get("https")
        self.ssl = tools._ssl_context()

    def _connect(self, host: str):
        if not self.proxy:
            return http.client.HTTPSConnection(host, timeout=15, context=self.ssl)
        proxy = urlsplit(self.proxy if "//" in self.proxy else "//" + self.proxy)
        c = http.client.HTTPSConnection(proxy.hostname, proxy.port, timeout=15, context=self.ssl)
        c.set_tunnel(host)
        return c

    def get(self, url: str, start: int | None = None, end: int = 0) -> bytes:
        headers = {"User-Agent": "zzz-asset-library"}
        if start is not None:
            headers["Range"] = f"bytes={start}-{end - 1}"
        pool = self.local.__dict__
        error: object = ""
        for attempt in range(20):
            self.job.check()
            target = self.links.get(url, url)
            u = urlsplit(target)
            try:
                conn = pool.get(u.netloc) or pool.setdefault(u.netloc, self._connect(u.netloc))
                conn.request("GET", u.path + (f"?{u.query}" if u.query else ""), headers=headers)
                r = conn.getresponse()
                data = r.read()
            except (OSError, http.client.HTTPException) as e:
                pool.pop(u.netloc, None)
                error = e
            else:
                if r.status in (301, 302, 303, 307, 308):
                    self.links[url] = urljoin(target, r.headers["Location"])
                    continue
                if r.status == (200 if start is None else 206):
                    return data
                self.links.pop(url, None)  # 跳转后的地址会过期
                error = f"HTTP {r.status}"
            time.sleep(min(attempt, 5))
        raise RuntimeError(f"下载语音名单失败：{error}")


def install(job, db) -> None:
    try:
        importlib.import_module("pyarrow.parquet")
    except ImportError:
        job.set_phase("安装 pyarrow（读取名单用）…")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "pyarrow"],
                           capture_output=True, timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise RuntimeError("安装 pyarrow 失败：" + r.stderr.decode("utf-8", "replace").strip()[-300:])
        importlib.invalidate_caches()
    rows = _download(job)
    job.set_phase("给语音分类…")
    NAMES_FILE.parent.mkdir(parents=True, exist_ok=True)
    NAMES_FILE.write_bytes(gzip.compress(json.dumps(pick_names(rows), ensure_ascii=False).encode()))
    rebuild(db)
    n = db.one("SELECT COUNT(*) n FROM assets WHERE kind='audio' AND removed=0 AND title IS NOT NULL")["n"]
    job.info(f"查到 {n} 条语音的名字")


def pick_names(rows) -> list:
    """[(路径, 台词, 语言, 说话人)] → [[不带语言的路径, 说话人, 中文台词]]"""
    names: dict = {}
    for path, text, lang, speaker in rows:
        rest = path.partition("/")[2]
        if rest and (lang == "Chinese" or rest.lower() not in names):
            names[rest.lower()] = [rest, speaker or "", clean_text(text or "") if lang == "Chinese" else ""]
    return list(names.values())


def _download(job) -> list[tuple]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    client = _Client(job)
    job.set_phase("下载语音名单…")
    files = json.loads(client.get(DATASET))["parquet_files"]

    def read_meta(f):
        start = max(0, f["size"] - (1 << 18))
        data = client.get(f["url"], start, f["size"])
        return pq.read_metadata(pa.PythonFile(_Ranges(f["size"], start, data)))

    def read_group(task):
        f, meta, group, start, end = task
        data = client.get(f["url"], start, end)
        job.done += len(data)
        table = pq.ParquetFile(pa.PythonFile(_Ranges(f["size"], start, data)), metadata=meta).read_row_group(group, columns=COLUMNS)
        return list(zip(*(table[c].to_pylist() for c in COLUMNS)))

    with ThreadPoolExecutor(32) as pool:
        tasks = []
        for f, meta in zip(files, pool.map(read_meta, files)):
            for group in range(meta.num_row_groups):
                g = meta.row_group(group)
                cols = [c for c in map(g.column, range(g.num_columns)) if c.path_in_schema in COLUMNS]
                starts = [c.dictionary_page_offset or c.data_page_offset for c in cols]
                tasks.append((f, meta, group, min(starts), max(s + c.total_compressed_size for s, c in zip(starts, cols))))
        job.total = sum(end - start for *_, start, end in tasks)
        return [row for rows in pool.map(read_group, tasks) for row in rows]
