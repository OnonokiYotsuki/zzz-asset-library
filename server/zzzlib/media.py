"""缩略图、音频解码（按需 + 缓存）和导出。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from . import frames, gamefs, tools
from .db import Database
from .settings import Settings

THUMB_SIZE = 320
_decode_locks: dict[str, threading.Lock] = {}
_decode_guard = threading.Lock()


class MediaError(RuntimeError):
    pass


CACHES = {"thumbs": "缩略图", "video": "视频", "audio": "音频", "models": "3D 模型", "zips": "导出的压缩包"}


def cache_usage(settings: Settings) -> list[dict]:
    out = []
    for key, name in CACHES.items():
        root = settings.library_path / "cache" / key
        sizes = []
        for e in os.scandir(root) if root.is_dir() else ():
            try:
                if e.is_file():
                    sizes.append(e.stat().st_size)
                else:
                    sizes += [p.stat().st_size for p in Path(e.path).rglob("*") if p.is_file()]
            except OSError:
                pass  # 统计时刚好被删掉
        out.append({"key": key, "name": name, "files": len(sizes), "size": sum(sizes)})
    return out


def clear_cache(settings: Settings, keys: list[str]) -> None:
    """清掉缓存，正在使用的文件跳过。这些文件用到时都会重新生成。"""
    for key in keys:
        root = settings.library_path / "cache" / key
        for e in list(os.scandir(root)) if root.is_dir() else ():
            try:
                if e.is_file():
                    os.unlink(e.path)
                elif time.time() - e.stat().st_mtime > 3600:  # 较新的文件夹可能正在转换视频
                    shutil.rmtree(e.path, ignore_errors=True)
            except OSError:
                pass


def thumbnail(settings: Settings, asset, wide: bool = False) -> Path:
    """wide：给列表里铺得很宽的横图用，只限制高度，拉宽了也不糊。"""
    src = settings.library_path / "assets" / asset["file"]
    if not src.is_file():
        raise MediaError("图片文件不存在，可能需要重新解包")
    out = settings.library_path / "cache" / "thumbs" / f"{asset['id']}{'_wide' if wide else ''}.webp"
    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    from PIL import Image

    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.thumbnail((2048 if wide else THUMB_SIZE, THUMB_SIZE))
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")
        im.save(out, "WEBP", quality=82, method=4)
    return out


def image_file(settings: Settings, asset) -> Path:
    p = settings.library_path / "assets" / asset["file"]
    if not p.is_file():
        raise MediaError("图片文件不存在，可能需要重新解包")
    return p


def frame_grid(settings: Settings, db: Database, asset) -> frames.Grid | None:
    """序列帧的格子。识别一次就记进数据库，图片更新后（大小会变）或识别方法改了就重新识别。"""
    saved = json.loads(asset["frames"] or "{}")
    if saved.get("size") == asset["size"] and (saved["manual"] or saved.get("version") == frames.VERSION):
        return frames.Grid(*saved["grid"]) if saved["grid"] else None
    from PIL import Image

    with Image.open(image_file(settings, asset)) as im:
        grid = frames.detect(im, asset["name"])
    save_frame_grid(db, asset, grid)
    return grid


def save_frame_grid(db: Database, asset, grid: frames.Grid | None, manual: bool = False) -> None:
    data = json.dumps({"size": asset["size"], "grid": grid, "manual": manual, "version": frames.VERSION})
    with db.write() as c:
        c.execute("UPDATE assets SET frames=? WHERE id=?", (data, asset["id"]))


def animated_thumbnail(settings: Settings, db: Database, asset) -> Path:
    """序列帧的缩略动图；认不出格子的还是普通缩略图。"""
    grid = frame_grid(settings, db, asset)
    if not grid:
        return thumbnail(settings, asset)
    src = image_file(settings, asset)
    key = "_".join(f"{x:g}" for x in grid)
    out = settings.library_path / "cache" / "thumbs" / f"{asset['id']}_{key}.webp"
    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    from PIL import Image

    scale = min(1, 240 / max(grid.w, grid.h))
    size = (max(1, round(grid.w * scale)), max(1, round(grid.h * scale)))
    step = -(-grid.count // 48)  # 帧太多时跳着取，播放时长不变
    with Image.open(src) as im:
        images = list(frames.split(im, grid, size, step))
    return _save_webp(images, out, 1000 * step / frames.default_fps(grid), quality=70, method=2)


def _save_webp(images: list, out: Path, duration: float, **options) -> Path:
    """存成循环播放的 webp 动图，duration 是每帧的毫秒数。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    # 每帧只能是整毫秒，按累计时间取整，总时长才准
    times = [round(duration * i) for i in range(len(images) + 1)]
    with tempfile.NamedTemporaryFile(dir=out.parent, suffix=".tmp", delete=False) as f:
        images[0].save(f, "WEBP", save_all=True, append_images=images[1:], loop=0,
                       duration=[b - a for a, b in zip(times, times[1:])], **options)
    os.replace(f.name, out)
    return out


