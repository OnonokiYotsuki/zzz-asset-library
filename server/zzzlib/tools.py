"""一键下载外部工具（AnimeStudio CLI、vgmstream、ffmpeg）到程序目录 tools/ 下。"""
from __future__ import annotations

import io
import shutil
import ssl
import subprocess
import sys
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
    "ffmpeg": {
        "name": "ffmpeg",
        "url": "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
        "dir": "tools/ffmpeg",
        "exe": "ffmpeg.exe",
        "setting": "ffmpeg",
    },
}

# hoyo-usm 用 pip 安装时不带密钥库，需要单独下载
HOYO_KEYS_URL = "https://raw.githubusercontent.com/Furina1027/hoyo-usm/main/keys/"
HOYO_KEYS_FILES = ("nap_keys.json", "nap_keys_by_path.json", "nap_history.json")


def _ssl_context() -> ssl.SSLContext:
    """使用操作系统的证书库（Windows 证书存储），兼容公司网络、代理或杀毒软件自带的证书。"""
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


def _download(job: Job, url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "zzz-asset-library"})
    try:
        r = urllib.request.urlopen(req, timeout=60, context=_ssl_context())
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(
            f"下载失败：{e}。可以用浏览器手动下载 {url}，解压到程序目录的 tools 文件夹，再在设置里填写可执行文件路径。"
        ) from e
    with r:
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


def _hoyo_keys_dir() -> Path:
    return settings_mod.APP_ROOT / "tools/hoyo-usm/keys"


def _hoyo_needs_keys(cmd: list[str]) -> bool:
    """只有装在本程序 Python 环境里的 hoyo-usm 缺密钥库；用户自备的用它自己的。"""
    return Path(cmd[0]).parent.resolve() == Path(sys.executable).parent.resolve()


def hoyo_keys_args(cmd: list[str]) -> list[str]:
    return ["--keys-dir", str(_hoyo_keys_dir())] if _hoyo_needs_keys(cmd) else []


def hoyo_keys_missing(cmd: list[str]) -> bool:
    return _hoyo_needs_keys(cmd) and not all((_hoyo_keys_dir() / n).is_file() for n in HOYO_KEYS_FILES)


def _install_hoyo_keys(job: Job):
    job.set_phase("下载 hoyo-usm 密钥库…")
    files = {n: _download(job, HOYO_KEYS_URL + n) for n in HOYO_KEYS_FILES}  # 全部下完再写，避免新旧混用
    target = _hoyo_keys_dir()
    target.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (target / name).write_bytes(data)


def install_hoyo_usm(job: Job):
    """把 hoyo-usm 装进当前 Python 环境（pip 从 GitHub 安装），下载密钥库，并写入设置。"""
    job.set_phase("安装 hoyo-usm（pip）…")
    r = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "git+https://github.com/Furina1027/hoyo-usm"],
        capture_output=True,
        timeout=900,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    for line in out.strip().splitlines()[-6:]:
        job.info(line)
    if r.returncode != 0:
        raise RuntimeError("安装失败（需要能访问 GitHub，并已安装 git）")
    scripts = Path(sys.executable).parent
    exe = next((p for p in (scripts / "hoyo-usm.exe", scripts / "hoyo-usm") if p.is_file()), None)
    if not exe:
        raise RuntimeError("安装完成但没找到 hoyo-usm 命令")
    _install_hoyo_keys(job)
    try:
        rel = exe.relative_to(settings_mod.APP_ROOT).as_posix()
    except ValueError:
        rel = str(exe)
    settings_mod.save({"hoyo_usm": rel})
    job.info(f"hoyo-usm 已安装：{rel}")


def check_hoyo_usm(cmd: list[str] | None) -> tuple[bool, str]:
    if not cmd:
        return False, "未配置（不影响图片和音频，只是视频不能在网页里播放）"
    try:
        r = subprocess.run(
            [*cmd, "--help"], capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"无法运行：{e}"
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    if "export" in out and hoyo_keys_missing(cmd):
        return False, "缺少密钥库，请重新点“安装 hoyo-usm”"
    return ("export" in out, "可用" if "export" in out else out.strip()[-300:])


def check_ffmpeg(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "文件不存在"
    try:
        r = subprocess.run([str(path), "-version"], capture_output=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"无法运行：{e}"
    first = (r.stdout or b"").decode("utf-8", "replace").splitlines()[:1]
    return (r.returncode == 0, first[0][:80] if first else "无法识别")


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
