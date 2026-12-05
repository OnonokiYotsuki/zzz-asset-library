"""解包流程：扫描游戏文件 → 找出新增/变化的文件 → 解包图片 / 索引音频 → 写入数据库。

增量：每个游戏文件记录指纹（来自游戏自带清单），指纹没变就跳过。
中断安全：每个文件处理完立刻写库，取消或关掉程序后再次运行会从没做完的地方继续。
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath

from . import akpk, category, frames, gamefs, models, usm, videos, voices
from .db import Database, get_db
from .jobs import Job
from .settings import Settings

LANG_NAMES = {
    "sfx": "音效",
    "chinese(prc)": "中文",
    "english(en)": "英语",
    "english(us)": "英语",
    "japanese(jp)": "日语",
    "japanese": "日语",
    "korean(kr)": "韩语",
}
NO_CONTAINER = "_无容器"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tga", ".bmp"}


def lang_display(lang: str) -> str:
    return LANG_NAMES.get(lang.lower(), lang)


def current_version(data_dir: Path | None) -> str:
    return (gamefs.full_version(data_dir) if data_dir else "") or dt.date.today().isoformat()


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- 同步文件列表

def sync_sources(db: Database, files: list[gamefs.GameFile], kind: str, version: str) -> dict:
    """把游戏当前的文件列表同步进 sources 表，返回统计。"""
    existing = {r["key"]: r for r in db.query("SELECT * FROM sources WHERE kind=?", (kind,))}
    seen = set()
    added = changed = removed = 0
    with db.write() as c:
        for f in files:
            seen.add(f.key)
            row = existing.get(f.key)
            if row is None:
                c.execute(
                    "INSERT INTO sources(key, kind, location, size, fingerprint, status, first_version, updated_version, updated_at)"
                    " VALUES (?,?,?,?,?, 'pending', ?, ?, ?)",
                    (f.key, kind, f.location, f.size, f.fingerprint, version, version, now()),
                )
                added += 1
            elif row["fingerprint"] != f.fingerprint or row["status"] == "removed":
                c.execute(
                    "UPDATE sources SET location=?, size=?, fingerprint=?, done_fingerprint=NULL, status='pending', error=NULL, updated_version=?, updated_at=? WHERE id=?",
                    (f.location, f.size, f.fingerprint, version, now(), row["id"]),
                )
                changed += 1
            elif row["location"] != f.location:
                c.execute("UPDATE sources SET location=? WHERE id=?", (f.location, row["id"]))
        for key, row in existing.items():
            if key not in seen and row["status"] != "removed":
                c.execute("UPDATE sources SET status='removed', updated_at=? WHERE id=?", (now(), row["id"]))
                removed += 1
    pending = db.one("SELECT COUNT(*) n FROM sources WHERE kind=? AND status IN ('pending','error')", (kind,))["n"]
    return {"files": len(files), "added": added, "changed": changed, "removed": removed, "pending": pending}


def mark_orphans_removed(db: Database, kind: str, want: frozenset[str] = category.ALL) -> int:
    """来源文件已从游戏里消失的素材标记为已移除。没在解包的图片种类不动，因为不知道它们是否挪到了别的文件。"""
    with db.write() as c:
        rows = c.execute(
            "SELECT id, name, category, frames FROM assets WHERE kind=? AND removed=0 AND source_id IN (SELECT id FROM sources WHERE status='removed')",
            (kind,),
        ).fetchall()
        gone = [(r["id"],) for r in rows if want == category.ALL or category.unit_of(r["name"], r["category"], r["frames"]) in want]
        c.executemany("UPDATE assets SET removed=1, updated_at=datetime('now') WHERE id=?", gone)
        return len(gone)


def _signed64(v: int | None) -> int | None:
    """SQLite 只能存有符号 64 位整数，Wwise 的 ID 是无符号的。"""
    return v - (1 << 64) if v is not None and v >= (1 << 63) else v


def upsert_asset(c, uid: str, values: dict, version: str, changed_fields: tuple[str, ...]) -> str:
    """插入或更新素材，保留用户的标签/收藏/备注。返回 added | updated | same。"""
    row = c.execute("SELECT * FROM assets WHERE uid=?", (uid,)).fetchone()
    if row is None:
        cols = ["uid", "first_version", "updated_version", *values.keys()]
        c.execute(
            f"INSERT INTO assets({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            (uid, version, version, *values.values()),
        )
        return "added"
    is_changed = any(row[k] != values.get(k) for k in changed_fields if k in values)
    sets = dict(values)
    sets["removed"] = 0
    if is_changed or row["removed"] == 1:
        sets["updated_version"] = version
    assignments = ",".join(f"{k}=?" for k in sets) + ",updated_at=datetime('now')"
    c.execute(f"UPDATE assets SET {assignments} WHERE id=?", (*sets.values(), row["id"]))
    if row["removed"] == 2:
        return "added"
    return "updated" if is_changed else "same"


# ---------------------------------------------------------------- 图片

def _image_size(path: Path) -> tuple[int | None, int | None]:
    try:
        from PIL import Image

        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001
        return None, None


def build_cli_command(
    settings: Settings, blk: Path, out_dir: Path, types: list[str] | None = None, names: list[str] | None = None
) -> list[str]:
    cmd = [
        str(settings.animestudio_path),
        str(blk),
        str(out_dir),
        "--game", "ZZZ",
        "--types", *(types or settings.image_types),
        "--group_assets", "ByContainer",
        "--export_type", "Convert",
    ]
    if settings.container_filter.strip():
        cmd += ["--containers", settings.container_filter.strip()]
    if names:
        cmd += ["--names", *names]
    return cmd


def selected_categories(settings: Settings) -> frozenset[str]:
    return category.expand(settings.image_categories) or category.ALL


def done_categories(src) -> frozenset[str]:
    """这个 .blk 已经导出过哪些种类。"""
    return category.ALL if src["categories"] is None else category.expand(src["categories"].split(","))


def _list_images(staging: Path) -> list[tuple[str, Path]]:
    found = []
    for root, _dirs, names in os.walk(staging):
        for n in names:
            p = Path(root) / n
            if p.suffix.lower() in IMAGE_EXTS:
                found.append((p.relative_to(staging).as_posix(), p))
    return found


def _run_cli(settings: Settings, cmd: list[str], staging: Path, procs: set) -> str | None:
    """运行一次 AnimeStudio，失败时返回错误信息。"""
    before = len(_list_images(staging))
    proc = subprocess.Popen(
        cmd,
        cwd=str(settings.animestudio_path.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    procs.add(proc)
    try:
        out, _ = proc.communicate(timeout=900)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        out = (out or b"") + b"\nTimeout after 900s"
    finally:
        procs.discard(proc)
    text = (out or b"").decode("utf-8", "replace")
    if len(_list_images(staging)) > before:
        return None
    if "Unhandled exception" in text or "Exception:" in text or proc.returncode not in (0, None):
        return "\n".join(text.strip().splitlines()[-8:]) or f"退出码 {proc.returncode}"
    return None


def _export_block(settings: Settings, blk: Path, staging: Path, want: frozenset[str], procs: set, job: Job) -> tuple[str | None, set[str]]:
    """把 .blk 里需要的图片导出到 staging，返回（错误信息，Sprite 原名）。"""
    types = settings.image_types
    if want == category.ALL or "Texture2D" not in types:
        return _run_cli(settings, build_cli_command(settings, blk, staging), staging, procs), set()
    # 只要部分种类：先导出 Sprite 得知哪些是普通图片，再只导出需要的贴图
    sprites: set[str] = set()
    if "Sprite" in types:
        error = _run_cli(settings, build_cli_command(settings, blk, staging, ["Sprite"]), staging, procs)
        if error or job.cancel_event.is_set():
            return error, sprites
        sprites = {category.stem(p.name) for _rel, p in _list_images(staging)}
    names = category.texture_name_filters(want, sprites)
    return _run_cli(settings, build_cli_command(settings, blk, staging, ["Texture2D"], names), staging, procs), sprites


def process_block(job: Job, settings: Settings, db: Database, data_dir: Path, src, version: str, procs: set) -> dict:
    """解包一个 .blk，把导出的图片挪进素材库并写库。"""
    lib = settings.library_path
    staging = lib / "staging" / str(src["id"])
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    blk = data_dir / src["location"] / src["key"]
    # 文件没变、只是多勾了种类时，只补缺的；否则按当前选择重新导出
    selected, done = selected_categories(settings), done_categories(src)
    unchanged = src["done_fingerprint"] is not None and src["done_fingerprint"] == src["fingerprint"]
    want = (selected - done if unchanged else selected) or selected
    done = done | want if unchanged else want

    error, sprites = _export_block(settings, blk, staging, want, procs, job)
    if job.cancel_event.is_set():
        shutil.rmtree(staging, ignore_errors=True)
        return {"cancelled": True}
    if error:
        with db.write() as c:
            c.execute("UPDATE sources SET status='error', error=?, updated_at=? WHERE id=?", (error[-2000:], now(), src["id"]))
        shutil.rmtree(staging, ignore_errors=True)
        return {"error": error}

    assets_dir = lib / "assets"
    blk_stem = PurePosixPath(src["key"]).stem
    counts = {"added": 0, "updated": 0, "same": 0}
    uids = []
    rows = []
    produced = []
    for rel, p in _list_images(staging):
        parts = rel.split("/")
        folder = "/".join(parts[:-1])
        if len(parts) == 2 and parts[0] in settings.image_types:
            folder = f"{NO_CONTAINER}/{parts[0]}/{blk_stem}"  # 没有容器路径的素材，按来源分开避免重名
        produced.append((folder, parts[-1], p))
    sprites |= category.sprite_names((folder, name) for folder, name, _p in produced)
    for folder, name, p in produced:
        cat = category.classify(folder, name, sprites)
        sniffed = None
        if cat == "other":  # 名字认不出的，看内容是不是序列帧
            sniffed = frames.sniff(p, name)
            if frames.is_seq(name, sniffed):
                cat = "seq"
        if category.unit_of(name, cat, sniffed) not in want:
            continue
        dest_rel = f"{folder}/{name}" if folder else name
        dest = assets_dir / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(dest))
        w, h = _image_size(dest)
        rows.append((dest_rel, folder, name, dest.stat().st_size, w, h, cat, sniffed))

    with db.write() as c:
        for dest_rel, folder, name, size, w, h, cat, sniffed in rows:
            uid = f"image:{dest_rel}"
            uids.append(uid)
            res = upsert_asset(
                c,
                uid,
                {
                    "kind": "image",
                    "name": name,
                    "folder": folder,
                    "ext": PurePosixPath(name).suffix.lower().lstrip("."),
                    "source_id": src["id"],
                    "file": dest_rel,
                    "size": size,
                    "width": w,
                    "height": h,
                    "category": cat,
                },
                version,
                ("size", "width", "height"),
            )
            counts[res] += 1
            if sniffed:  # 手动调过的格子不动
                c.execute(
                    "UPDATE assets SET frames=? WHERE uid=? AND COALESCE(json_extract(frames, '$.manual'), 0)=0", (sniffed, uid)
                )
        # 这个文件以前产出过、这次没有的素材 → 标记为已移除（这次没导出的种类不算）
        old = c.execute("SELECT id, uid, name, category, frames FROM assets WHERE source_id=? AND removed=0", (src["id"],)).fetchall()
        keep = set(uids)
        gone = [r["id"] for r in old if r["uid"] not in keep and category.unit_of(r["name"], r["category"], r["frames"]) in want]
        for i in range(0, len(gone), 500):
            chunk = gone[i:i + 500]
            c.execute(f"UPDATE assets SET removed=1 WHERE id IN ({','.join('?' * len(chunk))})", chunk)
        counts["removed"] = len(gone)
        c.execute(
            "UPDATE sources SET status='done', done_fingerprint=fingerprint, error=NULL, categories=?,"
            " asset_count=(SELECT COUNT(*) FROM assets WHERE source_id=? AND removed=0), updated_at=? WHERE id=?",
            (None if done == category.ALL else ",".join(category.shorten(done)), src["id"], now(), src["id"]),
        )
    shutil.rmtree(staging, ignore_errors=True)
    return counts


def run_images(job: Job, settings: Settings, db: Database, data_dir: Path, version: str, retry_errors: bool):
    cli = settings.animestudio_path
    if not cli.is_file():
        raise RuntimeError(f"找不到 AnimeStudio CLI：{cli}，请在设置里配置或一键下载")
    if settings.container_filter.strip():
        re.compile(settings.container_filter.strip())
    selected = selected_categories(settings)
    with db.write() as c:  # 多勾了种类：以前没导出过这些种类的文件要补上
        for r in c.execute("SELECT id, categories FROM sources WHERE kind='blk' AND status='done' AND categories IS NOT NULL").fetchall():
            if not selected <= done_categories(r):
                c.execute("UPDATE sources SET status='pending' WHERE id=?", (r["id"],))
    statuses = ("pending", "error") if retry_errors else ("pending",)
    todo = db.query(
        f"SELECT * FROM sources WHERE kind='blk' AND status IN ({','.join('?' * len(statuses))}) ORDER BY key",
        statuses,
    )
    job.set_phase(f"解包图片：{len(todo)} 个文件待处理", len(todo))
    stats = job.stats.setdefault("image", {"added": 0, "updated": 0, "removed": 0, "errors": 0})
    procs: set = set()
    lock = threading.Lock()

    def kill_all():
        for p in list(procs):
            try:
                p.kill()
            except Exception:  # noqa: BLE001
                pass

    job.on_cancel(kill_all)

    def work(src):
        if job.cancel_event.is_set():
            return src, {"cancelled": True}
        try:
            return src, process_block(job, settings, db, data_dir, src, version, procs)
        except Exception as e:  # noqa: BLE001
            with db.write() as c:
                c.execute("UPDATE sources SET status='error', error=? WHERE id=?", (str(e)[:2000], src["id"]))
            return src, {"error": str(e)}

    with ThreadPoolExecutor(max_workers=settings.workers) as pool:
        futures = [pool.submit(work, s) for s in todo]
        for fut in as_completed(futures):
            src, res = fut.result()
            if res.get("cancelled"):
                continue
            with lock:
                if "error" in res:
                    stats["errors"] += 1
                    job.info(f"失败 {src['key']}：{res['error'].splitlines()[-1] if res['error'] else ''}")
                else:
                    stats["added"] += res["added"]
                    stats["updated"] += res["updated"]
                    stats["removed"] += res.get("removed", 0)
            job.step(src["key"], error="error" in res)
    try:
        job.check()
        stats["removed"] += mark_orphans_removed(db, "image", selected)
        sniff_others(job, settings, db)
    finally:  # 中途取消时，已经解出来的图片也要归类
        category.regroup(db)
    shutil.rmtree(settings.library_path / "staging", ignore_errors=True)


def sniff_others(job: Job, settings: Settings, db: Database) -> None:
    """以前解出来、名字认不出种类的图，补看一次是不是序列帧。看过的会记下来，不再看。"""
    todo = db.query(
        "SELECT id, name, file FROM assets WHERE kind='image' AND removed=0 AND category='other' AND frames IS NULL"
        " AND width>=? AND height>=?",
        (frames.SEQ_MIN_SIDE, frames.SEQ_MIN_SIDE),
    )
    if not todo:
        return
    job.set_phase(f"从其他图片里找序列帧：{len(todo)} 张", len(todo))
    assets_dir = settings.library_path / "assets"

    def work(r):
        if job.cancel_event.is_set():
            return r, None
        try:
            return r, frames.sniff(assets_dir / r["file"], r["name"])
        except Exception:  # noqa: BLE001  文件丢了、读不了的先跳过，下次再看
            return r, None

    found = 0
    with ThreadPoolExecutor(max_workers=settings.workers) as pool:
        for r, saved in pool.map(work, todo):
            job.step(r["name"])
            if not saved:
                continue
            seq = frames.is_seq(r["name"], saved)
            found += seq
            with db.write() as c:
                c.execute("UPDATE assets SET frames=?, category=? WHERE id=?", (saved, "seq" if seq else "other", r["id"]))
    job.info(f"在其他图片里找到 {found} 张序列帧")
    job.check()


# 能清理的图片：游戏里还有（可以再解包），也没收藏
CLEANABLE = "removed=0 AND favorite=0 AND source_id IN (SELECT id FROM sources WHERE status<>'removed')"


def run_clean(job: Job, settings: Settings, drop: frozenset[str]):
    """删掉这些小类的图片文件。标签和备注留在库里，再解包时恢复。"""
    db = get_db(settings.library_path)
    rows = db.query(f"SELECT id, name, category, frames, file, size FROM assets WHERE kind='image' AND {CLEANABLE}")
    rows = [r for r in rows if category.unit_of(r["name"], r["category"], r["frames"]) in drop]
    job.set_phase(f"删除 {len(rows)} 张图片", len(rows))
    with db.write() as c:  # 先记下这些要重新导出，中途停掉也不会漏
        sources = c.execute("SELECT id, categories FROM sources WHERE kind='blk'").fetchall()
        c.executemany(
            "UPDATE sources SET categories=? WHERE id=?",
            [(",".join(category.shorten(done_categories(s) - drop)), s["id"]) for s in sources],
        )
    freed = 0
    try:
        for i in range(0, len(rows), 1000):
            job.check()
            gone = []
            for r in rows[i:i + 1000]:
                try:
                    (settings.library_path / "assets" / r["file"]).unlink(missing_ok=True)
                except OSError as e:  # 文件正被占用，留着下次再删
                    job.info(f"没删掉 {r['file']}：{e}")
                    job.step(error=True)
                    continue
                gone.append((r["id"],))
                freed += r["size"] or 0
                job.step()
            with db.write() as c:
                c.executemany("UPDATE assets SET removed=2, updated_at=datetime('now') WHERE id=?", gone)
    finally:
        category.regroup(db)
        job.set_phase(f"腾出了 {freed / 2**30:.1f} GB")


# ---------------------------------------------------------------- 音频

def pck_priority(key: str) -> int:
    name = PurePosixPath(key).stem.lower()
    if name.startswith("hotfix"):
        return 2
    if name.startswith("patch"):
        return 1
    return 0


def run_audio(job: Job, settings: Settings, db: Database, data_dir: Path, version: str, retry_errors: bool):
    statuses = ("pending", "error") if retry_errors else ("pending",)
    todo = db.query(
        f"SELECT * FROM sources WHERE kind='pck' AND status IN ({','.join('?' * len(statuses))})",
        statuses,
    )
    todo = sorted(todo, key=lambda s: (pck_priority(s["key"]), s["key"]))
    job.set_phase(f"索引音频：{len(todo)} 个音频包待处理", len(todo))
    stats = job.stats.setdefault("audio", {"added": 0, "updated": 0, "removed": 0, "errors": 0})
    prio_cache = {r["id"]: pck_priority(r["key"]) for r in db.query("SELECT id, key FROM sources WHERE kind='pck'")}
    removed_sources = {r["id"] for r in db.query("SELECT id FROM sources WHERE kind='pck' AND status='removed'")}
    for src in todo:
        job.check()
        path = data_dir / src["location"] / src["key"]
        try:
            entries = akpk.scan_pck(str(path))
        except Exception as e:  # noqa: BLE001
            with db.write() as c:
                c.execute("UPDATE sources SET status='error', error=? WHERE id=?", (str(e)[:2000], src["id"]))
            stats["errors"] += 1
            job.info(f"失败 {src['key']}：{e}")
            job.step(src["key"], error=True)
            continue
        my_prio = pck_priority(src["key"])
        stem = PurePosixPath(src["key"]).stem
        uids = set()
        with db.write() as c:
            for e in entries:
                if e.size <= 0:
                    continue
                uid = f"audio:{e.lang}:{e.wem_id}"
                if uid in uids:
                    continue
                uids.add(uid)
                row = c.execute("SELECT id, source_id, folder FROM assets WHERE uid=?", (uid,)).fetchone()
                if row and row["source_id"] != src["id"] and row["source_id"] not in removed_sources:
                    if prio_cache.get(row["source_id"], 0) > my_prio:
                        continue  # 已被热更包覆盖，不用旧包的数据替换
                values = {
                    "kind": "audio",
                    "name": str(e.wem_id),
                    "ext": "wem",
                    "source_id": src["id"],
                    "wem_id": _signed64(e.wem_id),
                    "bank_id": _signed64(e.bank_id),
                    "lang": e.lang,
                    "offset": e.offset,
                    "length": e.size,
                    "size": e.size,
                }
                if not row:
                    values["folder"] = f"{lang_display(e.lang)}/{stem}"
                res = upsert_asset(c, uid, values, version, ("length",))
                if res != "same":
                    stats[res] += 1
            old = c.execute("SELECT id, uid FROM assets WHERE source_id=? AND removed=0", (src["id"],)).fetchall()
            gone = [r["id"] for r in old if r["uid"] not in uids]
            for i in range(0, len(gone), 500):
                chunk = gone[i:i + 500]
                c.execute(f"UPDATE assets SET removed=1 WHERE id IN ({','.join('?' * len(chunk))})", chunk)
            stats["removed"] += len(gone)
            c.execute(
                "UPDATE sources SET status='done', done_fingerprint=fingerprint, error=NULL, asset_count=?, updated_at=? WHERE id=?",
                (len(uids), now(), src["id"]),
            )
        job.step(src["key"])
    stats["removed"] += mark_orphans_removed(db, "audio")
    voices.update(db)


# ---------------------------------------------------------------- 视频

def run_video(job: Job, settings: Settings, db: Database, data_dir: Path, version: str, retry_errors: bool):
    """视频只建索引：读取分辨率、时长等信息，不解密不转码，导出时复制原始 .usm。"""
    statuses = ("pending", "error") if retry_errors else ("pending",)
    todo = db.query(
        f"SELECT * FROM sources WHERE kind='usm' AND status IN ({','.join('?' * len(statuses))}) ORDER BY key",
        statuses,
    )
    job.set_phase(f"索引视频：{len(todo)} 个文件待处理", len(todo))
    stats = job.stats.setdefault("video", {"added": 0, "updated": 0, "removed": 0, "errors": 0})
    for src in todo:
        job.check()
        path = data_dir / src["location"] / src["key"]
        try:
            info = usm.read_usm_info(str(path))
        except Exception as e:  # noqa: BLE001
            with db.write() as c:
                c.execute("UPDATE sources SET status='error', error=? WHERE id=?", (str(e)[:2000], src["id"]))
            stats["errors"] += 1
            job.step(src["key"], error=True)
            continue
        rel = PurePosixPath(src["key"])
        parts = rel.parent.parts[1:]  # 去掉开头的 Video
        folder = "/".join(parts)
        with db.write() as c:
            res = upsert_asset(
                c,
                f"video:{src['key']}",
                {
                    "kind": "video",
                    "name": rel.name,
                    "folder": folder,
                    "ext": "usm",
                    "source_id": src["id"],
                    "size": src["size"],
                    "width": info.width,
                    "height": info.height,
                    "duration": info.duration,
                },
                version,
                ("size",),
            )
            if res != "same":
                stats[res] += 1
            c.execute(
                "UPDATE sources SET status='done', done_fingerprint=fingerprint, error=NULL, asset_count=1, updated_at=? WHERE id=?",
                (now(), src["id"]),
            )
        job.step(src["key"])
    stats["removed"] += mark_orphans_removed(db, "video")
    videos.update(db)


# ---------------------------------------------------------------- 入口

def run_unpack(job: Job, settings: Settings, kinds: list[str], retry_errors: bool = True):
    data_dir = gamefs.find_data_dir(settings.game_dir)
    if not data_dir:
        raise RuntimeError("找不到游戏数据目录，请在设置里检查游戏路径")
    db = get_db(settings.library_path)
    version = current_version(data_dir)
    job.info(f"游戏数据目录：{data_dir}，版本：{version}")
    with db.write() as c:
        if not c.execute("SELECT value FROM meta WHERE key='baseline_version'").fetchone():
            c.execute("INSERT INTO meta(key, value) VALUES ('baseline_version', ?)", (version,))
        run_id = c.execute("INSERT INTO runs(version, kinds, status) VALUES (?,?, 'running')", (version, ",".join(kinds))).lastrowid
    try:
        job.set_phase("扫描游戏文件…")
        if "image" in kinds:
            files = gamefs.list_game_files(data_dir, "blk")
            s = sync_sources(db, files, "blk", version)
            job.info(f".blk 共 {s['files']} 个：新增 {s['added']}，变化 {s['changed']}，移除 {s['removed']}，待处理 {s['pending']}")
            job.stats["blk_scan"] = s
        if "audio" in kinds:
            files = gamefs.list_game_files(data_dir, "pck")
            s = sync_sources(db, files, "pck", version)
            job.info(f".pck 共 {s['files']} 个：新增 {s['added']}，变化 {s['changed']}，移除 {s['removed']}，待处理 {s['pending']}")
            job.stats["pck_scan"] = s
        if "video" in kinds:
            files = gamefs.list_game_files(data_dir, "usm")
            s = sync_sources(db, files, "usm", version)
            job.info(f".usm 共 {s['files']} 个：新增 {s['added']}，变化 {s['changed']}，移除 {s['removed']}，待处理 {s['pending']}")
            job.stats["usm_scan"] = s
        job.check()
        if "video" in kinds:  # 视频只读文件头，很快
            run_video(job, settings, db, data_dir, version, retry_errors)
        if "audio" in kinds:  # 音频只读索引，很快，先做
            run_audio(job, settings, db, data_dir, version, retry_errors)
        if "image" in kinds:
            run_images(job, settings, db, data_dir, version, retry_errors)
        if "model" in kinds:
            models.run(job, settings, data_dir)
            category.regroup(db)  # 模型的贴图可能有变化
        status = "cancelled" if job.cancel_event.is_set() else "done"
    except Exception:
        status = "cancelled" if job.cancel_event.is_set() else "error"
        raise
    finally:
        totals = {"added": 0, "updated": 0, "removed": 0, "errors": 0}
        for k in ("image", "audio", "video", "model"):
            for f in totals:
                totals[f] += job.stats.get(k, {}).get(f, 0)
        with db.write() as c:
            c.execute(
                "UPDATE runs SET finished_at=datetime('now'), added=?, updated=?, removed=?, errors=?, status=? WHERE id=?",
                (totals["added"], totals["updated"], totals["removed"], totals["errors"], status, run_id),
            )
        job.info(f"完成：新增 {totals['added']}，更新 {totals['updated']}，移除 {totals['removed']}，失败 {totals['errors']}")