def find_ffmpeg(settings: Settings) -> str | None:
    return str(settings.ffmpeg_path) if settings.ffmpeg_path.is_file() else shutil.which("ffmpeg")


def frames_video(settings: Settings, db: Database, asset, fps: int, fmt: str = "mp4") -> Path:
    """把序列帧合成 mp4 或 webp 动图。mp4 不支持透明，透明处填深灰色。"""
    grid = frame_grid(settings, db, asset)
    if not grid:
        raise MediaError("没认出每一帧的大小，请先点“调整格子”填写")
    ffmpeg = find_ffmpeg(settings)
    if fmt == "mp4" and not ffmpeg:
        raise MediaError("合成视频需要 ffmpeg，请到设置里下载")
    key = "_".join(f"{x:g}" for x in (*grid, fps))
    out = settings.library_path / "cache" / "video" / f"{asset['id']}_{asset['size']}_{key}.{fmt}"
    if out.is_file():
        return out
    from PIL import Image

    if fmt == "webp":
        with Image.open(image_file(settings, asset)) as im:
            images = list(frames.split(im, grid))
        return _save_webp(images, out, 1000 / fps, quality=90, method=3)

    raw = bytearray()
    with Image.open(image_file(settings, asset)) as im:
        for frame in frames.split(im, grid):
            # 视频的宽高必须是双数
            page = Image.new("RGB", (frame.width + frame.width % 2, frame.height + frame.height % 2), (42, 42, 46))
            page.paste(frame, (0, 0), frame)
            raw += page.tobytes()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        made = Path(td) / "out.mp4"
        args = [ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{page.width}x{page.height}",
                "-r", str(fps), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709",
                "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(made)]
        r = subprocess.run(args, input=raw, capture_output=True, timeout=300,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not made.is_file():
            raise MediaError("视频合成失败：" + r.stderr.decode("utf-8", "replace").strip()[-300:])
        os.replace(made, out)
    return out


def _source_path(settings: Settings, db: Database, asset) -> Path:
    data_dir = gamefs.find_data_dir(settings.game_dir)
    if not data_dir:
        raise MediaError("找不到游戏目录，请在设置里检查游戏路径")
    src = db.one("SELECT key, location FROM sources WHERE id=?", (asset["source_id"],))
    if not src:
        raise MediaError("找不到素材来源")
    p = data_dir / src["location"] / src["key"]
    if not p.is_file():
        raise MediaError(f"游戏文件不存在：{src['key']}，游戏可能已更新，请重新运行解包")
    return p


def video_file(settings: Settings, db: Database, asset) -> Path:
    return _source_path(settings, db, asset)


def _convert_video(settings: Settings, db: Database, asset, out_dir: str, *options: str) -> Path:
    """调用用户安装的 hoyo-usm 把 .usm 转成 mp4（视频流原样复制，不重新编码），放进 out_dir。"""
    cmd = settings.hoyo_usm_command()
    if not cmd:
        raise MediaError("没有配置 hoyo-usm，不能播放视频。可以在设置里安装，或者下载原始 .usm")
    if tools.hoyo_keys_missing(cmd):
        raise MediaError("hoyo-usm 缺少密钥库，请到设置里重新点“安装 hoyo-usm”")
    src = _source_path(settings, db, asset)
    data_dir = gamefs.find_data_dir(settings.game_dir)
    env = dict(os.environ)
    if settings.ffmpeg_path.is_file():
        env["HOYO_USM_FFMPEG"] = str(settings.ffmpeg_path)
        env["PATH"] = str(settings.ffmpeg_path.parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    args = [*cmd, "export", "--game", "zzz", "--game-root", f"zzz={data_dir.parent}", str(src),
            *options, "--container", "mp4", "--yes", "-o", out_dir, *tools.hoyo_keys_args(cmd)]
    try:
        r = subprocess.run(args, capture_output=True, timeout=900, env=env,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as e:
        raise MediaError("视频转换超时") from e
    made = sorted(Path(out_dir).rglob("*.mp4"), key=lambda p: p.stat().st_size, reverse=True)
    if made:
        return made[0]
    text = (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()
    tail = [ln for ln in text if ln.strip()][-3:]
    msg = " / ".join(tail) or f"退出码 {r.returncode}"
    for log in Path(out_dir).rglob("_export_log*.json"):  # 具体原因写在日志里
        msg = json.loads(log.read_text("utf-8"))["results"][0]["msg"] or msg
    if "key" in msg.lower() or "密钥" in msg or "验收未通过" in msg:
        raise MediaError("这个视频暂时解不开：hoyo-usm 的密钥库里没有它的密钥，或密钥不对。等密钥库更新后，到设置里重新点“安装 hoyo-usm”")
    raise MediaError("视频转换失败：" + msg[-400:])


def _playable_path(settings: Settings, asset) -> Path:
    return settings.library_path / "cache" / "video" / f"{asset['id']}_{asset['size']}.mp4"


def video_playable(settings: Settings, db: Database, asset) -> Path:
    """能在网页里播放的 mp4，转换一次就缓存起来。"""
    out = _playable_path(settings, asset)
    with _decode_guard:
        lock = _decode_locks.setdefault(f"video{asset['id']}", threading.Lock())
    with lock:
        if out.is_file() and out.stat().st_size > 0:
            return out
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as td:
            shutil.move(str(_convert_video(settings, db, asset, td, "--audio", "all", "--audio-format", "aac")), str(out))
    return out


def video_thumbnail(settings: Settings, db: Database, asset) -> Path:
    """视频封面：从三分之一处截一帧。没播放过的先临时转换，截完就删，不占硬盘。"""
    out = settings.library_path / "cache" / "thumbs" / f"{asset['id']}_{asset['size']}.webp"
    if out.is_file():
        return out
    ffmpeg = find_ffmpeg(settings)
    if not ffmpeg:
        raise MediaError("截取视频封面需要 ffmpeg，请到设置里下载")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        video = _playable_path(settings, asset)
        if not video.is_file():
            video = _convert_video(settings, db, asset, td, "--audio", "none", "--no-verify")
        shot = Path(td) / "shot.png"
        for start in ((asset["duration"] or 0) / 3, 0):  # 时长不准、截不到时用开头
            # thumbnail 会在接下来的几十帧里挑一张有代表性的，避开转场
            r = subprocess.run(
                [ffmpeg, "-v", "error", "-ss", f"{start:.2f}", "-i", str(video), "-vf", "thumbnail=48,scale=480:-2", "-frames:v", "1", str(shot)],
                capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if shot.is_file():
                break
        else:
            raise MediaError("截取视频封面失败：" + r.stderr.decode("utf-8", "replace").strip()[-300:])
        from PIL import Image

        made = Path(td) / "shot.webp"
        with Image.open(shot) as im:
            im.convert("RGB").save(made, "WEBP", quality=80)
        os.replace(made, out)
    return out


def read_wem(settings: Settings, db: Database, asset) -> bytes:
    p = _source_path(settings, db, asset)
    with open(p, "rb") as f:
        f.seek(asset["offset"])
        data = f.read(asset["length"])
    if len(data) != asset["length"]:
        raise MediaError("音频数据不完整，游戏可能已更新，请重新运行解包")
    return data


def decode_audio(settings: Settings, db: Database, asset) -> Path:
    """把 wem 解成 wav 并缓存。"""
    key = f"{asset['lang']}_{asset['name']}_{asset['length']}"
    safe = re.sub(r"[^\w\-]", "_", key)
    out = settings.library_path / "cache" / "audio" / f"{safe}.wav"
    if out.is_file() and out.stat().st_size > 0:
        return out
    with _decode_guard:
        lock = _decode_locks.setdefault(safe, threading.Lock())
    with lock:
        if out.is_file() and out.stat().st_size > 0:
            return out
        tool = settings.vgmstream_path
        if not tool.is_file():
            raise MediaError(f"找不到 vgmstream：{tool}，请在设置里配置或一键下载")
        data = read_wem(settings, db, asset)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            wem = Path(td) / f"{asset['name']}.wem"
            wem.write_bytes(data)
            tmp_out = Path(td) / "out.wav"
            r = subprocess.run(
                [str(tool), "-o", str(tmp_out), str(wem)],
                capture_output=True,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode != 0 or not tmp_out.is_file():
                msg = (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip().splitlines()
                raise MediaError("音频解码失败：" + (msg[-1] if msg else "未知错误"))
            shutil.move(str(tmp_out), str(out))
    return out


_bad_chars = re.compile(r'[<>:"\\|?*\x00-\x1f]')


def _safe_part(s: str) -> str:
    s = _bad_chars.sub("_", s).strip().strip(".")
    return s or "_"


def export_name(asset, ext: str = "") -> str:
    """导出时的相对路径：图片保持容器结构；音频用 语言/包名/备注_原名或ID.wav。ext 是转换后的扩展名。"""
    folder = "/".join(_safe_part(p) for p in asset["folder"].split("/") if p)
    if asset["kind"] in ("image", "video"):
        name = _safe_part(asset["name"])
        if ext:
            name = name.rsplit(".", 1)[0] + ext
        if asset["note"].strip():
            stem, dot, ext = name.rpartition(".")
            name = f"{_safe_part(asset['note'].strip())}_{stem}.{ext}" if dot else name
    else:
        base = asset["title"] or asset["name"]
        if asset["note"].strip():
            base = f"{_safe_part(asset['note'].strip())}_{base}"
        name = f"{_safe_part(base)}.wav"
    return f"{folder}/{name}" if folder else name


def resolve_export_file(settings: Settings, db: Database, asset, seq: str = "png") -> Path:
    """seq 是序列帧的导出格式：png 原图、mp4 视频、webp 动图。认不出格子的导出原图。"""
    if asset["kind"] == "image":
        if seq != "png" and asset["category"] == "seq" and (grid := frame_grid(settings, db, asset)):
            return frames_video(settings, db, asset, frames.default_fps(grid), seq)
        return image_file(settings, asset)
    if asset["kind"] == "video":
        if settings.hoyo_usm_command():
            return video_playable(settings, db, asset)
        return video_file(settings, db, asset)
    return decode_audio(settings, db, asset)


def _changed_ext(path: Path) -> str:
    return path.suffix if path.suffix in (".mp4", ".webp") else ""


def export_to_folder(settings: Settings, db: Database, assets, progress=None, seq: str = "png") -> dict:
    target = settings.export_path
    target.mkdir(parents=True, exist_ok=True)
    ok, failed = 0, []
    for a in assets:
        try:
            src = resolve_export_file(settings, db, a, seq)
            dest = target / export_name(a, _changed_ext(src))
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append({"id": a["id"], "name": a["name"], "error": str(e)})
        if progress:
            progress()
    return {"ok": ok, "failed": failed, "target": str(target)}


def export_zip(settings: Settings, db: Database, assets, progress=None, seq: str = "png") -> tuple[Path, dict]:
    tmp_dir = settings.library_path / "cache" / "zips"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for old in tmp_dir.glob("*.zip"):
        try:
            old.unlink()
        except OSError:
            pass
    digest = hashlib.sha1(",".join(str(a["id"]) for a in assets).encode()).hexdigest()[:10]
    out = tmp_dir / f"zzz_assets_{digest}.zip"
    ok, failed = 0, []
    used: set[str] = set()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
        for a in assets:
            try:
                src = resolve_export_file(settings, db, a, seq)
                name = export_name(a, _changed_ext(src))
                if name in used:
                    stem, dot, ext = name.rpartition(".")
                    name = f"{stem}_{a['id']}.{ext}" if dot else f"{name}_{a['id']}"
                used.add(name)
                z.write(src, name)
                ok += 1
            except Exception as e:  # noqa: BLE001
                failed.append({"id": a["id"], "name": a["name"], "error": str(e)})
            if progress:
                progress()
    return out, {"ok": ok, "failed": failed}
