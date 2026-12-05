"""定位游戏数据目录、读取资源清单、列出当前生效的 .blk / .pck 文件。

ZZZ 的资源分两处：
  *_Data/StreamingAssets  安装包自带
  *_Data/Persistent       更新/热更下载的文件，优先级更高
Persistent/res_version_persist 和 audio_version_persist 是当前版本的完整清单，
清单里没有的旧文件已经被替换掉，不再解包。

每个文件用“逻辑路径”标识（如 Blocks/123.blk、Audio/Windows/Full/Cn/10100.pck），
与游戏装在哪个盘无关，所以换游戏路径不影响索引。
"""
from __future__ import annotations

import configparser
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ROOTS = ("Persistent", "StreamingAssets")
MANIFESTS = {
    "blk": ("res_version_persist", "res_version"),
    "pck": ("audio_version_persist", "audio_version"),
    "usm": ("res_version_persist", "res_version"),
}
SUBDIRS = {"blk": "Blocks", "pck": "Audio", "usm": "Video"}


@dataclass
class GameFile:
    key: str  # 逻辑路径，如 Blocks/123.blk
    kind: str  # blk | pck
    location: str  # Persistent | StreamingAssets
    size: int
    fingerprint: str

    def abs_path(self, data_dir: Path) -> Path:
        return data_dir / self.location / self.key


def quick_hash(path: Path, size: int) -> str:
    """清单里没有的文件：用大小 + 头尾各 64KB 的哈希做指纹（不依赖修改时间，搬家/复制后不变）。"""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read(65536))
        if size > 131072:
            f.seek(size - 65536)
            h.update(f.read(65536))
    return f"qh:{size}:{h.hexdigest()[:16]}"


def find_data_dir(game_dir: str | Path) -> Path | None:
    """接受启动器目录、游戏目录或 *_Data 目录，找到含 StreamingAssets 的 *_Data。"""
    if not game_dir:
        return None
    base = Path(game_dir)
    if not base.is_dir():
        return None
    if (base / "StreamingAssets").is_dir():
        return base
    candidates = [base]
    for _ in range(3):
        nxt = []
        for c in candidates:
            try:
                for d in c.iterdir():
                    if not d.is_dir():
                        continue
                    if d.name.endswith("_Data") and (d / "StreamingAssets").is_dir():
                        return d
                    nxt.append(d)
            except OSError:
                continue
        candidates = nxt[:200]
    return None


def detect_version(data_dir: Path) -> str:
    """从游戏目录（或其上级）的 config.ini 读取 game_version。"""
    for d in (data_dir.parent, data_dir.parent.parent, data_dir.parent.parent.parent):
        ini = d / "config.ini"
        if ini.is_file():
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read_string(ini.read_text("utf-8", "replace"))
                v = cp.get("General", "game_version", fallback="")
                if v:
                    return v.strip()
            except configparser.Error:
                continue
    return ""


REVISIONS = ("res_revision", "data_revision", "audio_revision", "silence_revision")


def detect_revision(data_dir: Path) -> str:
    """资源修订号，每次热更新都会变。热更下载的在 Persistent，安装包自带的在 StreamingAssets，取最新的。"""
    found = []
    for root in ROOTS:
        for name in REVISIONS:
            try:
                v = (data_dir / root / name).read_text("utf-8", "replace").strip()
            except OSError:
                continue
            if v.isdigit():
                found.append(int(v))
    return str(max(found)) if found else ""


def full_version(data_dir: Path) -> str:
    """游戏版本加资源修订号，如 3.4.0.21051953。"""
    return ".".join(v for v in (detect_version(data_dir), detect_revision(data_dir)) if v)


def _load_manifest(data_dir: Path, kind: str) -> dict[str, dict] | None:
    for root, name in (("Persistent", MANIFESTS[kind][0]), ("StreamingAssets", MANIFESTS[kind][1])):
        p = data_dir / root / name
        if p.is_file():
            try:
                data = json.loads(p.read_text("utf-8"))
                return {f["remoteName"]: f for f in data.get("files", [])}
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return None


def list_game_files(data_dir: Path, kind: str) -> list[GameFile]:
    """列出某类资源当前生效的文件。kind: blk / pck / usm。"""
    sub = SUBDIRS[kind]
    ext = "." + kind
    manifest = _load_manifest(data_dir, kind)
    found: dict[str, GameFile] = {}
    # StreamingAssets 先放，Persistent 后放以覆盖
    for root in reversed(ROOTS):
        base = data_dir / root
        top = base / sub
        if not top.is_dir():
            continue
        for p in top.rglob("*" + ext):
            key = p.relative_to(base).as_posix()
            if manifest is not None and key not in manifest:
                continue  # 已被新版本替换的旧文件
            try:
                st = p.stat()
            except OSError:
                continue
            m = manifest.get(key) if manifest else None
            fp = f"md5:{m['md5']}:{m.get('fileSize', st.st_size)}" if m and m.get("md5") else quick_hash(p, st.st_size)
            found[key] = GameFile(key, kind, root, st.st_size, fp)
    return sorted(found.values(), key=lambda g: g.key)
