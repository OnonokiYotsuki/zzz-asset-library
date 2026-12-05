"""HTTP 接口 + 前端静态页面。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, category, frames, gamefs, media, models, tools, unpack, videos, voices
from . import settings as settings_mod
from .category import TOPIC_ORDER
from .db import get_db
from .jobs import jobs
from .roles import ROLES

app = FastAPI(title="ZZZ 素材库", version=__version__)
KIND_SOURCE = {"image": "blk", "audio": "pck", "video": "usm"}
WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"


def S():
    return settings_mod.load()


def DB():
    return get_db(S().library_path)


@app.exception_handler(media.MediaError)
async def media_error(_req, exc: media.MediaError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


# ------------------------------------------------------------------ 设置

@app.get("/api/settings")
def get_settings():
    return settings_mod.as_dict()


@app.put("/api/settings")
def put_settings(data: dict = Body(...)):
    if jobs.busy() and data.get("library_dir") not in (None, S().library_dir):
        raise HTTPException(409, "任务运行中，不能修改素材库目录")
    settings_mod.save(data)
    return settings_mod.as_dict()


@app.get("/api/settings/check")
def check_settings():
    s = S()
    data_dir = gamefs.find_data_dir(s.game_dir)
    game = {"ok": bool(data_dir), "message": str(data_dir) if data_dir else "没找到 ZenlessZoneZero_Data/StreamingAssets"}
    version = unpack.current_version(data_dir)
    lib_ok, lib_msg = True, str(s.library_path)
    try:
        s.library_path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        lib_ok, lib_msg = False, str(e)
    a_ok, a_msg = tools.check_animestudio(s.animestudio_path)
    v_ok, v_msg = tools.check_vgmstream(s.vgmstream_path)
    h_ok, h_msg = tools.check_hoyo_usm(s.hoyo_usm_command())
    f_ok, f_msg = tools.check_ffmpeg(s.ffmpeg_path)
    return {
        "game": game,
        "version": version,
        "library": {"ok": lib_ok, "message": lib_msg},
        "export": {"ok": True, "message": str(s.export_path)},
        "animestudio": {"ok": a_ok, "message": a_msg},
        "vgmstream": {"ok": v_ok, "message": v_msg},
        "hoyo_usm": {"ok": h_ok, "message": h_msg},
        "ffmpeg": {"ok": f_ok, "message": f_msg},
    }


@app.post("/api/tools/install")
def install_tools(data: dict = Body(...)):
    want = data.get("tools", [])
    ids = [t for t in want if t in tools.TOOLS]
    hoyo = "hoyo_usm" in want
    names = "voices" in want
    if not ids and not hoyo and not names:
        raise HTTPException(400, "没有选择工具")

    def run(j):
        if ids:
            tools.install(j, ids)
        if hoyo:
            tools.install_hoyo_usm(j)
        if names:
            voices.install(j, DB())

    try:
        job = jobs.start("tools", "安装工具", run)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return job.to_dict()


@app.get("/api/usage")
def get_usage():
    """各类内容占多大。图片存在素材库里，音频和视频在游戏文件里。"""
    rows = DB().query("SELECT kind, category, COUNT(*) files, SUM(size) size FROM assets WHERE removed<2 GROUP BY kind, category ORDER BY size DESC")
    return [dict(r) for r in rows]


@app.get("/api/image-types")
def image_types():
    """解包时能选的图片种类和小类，以及已经解出来的各占多大、清理能腾出多少。"""
    out = {cat: [{"id": u, "size": 0, "free": 0} for u in units] for cat, units in category.UNITS.items()}
    by_id = {t["id"]: t for types in out.values() for t in types}
    for r in DB().query(
        f"SELECT name, category, MAX(frames) frames, SUM(size) size, SUM(CASE WHEN {unpack.CLEANABLE} THEN size ELSE 0 END) free"
        " FROM assets WHERE kind='image' AND removed=0 GROUP BY category, name"
    ):
        t = by_id[category.unit_of(r["name"], r["category"], r["frames"])]
        t["size"] += r["size"]
        t["free"] += r["free"]
    return out


@app.get("/api/cache")
def get_cache():
    return media.cache_usage(S())


@app.post("/api/cache/clear")
def clear_cache(data: dict = Body(...)):
    keys = [k for k in media.CACHES if k in data.get("keys", [])]
    if not keys:
        raise HTTPException(400, "没有选择要清理的缓存")
    if jobs.busy():
        raise HTTPException(409, "任务运行中，请等它结束再清理")
    media.clear_cache(S(), keys)
    return media.cache_usage(S())


# ------------------------------------------------------------------ 任务

@app.get("/api/job")
def get_job():
    return jobs.current.to_dict() if jobs.current else None


@app.post("/api/job/clean")
def start_clean(data: dict = Body(...)):
    """删掉 drop 里的图片，以后只解包 keep 里的。"""
    drop = category.expand(data.get("drop", []))
    keep = category.expand(data.get("keep", [])) - drop
    if not drop or not keep:
        raise HTTPException(400, "至少要留下一种图片")
    if jobs.busy():
        raise HTTPException(409, "已有任务在运行")
    s = settings_mod.save({"image_categories": category.shorten(keep)})
    try:
        return jobs.start("unpack", "清理", lambda j: unpack.run_clean(j, s, drop)).to_dict()
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@app.post("/api/job/unpack")
def start_unpack(data: dict = Body(default={})):
    kinds = [k for k in data.get("kinds", ["image", "audio", "video"]) if k in KIND_SOURCE or k == "model"]
    if not kinds:
        raise HTTPException(400, "请至少选择一种素材")
    s = S()
    if "image" in kinds and "categories" in data:
        cats = category.shorten(category.expand(data["categories"]))
        if not cats:
            raise HTTPException(400, "请至少选择一种图片")
        if not jobs.busy():
            s = settings_mod.save({"image_categories": cats})
    retry = bool(data.get("retry_errors", True))
    if data.get("force") and not jobs.busy():
        if "model" in kinds:
            media.clear_cache(s, ["models"])
        with DB().write() as c:
            for k in KIND_SOURCE.keys() & set(kinds):
                c.execute(
                    "UPDATE sources SET status='pending', done_fingerprint=NULL WHERE kind=? AND status<>'removed'", (KIND_SOURCE[k],)
                )
    try:
        job = jobs.start("unpack", "解包", lambda j: unpack.run_unpack(j, s, kinds, retry))
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return job.to_dict()


@app.post("/api/job/cancel")
def cancel_job():
    if jobs.busy():
        jobs.current.cancel()
    return get_job()


@app.get("/api/sources/summary")
def sources_summary():
    db = DB()
    rows = db.query("SELECT kind, status, COUNT(*) n FROM sources GROUP BY kind, status")
    out: dict = {}
    for r in rows:
        out.setdefault(r["kind"], {})[r["status"]] = r["n"]
    errors = [dict(r) for r in db.query("SELECT key, error FROM sources WHERE status='error' ORDER BY key LIMIT 50")]
    runs = [dict(r) for r in db.query("SELECT * FROM runs ORDER BY id DESC LIMIT 10")]
    return {"counts": out, "errors": errors, "runs": runs}


# ------------------------------------------------------------------ 素材

def _tags_for(db, ids: list[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {i: [] for i in ids}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for r in db.query(
            f"SELECT at.asset_id, t.id, t.name, t.color FROM asset_tags at JOIN tags t ON t.id=at.tag_id"
            f" WHERE at.asset_id IN ({','.join('?' * len(chunk))}) ORDER BY t.name",
            chunk,
        ):
            out[r["asset_id"]].append({"id": r["id"], "name": r["name"], "color": r["color"]})
    return out


LANG_WHERE = " AND lang IN (?, 'sfx')"  # 只看一种语言的语音，音效不分语言
LANG_ORDER = ("chinese(prc)", "english(en)", "japanese(jp)", "korean(kr)")


def _langs_for(db, titles: list[str]) -> dict[str, dict[str, int]]:
    """同一句台词各种语言的版本：{台词名: {语言: id}}。台词名在每种语言里都是唯一的。"""
    out: dict = {}
    for i in range(0, len(titles), 500):
        chunk = titles[i:i + 500]
        for r in db.query(
            f"SELECT id, lang, title FROM assets WHERE kind='audio' AND removed=0 AND title IS NOT NULL"
            f" AND title IN ({','.join('?' * len(chunk))})",
            chunk,
        ):
            out.setdefault(r["title"], {})[r["lang"]] = r["id"]
    rank = {l: n for n, l in enumerate(LANG_ORDER)}
    return {t: dict(sorted(v.items(), key=lambda x: rank.get(x[0], 99))) for t, v in out.items()}


ASSET_FIELDS = (
    "id, kind, name, folder, ext, file, wem_id, bank_id, lang, size, width, height,"
    " first_version, updated_version, removed, favorite, note, source_id, duration, category, topic, group_id, frames, role, title, speaker, text"
)


def _unsigned(v):
    """数据库里存的是有符号 64 位，还原成 Wwise 的无符号 ID。"""
    return v + (1 << 64) if isinstance(v, int) and v < 0 else v


def _asset_dict(row) -> dict:
    a = dict(row)
    a["wem_id"] = _unsigned(a["wem_id"])
    a["bank_id"] = _unsigned(a["bank_id"])
    a["speaker"] = voices.ROLE_NAMES.get(a["role"]) or a["speaker"]
    # 手动改过格子的序列帧，前端用它让缩略图的缓存失效
    saved = json.loads(a["frames"] or "{}")
    a["frames"] = "_".join(map(str, saved["grid"])) if saved.get("manual") else ""
    return a


def _filters(kind, q, folder, tag, fav, new_in, updated_in, removed, category="", topic="", merge=False, role="", lang=""):
    where, params = ["kind=?"], [kind]
    where.append("removed=1" if removed else "removed=0")
    if kind == "audio" and lang:
        where.append(LANG_WHERE[5:])
        params.append(lang)
    if category:
        where.append("category=?")
        params.append(category)
    if topic:
        where.append("(topic=? OR topic LIKE ?)")
        params += [topic, topic + "/%"]
    if role:
        where.append("role=?")
        params.append(role)
    if q:
        for word in q.split():
            like = f"%{word}%"
            cols = ["name", "folder", "note", "title"] + (["text"] if kind == "audio" else [])
            where.append("(" + " OR ".join(f"{c} LIKE ?" for c in cols) + ")")
            params += [like] * len(cols)
    if folder:
        where.append("(folder=? OR folder LIKE ?)")
        params += [folder, folder.rstrip("/") + "/%"]
    if tag:
        where.append("id IN (SELECT asset_id FROM asset_tags WHERE tag_id=?)")
        params.append(tag)
    if fav:
        where.append("favorite=1")
    if new_in:
        where.append("first_version=?")
        params.append(new_in)
    if updated_in:
        where.append("updated_version=? AND first_version<>?")
        params += [updated_in, updated_in]
    cond = " AND ".join(where)
    if merge and kind == "image" and not (q or folder or tag or fav or new_in or updated_in):
        cond += " AND (group_id IS NULL OR group_id=id)"  # 同一组的种类和小类都一样，只看代表图就行
    elif merge and kind == "image":
        # 同一组只留一张：优先代表图；代表图不符合条件时，留符合条件里最大的
        cond = (
            "id IN (SELECT id FROM (SELECT id, MAX(COALESCE(group_id=id, 1)*1e12 + COALESCE(width*height, 0))"
            f" FROM assets WHERE {cond} GROUP BY COALESCE(group_id, id)))"
        )
    return cond, params


SORTS = {
    "name": "name COLLATE NOCASE, id",
    "folder": "folder, name COLLATE NOCASE",
    "newest": "id DESC",
    "size": "size DESC",
    "area": "(COALESCE(width,0)*COALESCE(height,0)) DESC",
}


def _order(kind: str, sort: str, topic: str = "", role: str = "") -> str:
    if kind == "audio" and sort in ("folder", "name"):
        # 有名字的按名字排；去掉说话人，同一段对话才会按先后顺序排在一起
        return f"{'folder, ' if sort == 'folder' and not topic else ''}title IS NULL, replace(title, '_' || speaker || '_', '_') COLLATE NOCASE, wem_id"
    if role and not topic and sort == "folder":
        # 一个角色的图：先立绘、头像，再其他界面图，最后是贴图
        return "category<>'ui', topic<>'role/全身立绘', topic NOT LIKE 'role/%', category, topic, name COLLATE NOCASE, id"
    # 同一段剧情的图散在很多目录里，按名字排才是剧情顺序
    return SORTS["name"] if topic and sort == "folder" else SORTS.get(sort, SORTS["folder"])


@app.get("/api/assets")
def list_assets(
    kind: str = "image",
    q: str = "",
    folder: str = "",
    tag: int | None = None,
    fav: bool = False,
    new_in: str = "",
    updated_in: str = "",
    removed: bool = False,
    category: str = "",
    topic: str = "",
    role: str = "",
    lang: str = "",
    merge: bool = False,
    sort: str = "folder",
    offset: int = 0,
    limit: int = Query(100, le=500),
):
    db = DB()
    where, params = _filters(kind, q, folder, tag, fav, new_in, updated_in, removed, category, topic, merge, role, lang)
    total = db.one(f"SELECT COUNT(*) n FROM assets WHERE {where}", params)["n"]
    rows = db.query(
        f"SELECT {ASSET_FIELDS} FROM assets WHERE {where} ORDER BY {_order(kind, sort, topic, role)} LIMIT ? OFFSET ?",
        (*params, limit, offset),
    )
    s = S()
    items = [_asset_dict(r) for r in rows]
    tags = _tags_for(db, [i["id"] for i in items])
    groups = [i["group_id"] for i in items if i["group_id"]] if merge else []
    sizes = {
        r["group_id"]: r["n"]
        for r in db.query(
            f"SELECT group_id, COUNT(DISTINCT name) n FROM assets WHERE group_id IN ({','.join('?' * len(groups))}) GROUP BY group_id",
            groups,
        )
    }
    langs = _langs_for(db, [i["title"] for i in items if i["kind"] == "audio" and i["title"]])
    for i in items:
        i["tags"] = tags[i["id"]]
        if i["kind"] == "audio" and i["title"]:
            i["langs"] = langs.get(i["title"], {})
        i["sizes"] = sizes.get(i["group_id"], 1)  # 有几种大小
        model = models.owner(s.library_path, i) if merge else None
        if model:
            thumb = models.thumb_file(s, model)
            i["model"] = {"name": model, "thumb": int(thumb.stat().st_mtime) if thumb.is_file() else 0}
    return {"total": total, "items": items}


@app.get("/api/assets/ids")
def list_asset_ids(
    kind: str = "image",
    q: str = "",
    folder: str = "",
    tag: int | None = None,
    fav: bool = False,
    new_in: str = "",
    updated_in: str = "",
    removed: bool = False,
    category: str = "",
    topic: str = "",
    role: str = "",
    lang: str = "",
    merge: bool = False,
):
    """当前筛选条件下的全部 id，用于“全选”。"""
    where, params = _filters(kind, q, folder, tag, fav, new_in, updated_in, removed, category, topic, merge, role, lang)
    return [r["id"] for r in DB().query(f"SELECT id FROM assets WHERE {where} LIMIT 200000", params)]


@app.get("/api/folders")
def folders(kind: str = "image", category: str = "", topic: str = "", role: str = "", lang: str = ""):
    where, params = _filters(kind, "", "", None, False, "", "", False, category, topic, role=role, lang=lang)
    rows = DB().query(f"SELECT folder, COUNT(*) n FROM assets WHERE {where} GROUP BY folder", params)
    return [{"path": r["folder"], "count": r["n"]} for r in rows]


def _topic_rank(topic: str) -> int:
    """按规则里的顺序；“其他”不在规则里，排最后。"""
    return TOPIC_ORDER.get(topic, TOPIC_ORDER.get(topic.split("/")[0], len(TOPIC_ORDER)))


@app.get("/api/stats")
def stats(kind: str = "image", merge: bool = False, role: str = "", lang: str = ""):
    db = DB()
    counts = {r["kind"]: r["n"] for r in db.query("SELECT kind, COUNT(*) n FROM assets WHERE removed=0 GROUP BY kind")}
    baseline = db.one("SELECT value FROM meta WHERE key='baseline_version'")
    versions = [
        {"version": r["v"], "added": r["n"]}
        for r in db.query(
            "SELECT first_version v, COUNT(*) n FROM assets WHERE kind=? GROUP BY first_version ORDER BY first_version DESC", (kind,)
        )
    ]
    favs = db.one("SELECT COUNT(*) n FROM assets WHERE favorite=1 AND removed=0 AND kind=?", (kind,))["n"]
    categories: dict = {}
    topics: dict = {}
    for r in db.query(
        f"SELECT category, topic, {'SUM(COALESCE(group_id=id, 1))' if merge else 'COUNT(*)'} n"
        f" FROM assets WHERE kind=? AND removed=0 AND category IS NOT NULL{' AND role=?' if role else ''}"
        f"{LANG_WHERE if kind == 'audio' and lang else ''}"
        " GROUP BY category, topic",
        (kind, *([role] if role else []), *([lang] if kind == "audio" and lang else [])),
    ):
        categories[r["category"]] = categories.get(r["category"], 0) + r["n"]
        if r["topic"]:
            topics.setdefault(r["category"], {})[r["topic"]] = r["n"]

    rules = {"video": videos.RULES, "audio": voices.RULES}.get(kind)

    def rank(cat: str, topic: str):
        return rules.rank(cat, topic) if rules else _topic_rank(topic)

    # 没选来解包、也没有图片的小类，界面上显示成灰色。“角色模型”是从“角色”里分出来的
    missing: list = []
    if kind == "image" and not role:
        chosen = category.expand(S().image_categories)
        have = {f"{cat}/{t.split('/')[0].removesuffix('模型').strip()}" for cat, ts in topics.items() for t in ts}
        missing = [u for units in category.UNITS.values() for u in units if u not in chosen and u not in have]
    topics = {cat: dict(sorted(t.items(), key=lambda x: rank(cat, x[0]))) for cat, t in topics.items()}
    if rules:  # 视频和音频的种类直接按这个顺序显示
        categories = dict(sorted(categories.items(), key=lambda x: rank(x[0], next(iter(topics[x[0]])))))
    return {
        "counts": counts,
        "categories": categories,
        "topics": topics,
        "missing": missing,
        "favorites": favs,
        "baseline": baseline["value"] if baseline else None,
        "versions": versions,
        "library": str(S().library_path),
    }


@app.get("/api/roles")
def list_roles(kind: str = "image"):
    """素材库里有图（或语音）的角色，附一张头像。"""
    db = DB()
    counts = {r["role"]: r["n"] for r in db.query(
        "SELECT role, COUNT(*) n FROM assets WHERE role IS NOT NULL AND kind=? AND removed=0"
        " AND (group_id IS NULL OR group_id=id) GROUP BY role", (kind,)
    )}
    icons = {r["name"]: {"id": r["id"], "size": r["size"]} for r in db.query(
        "SELECT name, id, size FROM assets WHERE role IS NOT NULL AND kind='image' AND removed=0"
        " AND (name LIKE 'IconRoleCircle%' OR name LIKE 'IconRoleGeneral%')"
    )}
    general = {"belle": "Bell", "wise": "Wise"}  # 主角没有圆形头像
    return [
        {
            "id": r.id, "name": r.name, "codes": r.codes, "rank": r.rank, "element": r.element, "job": r.job, "n": counts[r.id],
            "icon": icons.get(f"IconRoleCircle{r.icon:02}.png") or icons.get(f"IconRoleGeneral{general.get(r.id)}.png"),
        }
        for r in ROLES if r.id in counts
    ]


def _get_asset(asset_id: int):
    row = DB().one("SELECT * FROM assets WHERE id=?", (asset_id,))
    if not row:
        raise HTTPException(404, "素材不存在")
    return row


@app.get("/api/assets/{asset_id}")
def get_asset(asset_id: int):
    db = DB()
    a = _asset_dict(_get_asset(asset_id))
    src = db.one("SELECT key, location, first_version, updated_version FROM sources WHERE id=?", (a["source_id"],))
    a["source"] = dict(src) if src else None
    a["tags"] = _tags_for(db, [asset_id])[asset_id]
    a["versions"] = [
        dict(r)
        for r in db.query(
            "SELECT MIN(id) id, name, folder, width, height, size FROM assets WHERE group_id=? AND removed=0"
            " GROUP BY name, width, height, size"
            " ORDER BY CASE WHEN category='model' THEN name END, CASE topic WHEN 'role/意象影画' THEN name END DESC, width*height DESC, id",
            (a["group_id"],),
        )
    ]
    a["export_name"] = media.export_name(a, ".mp4" if a["kind"] == "video" and S().hoyo_usm_command() else "")
    a["video_playable"] = bool(S().hoyo_usm_command())
    a["model"] = models.owner(S().library_path, a)
    return a


@app.patch("/api/assets/{asset_id}")
def patch_asset(asset_id: int, data: dict = Body(...)):
    _get_asset(asset_id)
    sets, params = [], []
    if "favorite" in data:
        sets.append("favorite=?")
        params.append(1 if data["favorite"] else 0)
    if "note" in data:
        sets.append("note=?")
        params.append(str(data["note"])[:500])
    if sets:
        with DB().write() as c:
            c.execute(f"UPDATE assets SET {','.join(sets)} WHERE id=?", (*params, asset_id))
    return get_asset(asset_id)


@app.post("/api/assets/batch")
def batch_assets(data: dict = Body(...)):
    """批量：收藏/取消收藏、加标签、去标签。"""
    ids = [int(i) for i in data.get("ids", [])]
    if not ids:
        raise HTTPException(400, "没有选择素材")
    db = DB()
    with db.write() as c:
        add_ids = []
        for name in data.get("add_tags", []):
            name = str(name).strip()
            if not name:
                continue
            c.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (name,))
            add_ids.append(c.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()["id"])
        add_ids += [int(t) for t in data.get("add_tag_ids", [])]
        for tid in add_ids:
            c.executemany("INSERT OR IGNORE INTO asset_tags(asset_id, tag_id) VALUES (?,?)", [(i, tid) for i in ids])
        for tid in data.get("remove_tag_ids", []):
            c.executemany("DELETE FROM asset_tags WHERE asset_id=? AND tag_id=?", [(i, int(tid)) for i in ids])
        if "favorite" in data:
            for k in range(0, len(ids), 500):
                chunk = ids[k:k + 500]
                c.execute(
                    f"UPDATE assets SET favorite=? WHERE id IN ({','.join('?' * len(chunk))})",
                    (1 if data["favorite"] else 0, *chunk),
                )
    return {"ok": True, "count": len(ids)}


@app.get("/api/assets/{asset_id}/thumb")
def asset_thumb(asset_id: int):
    a = _get_asset(asset_id)
    if a["kind"] == "audio":
        raise HTTPException(400, "音频没有缩略图")
    path = media.video_thumbnail(S(), DB(), a) if a["kind"] == "video" else media.thumbnail(S(), a)
    return FileResponse(path, headers={"Cache-Control": "max-age=31536000, immutable"})


@app.get("/api/assets/{asset_id}/wide")
def asset_wide(asset_id: int):
    """横图的清晰缩略图。"""
    a = _get_asset(asset_id)
    if a["kind"] != "image":
        raise HTTPException(400, "只有图片有这种缩略图")
    return FileResponse(media.thumbnail(S(), a, wide=True), headers={"Cache-Control": "max-age=31536000, immutable"})


def _get_frames_asset(asset_id: int):
    a = _get_asset(asset_id)
    if a["category"] != "seq":
        raise HTTPException(400, "不是序列帧")
    return a


@app.get("/api/assets/{asset_id}/play")
def asset_play(asset_id: int):
    """列表里播放的缩略动图。"""
    path = media.animated_thumbnail(S(), DB(), _get_frames_asset(asset_id))
    return FileResponse(path, headers={"Cache-Control": "max-age=31536000, immutable"})


@app.get("/api/assets/{asset_id}/frames")
def get_frames(asset_id: int):
    grid = media.frame_grid(S(), DB(), _get_frames_asset(asset_id))
    return {
        "grid": grid and grid._asdict(),
        "fps": frames.default_fps(grid) if grid else 24,
        "ffmpeg": bool(media.find_ffmpeg(S())),
    }


@app.put("/api/assets/{asset_id}/frames")
def put_frames(asset_id: int, data: dict = Body(...)):
    """手动填写每帧的宽高和帧数；不填宽高就恢复自动识别。"""
    a = _get_frames_asset(asset_id)
    if data.get("w") and data.get("h"):
        grid = frames.manual(a["width"], a["height"], float(data["w"]), float(data["h"]), int(data.get("count") or 0), bool(data.get("flip")))
        media.save_frame_grid(DB(), a, grid, manual=True)
    else:
        with DB().write() as c:
            c.execute("UPDATE assets SET frames=NULL WHERE id=?", (asset_id,))
    return get_frames(asset_id)


@app.get("/api/assets/{asset_id}/video")
def asset_frames_video(asset_id: int, fps: int = Query(24, ge=1, le=60), fmt: Literal["mp4", "webp"] = "mp4"):
    """把序列帧下载成 mp4，或保留透明背景的 webp 动图。"""
    a = _get_frames_asset(asset_id)
    path = media.frames_video(S(), DB(), a, fps, fmt)
    return FileResponse(path, filename=media.export_name(a, f".{fmt}").split("/")[-1])


@app.get("/api/assets/{asset_id}/file")
def asset_file(asset_id: int, download: bool = False, raw: bool = False):
    a = _get_asset(asset_id)
    s = S()
    if a["kind"] == "image":
        path = media.image_file(s, a)
    elif a["kind"] == "video":
        if raw or not s.hoyo_usm_command():
            path = media.video_file(s, DB(), a)
            download = True  # 浏览器不能直接播放 .usm
        else:
            path = media.video_playable(s, DB(), a)
    else:
        path = media.decode_audio(s, DB(), a)
    name = media.export_name(a, ".mp4" if path.suffix == ".mp4" else "").split("/")[-1]
    return FileResponse(path, filename=name if download else None, content_disposition_type="attachment" if download else "inline")


@app.get("/api/assets/{asset_id}/models")
def asset_models(asset_id: int):
    """用到这张贴图的模型。"""
    return models.describe(S(), DB(), _get_asset(asset_id))


@app.get("/api/models/{model}/thumb")
def model_thumb(model: str):
    path = models.thumb_file(S(), model)
    if not path.is_file():
        raise HTTPException(404, "还没有封面")
    return FileResponse(path, headers={"Cache-Control": "max-age=31536000, immutable"})


@app.put("/api/models/{model}/thumb")
def put_model_thumb(model: str, data: bytes = Body(..., media_type="image/png", max_length=5_000_000)):
    models.save_thumb(S(), model, data)
    return {"ok": True}


@app.get("/api/models/{model}/{part}")
def model_part(model: str, part: str):
    return FileResponse(models.mesh_file(S(), model, part), media_type="text/plain")


# ------------------------------------------------------------------ 标签

@app.get("/api/tags")
def list_tags(kind: str = ""):
    cond = "AND a.kind=?" if kind else ""
    return [
        dict(r)
        for r in DB().query(
            "SELECT t.id, t.name, t.color, COUNT(a.id) n FROM tags t LEFT JOIN asset_tags at ON at.tag_id=t.id"
            f" LEFT JOIN assets a ON a.id=at.asset_id AND a.removed=0 {cond} GROUP BY t.id ORDER BY t.name",
            (kind,) if kind else (),
        )
    ]


@app.post("/api/tags")
def create_tag(data: dict = Body(...)):
    name = str(data.get("name", "")).strip()
    if not name:
        raise HTTPException(400, "标签名不能为空")
    with DB().write() as c:
        c.execute("INSERT OR IGNORE INTO tags(name, color) VALUES (?, ?)", (name, data.get("color") or "#f5c400"))
    return list_tags()


@app.patch("/api/tags/{tag_id}")
def update_tag(tag_id: int, data: dict = Body(...)):
    with DB().write() as c:
        if data.get("name"):
            try:
                c.execute("UPDATE tags SET name=? WHERE id=?", (str(data["name"]).strip(), tag_id))
            except Exception as e:  # noqa: BLE001
                raise HTTPException(409, "已有同名标签") from e
        if data.get("color"):
            c.execute("UPDATE tags SET color=? WHERE id=?", (data["color"], tag_id))
    return list_tags()


@app.delete("/api/tags/{tag_id}")
def delete_tag(tag_id: int):
    with DB().write() as c:
        c.execute("DELETE FROM tags WHERE id=?", (tag_id,))
    return list_tags()


# ------------------------------------------------------------------ 导出

def _assets_by_ids(ids: list[int]):
    db = DB()
    out = []
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        out += db.query(f"SELECT * FROM assets WHERE id IN ({','.join('?' * len(chunk))})", chunk)
    return out


def _seq_format(data: dict) -> str:
    seq = data.get("seq", "png")
    if seq not in ("png", "mp4", "webp"):
        raise HTTPException(400, "不支持的序列帧格式")
    return seq


def _with_textures(ids: list[int]) -> list[int]:
    """列表里一张模型卡片代表它的全部贴图，一起导出（完全一样的只留一张）。"""
    db, s = DB(), S()
    out: dict = {}
    for a in _assets_by_ids(ids):
        out[a["id"]] = None
        if a["group_id"] and models.owner(s.library_path, a):
            rows = db.query("SELECT MIN(id) id FROM assets WHERE group_id=? AND removed=0 GROUP BY name, width, height, size", (a["group_id"],))
            out.update((r["id"], None) for r in rows)
    return list(out)


@app.post("/api/export/folder")
def export_folder(data: dict = Body(...)):
    ids = [int(i) for i in data.get("ids", [])]
    if not ids:
        raise HTTPException(400, "没有选择素材")
    s = S()
    assets = _assets_by_ids(_with_textures(ids) if data.get("merge") else ids)
    seq = _seq_format(data)
    # 合成视频比复制文件慢得多，几个就放到后台
    if len(assets) <= (50 if seq == "png" else 10):
        return media.export_to_folder(s, DB(), assets, seq=seq)

    def run(job):
        job.set_phase(f"导出 {len(assets)} 个素材到 {s.export_path}", len(assets))
        res = media.export_to_folder(s, DB(), assets, progress=lambda: (job.check(), job.step()), seq=seq)
        job.stats["export"] = {"ok": res["ok"], "failed": len(res["failed"]), "target": res["target"]}
        job.info(f"导出完成：成功 {res['ok']}，失败 {len(res['failed'])}")

    try:
        job = jobs.start("export", "导出到文件夹", run)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return {"job": job.to_dict()}


@app.post("/api/export/zip")
def export_zip(data: dict = Body(...)):
    ids = [int(i) for i in data.get("ids", [])]
    if not ids:
        raise HTTPException(400, "没有选择素材")
    if data.get("merge"):
        ids = _with_textures(ids)
    if len(ids) > 5000:
        raise HTTPException(400, "一次最多打包 5000 个，请用“导出到文件夹”")
    path, res = media.export_zip(S(), DB(), _assets_by_ids(ids), seq=_seq_format(data))
    if res["ok"] == 0:
        raise HTTPException(422, "全部导出失败：" + (res["failed"][0]["error"] if res["failed"] else ""))
    return FileResponse(path, filename="zzz_assets.zip", headers={"X-Export-Failed": str(len(res["failed"]))})


@app.post("/api/open-folder")
def open_folder(data: dict = Body(...)):
    """在资源管理器里打开导出目录或素材所在目录（仅 Windows）。"""
    s = S()
    which = data.get("which", "export")
    if which == "export":
        p = s.export_path
    elif which == "asset":
        a = _get_asset(int(data["id"]))
        if a["kind"] == "image":
            p = media.image_file(s, a)
        elif a["kind"] == "video":
            p = media.video_file(s, DB(), a)
        else:
            p = s.export_path
    else:
        p = s.library_path
    p.mkdir(parents=True, exist_ok=True) if which != "asset" else None
    if os.name == "nt":
        import subprocess

        if p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            os.startfile(str(p))  # noqa: S606
    return {"path": str(p)}


# ------------------------------------------------------------------ 前端

if WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = WEB_DIST / path
        if path and f.is_file() and WEB_DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})
else:

    @app.get("/", include_in_schema=False)
    def no_web():
        return JSONResponse({"detail": "前端还没构建：请在 web 目录运行 npm install && npm run build"}, status_code=503)
