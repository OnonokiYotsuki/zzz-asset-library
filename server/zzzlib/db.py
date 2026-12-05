"""素材库数据库（SQLite），存放在素材库目录里，随素材库一起搬家。

不保存任何绝对路径：
  sources.key   游戏内逻辑路径（Blocks/xxx.blk）
  assets.file   相对素材库 assets/ 目录的路径
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from . import category, videos, voices

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,            -- blk | pck | usm
    location TEXT,                 -- Persistent | StreamingAssets
    size INTEGER,
    fingerprint TEXT,              -- 游戏清单里的哈希，或 大小+修改时间
    done_fingerprint TEXT,         -- 上次成功处理时的指纹，相同则跳过
    status TEXT DEFAULT 'pending', -- pending | done | error | removed
    error TEXT,
    asset_count INTEGER DEFAULT 0,
    first_version TEXT,
    updated_version TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sources_status ON sources(kind, status);

CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,            -- image | audio | video
    uid TEXT NOT NULL UNIQUE,      -- 稳定标识：image:<容器>/<文件名>，audio:<语言>:<wem id>
    name TEXT NOT NULL,
    folder TEXT NOT NULL DEFAULT '', -- 浏览用的虚拟目录（图片是容器路径，音频是 语言/包名）
    ext TEXT,
    source_id INTEGER REFERENCES sources(id),
    file TEXT,                     -- 图片：相对 assets/ 的路径
    wem_id INTEGER,
    bank_id INTEGER,
    lang TEXT,
    offset INTEGER,
    length INTEGER,
    size INTEGER,
    width INTEGER,
    height INTEGER,
    first_version TEXT,
    updated_version TEXT,
    removed INTEGER NOT NULL DEFAULT 0, -- 1：游戏里已经没有了；2：用户清理掉了，可以再解包
    favorite INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_assets_kind_folder ON assets(kind, removed, folder);
CREATE INDEX IF NOT EXISTS idx_assets_source ON assets(source_id);
CREATE INDEX IF NOT EXISTS idx_assets_first_version ON assets(first_version);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#f5c400'
);
CREATE TABLE IF NOT EXISTS asset_tags (
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (asset_id, tag_id)
);
CREATE INDEX IF NOT EXISTS idx_asset_tags_tag ON asset_tags(tag_id);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    version TEXT,
    kinds TEXT,
    started_at TEXT DEFAULT (datetime('now')),
    finished_at TEXT,
    added INTEGER DEFAULT 0,
    updated INTEGER DEFAULT 0,
    removed INTEGER DEFAULT 0,
    errors INTEGER DEFAULT 0,
    status TEXT
);
"""


# 后加的列：老数据库打开时自动补上
MIGRATIONS = [
    ("assets", "duration", "REAL"),  # 视频时长（秒）
    ("assets", "category", "TEXT"),  # 图片种类见 category.py，视频见 videos.py，音频见 voices.py
    ("assets", "topic", "TEXT"),  # 种类下的小类，如 story/C02a
    ("assets", "group_id", "INTEGER"),  # 同一张图的不同版本共用代表图的 id，单独的图为空
    ("assets", "role", "TEXT"),  # 是哪个角色的图或语音，见 roles.py
    ("assets", "title", "TEXT"),  # 显示用的名字：音擎和驱动盘的中文名（items.py），剧情语音的原文件名（voices.py）
    ("assets", "speaker", "TEXT"),  # 剧情语音的说话人代号
    ("assets", "text", "TEXT"),  # 剧情语音的台词
    ("assets", "frames", "TEXT"),  # 序列帧的格子（JSON），见 media.frame_grid
    ("sources", "categories", "TEXT"),  # .blk 已导出过的图片种类（逗号分隔），空表示全部
]


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.RLock()
        with self.connect() as c:
            c.executescript(SCHEMA)
            for table, name, decl in MIGRATIONS:
                if name not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_topic ON assets(kind, removed, category, topic, group_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_kind_version ON assets(kind, first_version)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_favorite ON assets(kind, removed) WHERE favorite=1")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_role ON assets(role) WHERE role IS NOT NULL")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_image_name ON assets(name) WHERE kind='image'")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_group ON assets(group_id) WHERE group_id IS NOT NULL")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_audio_title ON assets(title) WHERE kind='audio' AND title IS NOT NULL")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_lang ON assets(kind, removed, lang, category, topic)")
        category.rebuild(self)
        videos.update(self)
        voices.rebuild(self)

    def connect(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    @contextmanager
    def write(self):
        with self._write_lock:
            conn = self.connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        return self.connect().execute(sql, params).fetchall()

    def one(self, sql: str, params=()):
        return self.connect().execute(sql, params).fetchone()


_db: Database | None = None
_db_lock = threading.Lock()


def get_db(library_path: Path) -> Database:
    """按当前素材库目录打开数据库；目录改了就重新打开。"""
    global _db
    path = library_path / "library.db"
    with _db_lock:
        if _db is None or _db.path != path:
            _db = Database(path)
        return _db
