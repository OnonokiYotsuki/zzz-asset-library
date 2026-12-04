"""应用设置。所有路径都在这里配置，索引里只保存相对路径。

设置文件放在程序目录下的 data/settings.json（不进 git）。
相对路径以程序根目录为基准解析，方便整个文件夹整体搬家。
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .category import CATEGORIES

APP_ROOT = Path(os.environ.get("ZZZLIB_ROOT", Path(__file__).resolve().parents[2]))
DATA_DIR = APP_ROOT / "data"
SETTINGS_FILE = DATA_DIR / "settings.json"


@dataclass
class Settings:
    game_dir: str = ""  # 游戏安装目录（启动器目录 / 游戏目录 / *_Data 目录都可以）
    library_dir: str = "library"  # 素材库目录：数据库、解包出的图片、缓存都在这里
    export_dir: str = "exports"  # “导出到文件夹”的目标目录
    animestudio_cli: str = "tools/AnimeStudio/AnimeStudio.CLI.exe"
    vgmstream_cli: str = "tools/vgmstream/vgmstream-cli.exe"
    hoyo_usm: str = ""  # 可选：hoyo-usm 命令或 exe 路径，用于解密播放视频；留空表示不启用
    ffmpeg: str = "tools/ffmpeg/bin/ffmpeg.exe"  # hoyo-usm 合成视频时需要
    workers: int = 4  # 同时运行的解包进程数
    container_filter: str = ""  # 可选：只解包容器路径匹配这个正则的图片，如 NapResources/UI
    version_label: str = ""  # 留空则自动读取游戏 config.ini 中的版本号
    image_types: list[str] = field(default_factory=lambda: ["Texture2D", "Sprite"])
    image_categories: list[str] = field(default_factory=lambda: list(CATEGORIES))  # 解包哪些种类的图片，见 category.py

    def resolve(self, value: str) -> Path:
        p = Path(os.path.expandvars(os.path.expanduser(value))) if value else Path()
        return p if p.is_absolute() else (APP_ROOT / p)

    @property
    def library_path(self) -> Path:
        return self.resolve(self.library_dir)

    @property
    def export_path(self) -> Path:
        return self.resolve(self.export_dir)

    @property
    def animestudio_path(self) -> Path:
        return self.resolve(self.animestudio_cli)

    @property
    def vgmstream_path(self) -> Path:
        return self.resolve(self.vgmstream_cli)

    @property
    def ffmpeg_path(self) -> Path:
        return self.resolve(self.ffmpeg)

    def hoyo_usm_command(self) -> list[str] | None:
        """hoyo-usm 的调用方式：填 exe/脚本路径就直接运行；填命令名就按命令查找。"""
        v = self.hoyo_usm.strip().strip('"')
        if not v:
            return None
        p = self.resolve(v)
        if p.is_file():
            return [str(p)]
        import shutil

        found = shutil.which(v)
        return [found] if found else None


_lock = threading.Lock()
_current: Settings | None = None


def load() -> Settings:
    global _current
    with _lock:
        if _current is None:
            data = {}
            if SETTINGS_FILE.exists():
                try:
                    data = json.loads(SETTINGS_FILE.read_text("utf-8"))
                except (OSError, ValueError):
                    data = {}
            known = {f.name for f in fields(Settings)}
            _current = Settings(**{k: v for k, v in data.items() if k in known})
        return _current


def save(new: dict) -> Settings:
    global _current
    cur = asdict(load())
    known = {f.name for f in fields(Settings)}
    for k, v in new.items():
        if k in known:
            cur[k] = v
    cur["workers"] = max(1, min(32, int(cur.get("workers") or 1)))
    with _lock:
        _current = Settings(**cur)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(asdict(_current), ensure_ascii=False, indent=2), "utf-8")
        return _current


def as_dict() -> dict:
    return asdict(load())
