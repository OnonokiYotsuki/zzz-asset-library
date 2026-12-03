"""一键下载外部工具（AnimeStudio CLI、vgmstream）到程序目录 tools/ 下。"""
from __future__ import annotations

import io
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from . import settings as settings_mod
from .jobs import Job

TOOLS = {
    "animestudio": {
        "name": "AnimeStudio（.NET 10 版）",
        "url": "https://nightly.link/Escartem/AnimeStudio/workflows/build/master/AnimeStudio-net10.zip",
        "dir": "tools/AnimeStudio",
        "exe": "AnimeStudio.CLI.exe",
        "setting": "animestudio_cli",
    },
    "vgmstream": {
        "name": "vgmstream",
        "url": "https://github.com/vgmstream/vgmstream/releases/latest/download/vgmstream-win64.zip",
        "dir": "tools/vgmstream",
        "exe": "vgmstream-cli.exe",
        "setting": "vgmstream_cli",
    },
}


def _download(job: Job, url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "zzz-asset-library"})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        job.total = total
        buf = io.BytesIO()
        while True:
            job.check()
            chunk = r.read(1 << 16)
            if not chunk:
                break
            buf.write(chunk)
            job.done = buf.tell()
        return buf.getvalue()


def _extract(data: bytes, target: Path):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        # GitHub Actions 的产物有时是 zip 套 zip
        if len(names) == 1 and names[0].lower().endswith(".zip"):
            return _extract(z.read(names[0]), target)
        z.extractall(target)


def install(job: Job, tool_ids: list[str]):
    root = settings_mod.APP_ROOT
    for tid in tool_ids:
        t = TOOLS[tid]
        job.set_phase(f"下载 {t['name']}…")
        data = _download(job, t["url"])
        target = root / t["dir"]
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        job.info(f"解压到 {target}")
        _extract(data, target)
        exes = list(target.rglob(t["exe"]))
        if not exes:
            raise RuntimeError(f"压缩包里没找到 {t['exe']}")
        rel = exes[0].relative_to(root).as_posix()
        settings_mod.save({t["setting"]: rel})
        job.info(f"{t['name']} 已安装：{rel}")


def check_animestudio(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "文件不存在"
    try:
        r = subprocess.run(
            [str(path), "--help"],
            cwd=str(path.parent),
            capture_output=True,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"无法运行：{e}"
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    if "--game" in out:
        return True, "可用"
    if ".NET" in out or "framework" in out.lower() or "hostfxr" in out.lower():
        return False, "缺少 .NET 10 Desktop Runtime，请先安装：https://dotnet.microsoft.com/download/dotnet/10.0"
    return False, (out.strip().splitlines() or ["无法识别的输出"])[-1][:300]


def check_vgmstream(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "文件不存在"
    try:
        r = subprocess.run(
            [str(path)],
            capture_output=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"无法运行：{e}"
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    return ("vgmstream" in out.lower(), "可用" if "vgmstream" in out.lower() else out.strip()[-300:])
