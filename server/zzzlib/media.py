"""缩略图、音频解码（按需 + 缓存）和导出。"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from . import gamefs, tools
from .db import Database
from .settings import Settings

THUMB_SIZE = 320
_decode_locks: dict[str, threading.Lock] = {}
_decode_guard = threading.Lock()


class MediaError(RuntimeError):
    pass


def thumbnail(settings: Settings, asset) -> Path:
    src = settings.library_path / "assets" / asset["file"]
    if not src.is_file():
        raise MediaError("图片文件不存在，可能需要重新解包")
    out = settings.library_path / "cache" / "thumbs" / f"{asset['id']}.webp"
    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    from PIL import Image

    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.thumbnail((THUMB_SIZE, THUMB_SIZE))
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")
        im.save(out, "WEBP", quality=82, method=4)
    return out


def image_file(settings: Settings, asset) -> Path:
    p = settings.library_path / "assets" / asset["file"]
    if not p.is_file():
        raise MediaError("图片文件不存在，可能需要重新解包")
    return p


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


def video_playable(settings: Settings, db: Database, asset) -> Path:
    """调用用户安装的 hoyo-usm 把 .usm 转成 mp4（视频流原样复制，不重新编码），缓存起来。"""
    import os

    out_dir = settings.library_path / "cache" / "video"
    out = out_dir / f"{asset['id']}_{asset['size']}.mp4"
    if out.is_file() and out.stat().st_size > 0:
        return out
    cmd = settings.hoyo_usm_command()
    if not cmd:
        raise MediaError("没有配置 hoyo-usm，不能播放视频。可以在设置里安装，或者下载原始 .usm")
    if tools.hoyo_keys_missing(cmd):
        raise MediaError("hoyo-usm 缺少密钥库，请到设置里重新点“安装 hoyo-usm”")
    with _decode_guard:
        lock = _decode_locks.setdefault(f"video{asset['id']}", threading.Lock())
    with lock:
        if out.is_file() and out.stat().st_size > 0:
            return out
        src = _source_path(settings, db, asset)
        data_dir = gamefs.find_data_dir(settings.game_dir)
        env = dict(os.environ)
        if settings.ffmpeg_path.is_file():
            env["HOYO_USM_FFMPEG"] = str(settings.ffmpeg_path)
            env["PATH"] = str(settings.ffmpeg_path.parent) + os.pathsep + env.get("PATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        out_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out_dir) as td:
            args = [*cmd, "export", "--game", "zzz", "--game-root", f"zzz={data_dir.parent}", str(src),
                    "--audio", "all", "--audio-format", "aac", "--container", "mp4", "--yes", "-o", td,
                    *tools.hoyo_keys_args(cmd)]
            try:
                r = subprocess.run(args, capture_output=True, timeout=900, env=env,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except subprocess.TimeoutExpired as e:
                raise MediaError("视频转换超时") from e
            made = sorted(Path(td).rglob("*.mp4"), key=lambda p: p.stat().st_size, reverse=True)
            if not made:
                text = (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()
                tail = [ln for ln in text if ln.strip()][-3:]
                msg = " / ".join(tail) or f"退出码 {r.returncode}"
                if "key" in msg.lower() or "密钥" in msg:
                    msg += "（可能是新版本视频，hoyo-usm 的密钥库还没收录，可以等它更新）"
                raise MediaError("视频转换失败：" + msg[-400:])
            shutil.move(str(made[0]), str(out))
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


def export_name(asset, decrypted: bool = False) -> str:
    """导出时的相对路径：图片保持容器结构；音频用 语言/包名/备注或ID.wav。"""
    folder = "/".join(_safe_part(p) for p in asset["folder"].split("/") if p)
    if asset["kind"] in ("image", "video"):
        name = _safe_part(asset["name"])
        if asset["kind"] == "video" and decrypted:
            name = name.rsplit(".", 1)[0] + ".mp4"
        if asset["note"].strip():
            stem, dot, ext = name.rpartition(".")
            name = f"{_safe_part(asset['note'].strip())}_{stem}.{ext}" if dot else name
    else:
        base = asset["note"].strip() or asset["name"]
        if asset["note"].strip():
            base = f"{_safe_part(base)}_{asset['name']}"
        name = f"{_safe_part(base)}.wav"
    return f"{folder}/{name}" if folder else name


def resolve_export_file(settings: Settings, db: Database, asset) -> Path:
    if asset["kind"] == "image":
        return image_file(settings, asset)
    if asset["kind"] == "video":
        if settings.hoyo_usm_command():
            return video_playable(settings, db, asset)
        return video_file(settings, db, asset)
    return decode_audio(settings, db, asset)


def export_to_folder(settings: Settings, db: Database, assets, progress=None) -> dict:
    target = settings.export_path
    target.mkdir(parents=True, exist_ok=True)
    ok, failed = 0, []
    for a in assets:
        try:
            src = resolve_export_file(settings, db, a)
            dest = target / export_name(a, src.suffix == ".mp4")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append({"id": a["id"], "name": a["name"], "error": str(e)})
        if progress:
            progress()
    return {"ok": ok, "failed": failed, "target": str(target)}


def export_zip(settings: Settings, db: Database, assets, progress=None) -> tuple[Path, dict]:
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
                src = resolve_export_file(settings, db, a)
                name = export_name(a, src.suffix == ".mp4")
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
