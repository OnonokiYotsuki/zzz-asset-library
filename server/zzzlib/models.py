"""角色、敌人、邦布和 NPC 的 3D 模型：每套模型由哪些部件拼成、部件贴哪张图、在哪个游戏文件里。

这份对照表（models.json）随程序附带，看 3D 时按它现场解出部件。游戏更新后文件位置会变，
解包时勾选 3D 模型会重新扫描游戏文件，把新的对照表存进素材库。
同一模型的贴图在列表里合成一张卡片，随程序附带的表有变动时，把 category.RULES_VERSION 加一。

对照表是这样查出来的：
  预制体（如 Avatar_..._Model）→ 部件（SkinnedMeshRenderer）→ 材质 → 主贴图
少数部件的网格方向或大小和别的部件不同，用共同骨骼的绑定姿势算出修正（matrix）；整个躺着的也在这里扶正。
部件的网格常常单独存放，预制体里没有指向它，要按名字找：SeparateMesh_<预制体>_<部件> 或 <部件>。
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tempfile
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from statistics import median

from . import gamefs
from .category import MODEL_TOPICS as TOPICS, stem
from .db import Database
from .jobs import Job
from .media import MediaError
from .settings import Settings

BUILT_IN = Path(__file__).with_name("models.json")
# NPC_100200014 这样的路人由通用的脸、头发、衣服拼成，不算；最后两个敌人的名字没有 _Model
PREFAB = r"^(?:(?:Avatar|Bangboo|Monster|NPC)_(?!\d).+_Model|Monster_(?:NamelessOne|RoscaSolider))$"
SHARED = re.compile(r"NPC_(?:Male|Female|Child|Bangboo|Static|Share|Bone)_|Bangboo_Eyes_")  # 很多模型共用的贴图，不归任何一个
_node = re.compile(rb"([\w .\-]+)\x00\x01Model")  # FBX 里的节点名


def _run(settings: Settings, source: Path, out: Path, *args: str, procs: set | None = None, on_line=None) -> int:
    proc = subprocess.Popen(
        [str(settings.animestudio_path), str(source), str(out), "--game", "ZZZ", *args],
        cwd=out,  # 它会在当前目录建 Maps 文件夹
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if procs is not None:
        procs.add(proc)
    try:
        for line in proc.stdout:
            if on_line:
                on_line(line.decode("utf-8", "replace"))
        return proc.wait()
    finally:
        if procs is not None:
            procs.discard(proc)


# ---------------------------------------------------------------- 对照表

def read_map(path: Path):
    """逐行读 AnimeStudio 的资源清单（几百 MB，不能整个读进内存），返回 (类型, 名字, 文件, 编号)。"""
    item: dict = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            key, sep, value = line.strip().rstrip(",").partition(": ")
            if not sep:
                continue
            item[key] = value
            if key == '"Type"':
                yield (
                    json.loads(value), json.loads(item['"Name"']),
                    re.split(r"[\\/]", json.loads(item['"Source"']))[-1], int(item['"PathID"']),
                )


def _mul(a: list, b: list) -> list:
    return [[sum(a[r][i] * b[i][c] for i in range(4)) for c in range(4)] for r in range(4)]


def _inverse(m: list) -> list:
    """旋转、缩放、平移矩阵的逆。"""
    (a, b, c, x), (d, e, f, y), (g, h, i, z), _ = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    rows = [
        [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
        [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
        [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det],
    ]
    return [[*r, -(r[0] * x + r[1] * y + r[2] * z)] for r in rows] + [[0.0, 0.0, 0.0, 1.0]]


SAME = [[float(r == c) for c in range(4)] for r in range(4)]
STAND = [[1.0, 0, 0, 0], [0, 0, -1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]]  # Y 轴朝上转成 Z 轴朝上


def _differs(a: list, b: list, limit: float) -> bool:
    return any(abs(a[r][c] - b[r][c]) > limit for r in range(4) for c in range(4))


def _lying(placed: dict[str, list], boxes: dict[str, list]) -> bool:
    """站着的模型脚底是 Z=0，躺着的脚底是 Y=0、Z 有正有负。boxes 是各部件在三个轴上的范围。"""
    points = [[sum(m[r][i] * v for i, v in enumerate((*p, 1))) for r in range(3)] for n, m in placed.items() if n in boxes for p in product(*boxes[n])]
    if not points:
        return False
    _, ys, zs = zip(*points)
    height = max(ys) - min(ys)
    return min(zs) < -0.05 * height and min(ys) > -0.06 * height


def align(parts: dict[str, dict], boxes: dict[str, list] | None = None) -> dict[str, list[float]]:
    """{部件: {骨骼: 绑定姿势}} → 要修正的部件的矩阵（按行 16 个数，用在导出的 OBJ 上）。

    绑定姿势把网格坐标变成骨骼坐标，两个部件有同一根骨骼，就能算出它们的相对位置。以脸为准，没有脸就以骨骼最多的为准。
    """
    parts = {n: {b: m for b, m in pose.items() if _differs(m, SAME, 1e-4)} for n, pose in parts.items()}  # 姿势全是默认值的只是占位
    left = sorted(parts, key=lambda n: ("Face" not in n, -len(parts[n]), n))
    out = {}
    while left:
        placed = {left[0]: SAME}
        known = dict(parts[left.pop(0)])
        while name := next((n for n in left if parts[n].keys() & known.keys()), None):
            left.remove(name)
            pose = parts[name]
            found = [_mul(_inverse(known[b]), pose[b]) for b in pose.keys() & known.keys()]
            m = [[median(f[r][c] for f in found) for c in range(4)] for r in range(4)]  # 个别骨骼的姿势会不一样
            size = [sum(m[r][c] ** 2 for r in range(3)) for c in range(3)]
            if max(size) > 1.1 * min(size):  # 各方向缩放不一样，说明骨骼对不上，保持原样
                m = SAME
            back = _inverse(m)
            for b in pose.keys() - known.keys():
                known[b] = _mul(pose[b], back)
            placed[name] = m
        lying = _lying(placed, boxes or {})
        for name, m in placed.items():
            if lying:
                m = _mul(STAND, m)
            if _differs(m, SAME, 0.02):
                # 导出的 OBJ 左右是反的，矩阵也跟着反
                out[name] = [round(-m[r][c] if (r == 0) != (c == 0) else m[r][c], 4) + 0.0 for r in range(4) for c in range(4)]
    return out


def _overlap(a: list, b: list) -> float:
    """两个范围重合的部分占多少，完全一样是 1。"""
    both = one = other = 1.0
    for (a0, a1), (b0, b1) in zip(a, b):
        both *= max(0.0, min(a1, b1) - max(a0, b0))
        one *= a1 - a0
        other *= b1 - b0
    return both / (one + other - both) if both else 0.0


def find_spares(model: str, boxes: dict[str, list]) -> set[str]:
    """一个敌人的几套外观（灰色版、Boss 版、几种发型）常放在同一个模型里，只留一套，返回其余的部件。

    位置几乎一样的是同一个部件的另一套；名字不只差编号的、都是头发的，大半重合就算。脸、头发、面具只和同类比。
    """
    bare = lambda name: re.sub("^Monster_", "", name)  # noqa: E731
    kept: list[str] = []
    other: list[str] = []  # 另一套的名字开头，如 SecurityOperative_Bruiser，它的小零件也不要
    for name in sorted(boxes, key=lambda n: (not bare(n).startswith(bare(model)), len(n), n)):
        if any(f"{bare(name)}_".startswith(f"{o}_") for o in other):
            continue
        for k in kept:
            kind, kept_kind = (re.findall("Face|Hair|Mask", n) for n in (name, k))
            numbered = re.sub(r"\d+", "", name) == re.sub(r"\d+", "", k)  # 只差编号，多半是一套里的几块
            limit = 0.2 if "Hair" in kind else 0.9 if numbered else 0.6
            if kind == kept_kind and _overlap(boxes[name], boxes[k]) > limit:
                words, kept_words = bare(name).split("_"), bare(k).split("_")
                n = next((i for i, (a, b) in enumerate(zip(words, kept_words)) if a != b), len(words) - 1)
                other.append("_".join(words[:n + 1]))
                break
        else:
            kept.append(name)
    return {n for n in boxes if any(f"{bare(n)}_".startswith(f"{o}_") for o in other)}


class Catalog:
    """从资源清单整理出对照表。"""

    def __init__(self, settings: Settings, blocks: dict[str, Path], entries, job: Job):
        self.settings, self.blocks, self.job = settings, blocks, job
        self.procs: set = set()
        job.on_cancel(lambda: [p.kill() for p in list(self.procs)])
        self.mesh: dict = {}  # 编号 → (名字, 文件)
        self.mesh_file: dict = {}  # 名字 → 文件
        self.texture: dict = {}
        self.material: dict = {}
        self.prefab: dict = defaultdict(list)
        for kind, name, blk, pid in entries:
            if kind == "Mesh":
                self.mesh[pid] = name, blk
                self.mesh_file.setdefault(name, blk)
            elif kind == "Texture2D":
                self.texture[pid] = name
            elif kind == "Material":
                self.material[pid] = name, blk
            elif kind == "Animator" and re.search(PREFAB, name) and blk not in self.prefab[name]:
                self.prefab[name].append(blk)

    def _export(self, blk: str, *args: str) -> dict[str, list[bytes]]:
        self.job.check()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            _run(self.settings, self.blocks[blk], Path(tmp), *args, procs=self.procs)
            out: dict = defaultdict(list)
            for p in sorted(Path(tmp).rglob("*")):
                if p.suffix in (".json", ".fbx"):
                    out[stem(p.name)].append(p.read_bytes())
            return out

    def _prefabs_in(self, blk: str) -> dict[str, list[dict]]:
        """一个文件里的预制体，各有哪些部件：{预制体: [{name, mesh, materials}]}。"""
        nodes = {
            name: {m.decode() for m in _node.findall(data[0])}
            for name, data in self._export(blk, "--types", "Animator", "--names", PREFAB).items()
        }
        parts: dict = {}
        for data in self._export(blk, "--types", "SkinnedMeshRenderer", "GameObject:Parse", "--export_type", "JSON").get("SkinnedMeshRenderer", ()):
            d = json.loads(data)
            parts[d["m_GameObject"]["Name"]] = {
                "name": d["m_GameObject"]["Name"], "mesh": d["m_Mesh"]["m_PathID"], "materials": [m["m_PathID"] for m in d["m_Materials"]],
            }
        return {name: [p for n, p in parts.items() if n in found] for name, found in nodes.items()}

    def _main_textures(self, blk: str, names: set[str]) -> dict[str, str | None]:
        out = {}
        found = self._export(blk, "--types", "Material", "--names", "^(" + "|".join(map(re.escape, sorted(names))) + ")$", "--export_type", "JSON")
        for name, data in found.items():
            tex = json.loads(data[0])["m_SavedProperties"]["m_TexEnvs"]
            tex = dict(tex) if isinstance(tex, dict) else {t["Key"]: t["Value"] for t in tex}
            out[name] = self.texture.get((tex.get("_MainTex") or {}).get("m_Texture", {}).get("m_PathID"))
        return out

    def _bind_poses(self, blk: str, names: set[str]) -> dict[tuple[str, str], tuple[dict, list]]:
        """网格的绑定姿势，和它在三个轴上的范围。"""
        found = self._export(blk, "--types", "Mesh", "--names", "^(" + "|".join(map(re.escape, sorted(names))) + ")$", "--export_type", "JSON")
        out = {}
        for name, data in found.items():
            d = json.loads(data[0])
            poses = [[[m[f"M{c}{r}"] for c in range(4)] for r in range(4)] for m in d["m_BindPose"] or []]
            points = d["m_Vertices"] or [0.0]
            size = len(points) // (d["m_VertexCount"] or 1) or 1
            box = [(min(points[i::size], default=0.0), max(points[i::size], default=0.0)) for i in range(3)]
            out[blk, name] = dict(zip(d["m_BoneNameHashes"] or [], poses)), box
        return out

    def build(self) -> list[dict]:
        with ThreadPoolExecutor(self.settings.workers) as pool:
            blks = sorted({b for found in self.prefab.values() for b in found})
            self.job.set_phase("整理模型的部件", len(blks))

            def prefabs(blk):
                found = self._prefabs_in(blk)
                self.job.step(blk)
                return found

            models: dict = {}
            def own_materials(part):  # 角色自己的材质都叫 MAT_...，有的副本用的是通用的特效材质
                return sum(self.material.get(m, ("",))[0].upper().startswith("MAT_") for m in part["materials"])

            for found in pool.map(prefabs, blks):
                for name, parts in found.items():  # 同一个预制体存了好几份，合在一起
                    kept = models.setdefault(name, {})
                    for p in parts:
                        if p["name"] not in kept or own_materials(p) > own_materials(kept[p["name"]]):
                            kept[p["name"]] = p
            models = {name: list(parts.values()) for name, parts in models.items()}

            wanted: dict = defaultdict(set)
            for parts in models.values():
                for pid in (m for p in parts for m in p["materials"]):
                    if pid in self.material:
                        name, blk = self.material[pid]
                        wanted[blk].add(name)
            self.job.set_phase("查部件用哪张贴图", len(wanted))

            def textures(item):
                found = self._main_textures(*item)
                self.job.step(item[0])
                return found

            main: dict = {}
            for found in pool.map(textures, wanted.items()):
                main.update(found)

        out = []
        for name, parts in sorted(models.items()):
            rows = []
            for p in parts:
                if "HairShadow" in p["name"]:  # 游戏里用来画头发影子的，没有贴图
                    continue
                mesh = self.mesh.get(p["mesh"])
                if not mesh:
                    mesh = next(((n, self.mesh_file[n]) for n in (f"SeparateMesh_{name}_{p['name']}", p["name"]) if n in self.mesh_file), None)
                if mesh:
                    textures_ = [main.get(self.material[m][0]) if m in self.material else None for m in p["materials"]]
                    rows.append({"name": p["name"], "mesh": mesh[0], "file": mesh[1], "textures": textures_})
            if any(t for r in rows for t in r["textures"]):
                out.append({"name": re.sub(r"^Avatar_(?:Female|Male)_Size\d+_|_Model$", "", name), "parts": sorted(rows, key=lambda r: r["name"])})

        meshes: dict = defaultdict(set)
        for p in (p for m in out for p in m["parts"]):
            meshes[p["file"]].add(p["mesh"])
        self.job.set_phase("核对部件的方向", len(meshes))

        def poses(item):
            found = self._bind_poses(*item)
            self.job.step(item[0])
            return found

        bind: dict = {}
        with ThreadPoolExecutor(self.settings.workers) as pool:
            for found in pool.map(poses, meshes.items()):
                bind.update(found)
        for m in out:
            found = {p["name"]: bind[p["file"], p["mesh"]] for p in m["parts"] if (p["file"], p["mesh"]) in bind}
            fixes = align({n: pose for n, (pose, _) in found.items()}, {n: box for n, (_, box) in found.items() if not EXTRA.search(n)})
            spares = find_spares(m["name"], {n: box for n, (_, box) in found.items() if not EXTRA_MONSTER.search(n)}) if _is_monster(m) else ()
            for p in m["parts"]:
                if p["name"] in fixes:
                    p["matrix"] = fixes[p["name"]]
                if p["name"] in spares:
                    p["spare"] = True
        return out


def _is_monster(model: dict) -> bool:
    return model["name"].startswith(("Monster_", "Bangboo_"))


def _version_key(version: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", version)]


def load(library: Path) -> dict:
    """对照表 {version, models}。素材库里存过新的就用新的。"""
    table = json.loads(BUILT_IN.read_text("utf-8"))
    try:
        saved = json.loads((library / "models.json").read_text("utf-8"))
    except (OSError, ValueError):
        return table
    return saved if _version_key(saved["version"]) >= _version_key(table["version"]) else table


_tables: dict = {}


def _table(library: Path) -> dict:
    """load 的结果留在内存里，对照表文件变了才重新读。"""
    saved = library / "models.json"
    key = str(saved), saved.stat().st_mtime_ns if saved.is_file() else 0
    if key not in _tables:
        table = load(library)
        table["models"].sort(key=lambda m: (list(TOPICS.values()).index(topic(m["name"])), len(m["name"]), m["name"]))  # 角色在前，名字短的（原皮）在前
        table["names"] = {m["name"] for m in table["models"]}
        table["owner"] = {}  # 贴图 → 模型，几套皮肤共用的算原皮的，几个敌人共用的算名字对得上的
        bare = lambda name: re.sub("^(?:Monster|Bangboo|NPC)_", "", name)  # noqa: E731
        uses = [(m["name"], t) for m in table["models"] for p in m["parts"] for t in p["textures"] if t and not SHARED.match(t)]
        uses.sort(key=lambda u: topic(u[0]) != TOPICS["Avatar"] and not bare(u[1]).startswith(bare(u[0])))
        for name, texture in uses:
            table["owner"].setdefault(_base(texture), name)
        _tables.clear()
        _tables[key] = table
    return _tables[key]


# ---------------------------------------------------------------- 看 3D

def topic(model: str) -> str:
    """模型在列表里属于哪一类。NPC 里也有邦布。"""
    if re.match(r"NPC_\w*(?:Bangboo|boo$)", model):
        return TOPICS["Bangboo"]
    return TOPICS.get(model.split("_")[0], TOPICS["Avatar"])


def topics(library: Path, rows) -> dict[int, str]:
    """贴图 id → 它的模型属于哪一类。"""
    table = _table(library)
    return {r["id"]: topic(name) for r in rows if (name := _owner(table, stem(r["name"])))}


def _base(texture: str) -> str:
    """同一个部件的颜色、法线、材质贴图只有结尾不同：Ellen_Face_D、Ellen_Face_N。"""
    return re.sub(r"_[A-Z]$", "", texture).lower()


def _owner(table: dict, texture: str) -> str | None:
    """先看模型用没用到；没直接用到的按名字归，如 Aokaku_Weapon_A 归 Aokaku。席德名下的花草石头是场景。"""
    found = table["owner"].get(_base(texture))
    if found or re.search("_(?:Plant|Stone)_", texture):
        return found
    parts = texture.split("_")
    return next((n for i in range(len(parts) - 1, 0, -1) if (n := "_".join(parts[:i])) in table["names"]), None)


def owner(library: Path, asset) -> str | None:
    """这张贴图属于哪个模型。"""
    if asset["kind"] != "image" or asset["category"] != "model":
        return None
    return _owner(_table(library), stem(asset["name"]))


def find_groups(rows, library: Path) -> dict[int, list[int]]:
    """同一个模型的贴图：{代表图 id: [全部 id]}，rows 是 3D 贴图。"""
    table = _table(library)
    found: dict = defaultdict(list)
    for r in rows:
        if name := _owner(table, stem(r["name"])):
            found[name].append(r)

    def rank(r):  # 用身体的颜色贴图当代表
        name = stem(r["name"])
        return not name.endswith("_D"), not re.search("Body|Map1", name), bool(EXTRA.search(name)), -(r["width"] or 0), name, r["id"]

    return {min(same, key=rank)["id"]: [r["id"] for r in same] for same in found.values()}


def thumb_file(settings: Settings, model: str) -> Path:
    """列表里的 3D 封面，由浏览器画好后存进来。"""
    table = _table(settings.library_path)
    spares = sum("spare" in p for m in table["models"] if m["name"] == model for p in m["parts"])  # 显示的部件变了就重画
    name = f"model_{table['version']}_{model}" + (f"_{spares}" if spares else "")
    return settings.library_path / "cache" / "thumbs" / (re.sub(r"[^\w\-]", "_", name) + ".webp")


def save_thumb(settings: Settings, model: str, data: bytes) -> None:
    from PIL import Image

    if all(m["name"] != model for m in _table(settings.library_path)["models"]):
        raise MediaError("没有这个模型")
    out = thumb_file(settings, model)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.thumbnail((480, 480))
            part = out.with_suffix(f".{threading.get_ident()}.part")
            im.save(part, "WEBP", quality=85, method=4)
    except OSError as e:
        raise MediaError("不是图片") from e
    os.replace(part, out)


def find(settings: Settings, asset) -> list[dict]:
    """用到这张贴图的模型，第一个就是 owner。"""
    if asset["kind"] != "image" or asset["category"] != "model":
        return []
    table, base = _table(settings.library_path), _base(stem(asset["name"]))
    own = _owner(table, stem(asset["name"]))
    found = [m for m in table["models"] if m["name"] == own or any(t and _base(t) == base for p in m["parts"] for t in p["textures"])]
    return sorted(found, key=lambda m: m["name"] != own)


# 手里拿的和飘在旁边的东西，默认不显示
EXTRA = re.compile(
    r"Weapon|FX|Screen|PingMu|PET$|Watch|Cockpit|SeedSr|_Disc|Cannon|Floater|Sticker|Bullets|_Item|Leaf|Spoon|Mantou|Motuoche"
    r"|Phone|Pendant|Badge|Belle_Head_|Props|NuoCha_[a-z]+Bangboo|Lantern|Daopian|Cissia_Line|Yuansy|Surfboard|Compact|Rina_(?:Ana|Dru)", re.I)
EXTRA_MONSTER = re.compile(r"Weapon|_FX|Effect", re.I)  # 敌人和邦布的炮管、屏幕长在身上，不算
BODY = re.compile(r"Lycaon_Weapon|Body_Weapon")  # 名字叫武器，其实是莱卡恩的腿、朱鸢的护甲


def describe(settings: Settings, db: Database, asset) -> list[dict]:
    """给界面用：每个部件贴哪些素材、默认显不显示。"""
    found = find(settings, asset)
    names = sorted({f"{t}.png" for m in found for p in m["parts"] for t in p["textures"] if t})
    ids: dict = {}
    for i in range(0, len(names), 500):
        chunk = names[i:i + 500]
        rows = db.query(
            f"SELECT id, name FROM assets WHERE kind='image' AND removed=0 AND name IN ({','.join('?' * len(chunk))}) ORDER BY width", chunk
        )
        ids.update({r["name"]: r["id"] for r in rows})  # 有重名的用最大的
    out = []
    for m in found:
        extra = EXTRA_MONSTER if _is_monster(m) else EXTRA
        body = [p for p in m["parts"] if not p.get("spare") and (BODY.search(p["name"]) or not extra.search(p["name"]))]
        shown = {p["name"] for p in body or m["parts"]}  # 模型本身就是武器时全部显示
        out.append({"name": m["name"], "parts": [
            {
                "name": p["name"], "on": p["name"] in shown, "matrix": p.get("matrix"),
                "textures": [ids.get(f"{t}.png") for t in p["textures"]],
            } for p in m["parts"]
        ]})
    return out


def _blocks(data_dir: Path) -> dict[str, Path]:
    """全部游戏文件。热更新替换掉的旧文件也算，里面的模型照样能用，不用每次热更新都重新查找。"""
    return {p.name: p for root in reversed(gamefs.ROOTS) for p in (data_dir / root / "Blocks").rglob("*.blk")}


_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def _cached(settings: Settings, version: str, part: dict) -> Path:
    name = re.sub(r"[^\w\-]", "_", f"{version}_{Path(part['file']).stem}_{part['mesh']}")
    return settings.library_path / "cache" / "models" / f"{name}.obj"


def _extract(settings: Settings, table: dict, blk: Path, procs: set | None = None) -> int:
    """把一个游戏文件里用得到的网格都解出来，返回解出几个。"""
    with _locks[blk.name]:
        parts = {p["mesh"]: p for m in table["models"] for p in m["parts"] if p["file"] == blk.name}
        todo = {name: out for name, p in parts.items() if not (out := _cached(settings, table["version"], p)).is_file()}
        if not todo:
            return 0
        count = 0
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            names = "^(" + "|".join(map(re.escape, sorted(todo))) + ")$"
            if _run(settings, blk, Path(tmp), "--types", "Mesh", "--names", names, procs=procs):
                return 0  # 中途取消，文件可能只写了一半
            for p in Path(tmp).rglob("*.obj"):
                out = todo.pop(stem(p.name), None)
                if out:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    part = out.with_suffix(".part")
                    part.write_bytes(p.read_bytes())
                    os.replace(part, out)
                    count += 1
        return count


def mesh_file(settings: Settings, model: str, part: str) -> Path:
    """部件的网格（OBJ），没解过就现场从游戏文件里解。"""
    table = _table(settings.library_path)
    found = next((p for m in table["models"] if m["name"] == model for p in m["parts"] if p["name"] == part), None)
    if not found:
        raise MediaError("没有这个模型")
    out = _cached(settings, table["version"], found)
    if not out.is_file():
        if not settings.animestudio_path.is_file():
            raise MediaError("没有找到 AnimeStudio，请先到「设置」里安装")
        data_dir = gamefs.find_data_dir(settings.game_dir)
        if not data_dir:
            raise MediaError("没有找到游戏目录，请先到「设置」里填写")
        path = _blocks(data_dir).get(found["file"])
        if path:
            _extract(settings, table, path)
        if not out.is_file():
            raise MediaError("游戏更新后模型换了位置，请到「解包」页勾选 3D 模型解包一次")
    return out


# ---------------------------------------------------------------- 解包页：提前解出全部模型

def _scan(job: Job, settings: Settings, blocks: dict[str, Path], procs: set) -> list[dict]:
    """扫描全部游戏文件，重新整理对照表。"""
    job.set_phase("游戏更新过，重新查找 3D 模型")

    def progress(line: str):
        m = re.search(r"\[(\d+)/(\d+)\] \w+ ([^\s,]+)", line)
        if m:
            job.done, job.total, job.current = int(m[1]), int(m[2]), m[3]

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        maps = []
        for i, folder in enumerate(sorted({next(d for d in p.parents if d.name == "Blocks") for p in blocks.values()})):  # 热更新的在前
            _run(
                settings, folder, Path(tmp), "--types", "Animator", "Material", "Texture2D", "Mesh",
                "--map_op", "AssetMap", "--map_type", "JSON", "--map_name", f"map{i}", procs=procs, on_line=progress,
            )
            job.check()
            maps.append(Path(tmp) / f"map{i}.json")
            if not maps[-1].is_file():
                raise RuntimeError("AnimeStudio 没有生成资源清单，可以到「设置」里更新它")
        entries = (e for m in maps for e in read_map(m))
        return Catalog(settings, blocks, entries, job).build()


def run(job: Job, settings: Settings, data_dir: Path) -> None:
    if not settings.animestudio_path.is_file():
        raise RuntimeError(f"找不到 AnimeStudio CLI：{settings.animestudio_path}，请在设置里配置或一键下载")
    procs: set = set()
    job.on_cancel(lambda: [p.kill() for p in list(procs)])
    stats = job.stats.setdefault("model", {"added": 0, "updated": 0, "removed": 0, "errors": 0})
    blocks = _blocks(data_dir)
    version = gamefs.detect_version(data_dir)
    table = load(settings.library_path)
    files = {p["file"] for m in table["models"] for p in m["parts"]}
    if (version and version != table["version"]) or not files <= blocks.keys():
        table = {"version": version or table["version"], "models": _scan(job, settings, blocks, procs)}
        if not table["models"]:
            raise RuntimeError("没有在游戏文件里找到模型")
        (settings.library_path / "models.json").write_text(json.dumps(table, ensure_ascii=False), "utf-8")
        files = {p["file"] for m in table["models"] for p in m["parts"]}

    job.set_phase(f"解包 3D 模型：{len(table['models'])} 个", len(files))

    def work(name: str) -> int:
        if job.cancel_event.is_set():
            return 0
        try:
            count = _extract(settings, table, blocks[name], procs)
            job.step(name)
            return count
        except OSError as e:
            job.info(f"失败 {name}：{e}")
            job.step(name, error=True)
            return 0

    with ThreadPoolExecutor(settings.workers) as pool:
        stats["added"] = sum(pool.map(work, sorted(files)))
    stats["errors"] = job.errors
    job.check()
