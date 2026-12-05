import io
import json
import os
import struct
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

REAL_PCK = Path("/mnt/user-data/uploads/Zenless Zone Zero/games/ZenlessZoneZero Game/ZenlessZoneZero_Data/StreamingAssets/Audio/Windows/Min/Minimum.pck")


def tool_path(tmp: Path, script_name: str) -> str:
    """假工具的可执行路径。Windows 不能直接运行 .py，用 .cmd 包一层。"""
    script = Path(__file__).resolve().with_name(script_name)
    if os.name != "nt":
        return str(script)
    cmd = tmp / f"{script.stem}.cmd"
    cmd.write_text(f'@"{sys.executable}" "{script}" %*\n')
    return str(cmd)


def fake_pck(wem_id: int) -> bytes:
    """只含一条 external 音频（64 位 ID）的最小 AKPK。"""
    wem = b"RIFF" + bytes(60)
    langs = struct.pack("<III", 1, 12, 0) + b"sfx\0"
    banks = sounds = struct.pack("<I", 0)
    ext_size = 4 + 24
    header_size = 20 + len(langs) + len(banks) + len(sounds) + ext_size
    externals = struct.pack("<I", 1) + struct.pack("<QIIII", wem_id, 1, len(wem), 8 + header_size, 0)
    head = struct.pack("<IIIII", 1, len(langs), len(banks), len(sounds), len(externals))
    return b"AKPK" + struct.pack("<I", header_size) + head + langs + banks + sounds + externals + wem


def fake_usm(w, h, frames, fps) -> bytes:
    def chunk(magic, payload, dtype=0):
        ext = 0x18
        head = bytes([0, ext]) + struct.pack(">H", 0) + bytes([0, 0, 0, dtype]) + struct.pack(">II", 0, fps * 100)
        head += bytes(ext - len(head))
        body = head + payload
        return magic + struct.pack(">I", len(body)) + body

    ivf = b"DKIF" + struct.pack("<HH", 0, 32) + b"VP90" + struct.pack("<HHIII", w, h, fps, 1, frames) + bytes(4)
    return chunk(b"CRID", bytes(64), 1) + chunk(b"@SFV", b"@UTF" + bytes(60), 1) + chunk(b"@SFV", ivf + bytes(100))


def make_game(base: Path, blocks: dict[str, str], persistent: dict[str, str] | None = None, version="3.4.0"):
    game = base / "Zenless Zone Zero" / "games" / "ZenlessZoneZero Game"
    data = game / "ZenlessZoneZero_Data"
    (data / "StreamingAssets" / "Blocks").mkdir(parents=True, exist_ok=True)
    (game / "config.ini").write_text(f"[General]\ngame_version={version}\n", "utf-8")
    v = data / "StreamingAssets" / "Video" / "HD" / "Gacha"
    v.mkdir(parents=True, exist_ok=True)
    usm_bytes = fake_usm(512, 384, 120, 24)
    (v / "Gacha_Test.usm").write_bytes(usm_bytes)
    files = [{"remoteName": "Video/HD/Gacha/Gacha_Test.usm", "md5": "123", "fileSize": len(usm_bytes)}]
    for name, content in blocks.items():
        p = data / "StreamingAssets" / "Blocks" / name
        p.write_text(content, "utf-8")
        files.append({"remoteName": f"Blocks/{name}", "md5": str(abs(hash(content))), "fileSize": p.stat().st_size})
    pfiles = list(files)
    if persistent is not None:
        (data / "Persistent" / "Blocks").mkdir(parents=True, exist_ok=True)
        pfiles = [f for f in files if f["remoteName"].split("/")[-1] not in persistent.get("__drop__", "")]
        for name, content in persistent.items():
            if name == "__drop__":
                continue
            p = data / "Persistent" / "Blocks" / name
            p.write_text(content, "utf-8")
            pfiles = [f for f in pfiles if f["remoteName"] != f"Blocks/{name}"]
            pfiles.append({"remoteName": f"Blocks/{name}", "md5": str(abs(hash(content))), "fileSize": p.stat().st_size})
        (data / "Persistent" / "res_version_persist").write_text(json.dumps({"files": pfiles}), "utf-8")
    (data / "StreamingAssets" / "res_version").write_text(json.dumps({"files": files}), "utf-8")
    if REAL_PCK.exists():
        a = data / "StreamingAssets" / "Audio" / "Windows" / "Min"
        a.mkdir(parents=True, exist_ok=True)
        shutil.copy(REAL_PCK, a / "Minimum.pck")
    return base / "Zenless Zone Zero"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZZZLIB_ROOT", str(tmp_path / "app"))
    for m in list(sys.modules):
        if m.startswith("zzzlib"):
            del sys.modules[m]
    from zzzlib import settings

    return tmp_path, settings


def run_job(fn):
    from zzzlib.jobs import jobs

    job = jobs.start("unpack", "t", fn)
    while job.status == "running":
        time.sleep(0.05)
    return job


def test_full_flow(env):
    tmp, settings = env
    game = make_game(tmp, {
        "1.blk": "Assets/NapResources/UI/Sprite/Icon/a.png|64|32\nAssets/NapResources/UI/Sprite/Icon/b.png|16|16",
        "2.blk": "Assets/NapResources/UI/Avatar/c.png|100|50\n|8|8",
        "3.blk": "CRASH",
    })
    s = settings.save({
        "game_dir": str(game),
        "library_dir": str(tmp / "lib"),
        "animestudio_cli": tool_path(tmp, "fake_animestudio.py"),
        "workers": 2,
    })
    from zzzlib import unpack
    from zzzlib.db import get_db

    job = run_job(lambda j: unpack.run_unpack(j, s, ["image", "audio", "video"]))
    assert job.status == "done", list(job.log)
    db = get_db(s.library_path)
    vid = db.one("SELECT * FROM assets WHERE kind='video'")
    assert (vid["name"], vid["folder"], vid["width"], vid["height"], vid["duration"]) == ("Gacha_Test.usm", "HD/Gacha", 512, 384, 5.0)
    assert (vid["category"], vid["topic"]) == ("抽卡", "角色")
    imgs = db.query("SELECT * FROM assets WHERE kind='image' ORDER BY uid")
    assert sorted(r["name"] for r in imgs) == ["a.png", "b.png", "c.png", "noname.png"]
    assert [r for r in imgs if r["name"] == "noname.png"][0]["folder"] == "_无容器/Texture2D/2"
    a = [r for r in imgs if r["name"] == "a.png"][0]
    assert (a["width"], a["height"], a["folder"], a["first_version"]) == (64, 32, "Assets/NapResources/UI/Sprite/Icon", "3.4.0")
    assert (s.library_path / "assets" / a["file"]).is_file()
    assert not Path(a["file"]).is_absolute()
    err = db.one("SELECT status FROM sources WHERE key='Blocks/3.blk'")
    assert err["status"] == "error"
    if REAL_PCK.exists():
        n = db.one("SELECT COUNT(*) n FROM assets WHERE kind='audio'")["n"]
        assert n == 97

    # 用户打标签/收藏
    with db.write() as c:
        c.execute("UPDATE assets SET favorite=1, note='头像' WHERE id=?", (a["id"],))

    # 游戏更新：1.blk 被热更替换为 4.blk（a 尺寸变化，b 被删除，新增 d），2.blk 不变
    game2 = make_game(tmp / "moved", {
        "1.blk": "Assets/NapResources/UI/Sprite/Icon/a.png|64|32\nAssets/NapResources/UI/Sprite/Icon/b.png|16|16",
        "2.blk": "Assets/NapResources/UI/Avatar/c.png|100|50\n|8|8",
        "3.blk": "CRASH",
    }, persistent={"__drop__": "1.blk", "4.blk": "Assets/NapResources/UI/Sprite/Icon/a.png|128|64\nAssets/NapResources/UI/Sprite/Icon/d.png|10|10"}, version="3.5.0")
    # 换了游戏路径：只改设置，不需要重建
    s = settings.save({"game_dir": str(game2)})
    job = run_job(lambda j: unpack.run_unpack(j, s, ["image", "audio"], retry_errors=False))
    assert job.status == "done", list(job.log)
    rows = {r["name"]: r for r in db.query("SELECT * FROM assets WHERE kind='image'")}
    assert rows["a.png"]["id"] == a["id"] and rows["a.png"]["favorite"] == 1 and rows["a.png"]["note"] == "头像"
    assert (rows["a.png"]["width"], rows["a.png"]["updated_version"], rows["a.png"]["first_version"]) == (128, "3.5.0", "3.4.0")
    assert rows["b.png"]["removed"] == 1
    assert rows["d.png"]["first_version"] == "3.5.0"
    assert rows["c.png"]["removed"] == 0
    # 2.blk 指纹没变，没有被重新处理
    assert job.stats["blk_scan"]["pending"] == 2  # 新的 4.blk + 上次失败的 3.blk；2.blk 没变不重做
    assert job.stats["blk_scan"]["added"] == 1 and job.stats["blk_scan"]["removed"] == 1
    if REAL_PCK.exists():
        assert job.stats["pck_scan"]["pending"] == 0


def test_api(env, monkeypatch):
    tmp, settings = env
    game = make_game(tmp, {"1.blk": "Assets/UI/x.png|40|40\nAssets/UI/Sub/y.png|20|20"})
    settings.save({
        "game_dir": str(game),
        "library_dir": str(tmp / "lib"),
        "export_dir": str(tmp / "out"),
        "animestudio_cli": tool_path(tmp, "fake_animestudio.py"),
    })
    from fastapi.testclient import TestClient
    from zzzlib.app import app

    c = TestClient(app)
    assert c.get("/api/settings/check").json()["game"]["ok"]
    c.post("/api/job/unpack", json={"kinds": ["image", "audio"]})
    for _ in range(200):
        j = c.get("/api/job").json()
        if j["status"] != "running":
            break
        time.sleep(0.05)
    assert j["status"] == "done", j["log"]
    r = c.get("/api/assets", params={"kind": "image", "folder": "Assets/UI"}).json()
    assert r["total"] == 2
    assert {u["kind"] for u in c.get("/api/usage").json()} >= {"image"} and all(u["size"] > 0 for u in c.get("/api/usage").json())
    r2 = c.get("/api/assets", params={"kind": "image", "q": "y.png"}).json()
    assert r2["total"] == 1
    yid = r2["items"][0]["id"]
    assert c.get(f"/api/assets/{yid}/thumb").status_code == 200
    assert c.get(f"/api/assets/{yid}/file").headers["content-type"] == "image/png"
    c.post("/api/assets/batch", json={"ids": [yid], "add_tags": ["头像"], "favorite": True})
    tags = c.get("/api/tags").json()
    assert tags[0]["name"] == "头像" and tags[0]["n"] == 1
    assert c.get("/api/assets", params={"kind": "image", "tag": tags[0]["id"]}).json()["total"] == 1
    assert c.get("/api/assets", params={"kind": "image", "fav": True}).json()["total"] == 1
    res = c.post("/api/export/folder", json={"ids": [r["items"][0]["id"], yid]}).json()
    assert res["ok"] == 2 and (tmp / "out" / "Assets/UI/Sub/y.png").is_file()
    z = c.post("/api/export/zip", json={"ids": [yid]})
    assert z.status_code == 200 and z.content[:2] == b"PK"
    folders = c.get("/api/folders", params={"kind": "image"}).json()
    assert {f["path"] for f in folders} == {"Assets/UI", "Assets/UI/Sub"}
    c.post("/api/job/unpack", json={"kinds": ["video"]})
    for _ in range(200):
        if c.get("/api/job").json()["status"] != "running":
            break
        time.sleep(0.05)
    v = c.get("/api/assets", params={"kind": "video"}).json()
    assert v["total"] == 1 and v["items"][0]["duration"] == 5.0
    vid_id = v["items"][0]["id"]
    r = c.get(f"/api/assets/{vid_id}/file")
    assert r.status_code == 200 and r.content[:4] == b"CRID" and "attachment" in r.headers["content-disposition"]
    # 配置 hoyo-usm 后：播放得到 mp4，raw=true 仍可下载原始 .usm，导出为 mp4
    c.put("/api/settings", json={"hoyo_usm": tool_path(tmp, "fake_hoyo_usm.py")})
    assert c.get("/api/settings/check").json()["hoyo_usm"]["ok"]
    r = c.get(f"/api/assets/{vid_id}/file")
    assert r.status_code == 200 and b"ftyp" in r.content[:12]
    assert c.get(f"/api/assets/{vid_id}").json()["export_name"].endswith(".mp4")
    assert c.get(f"/api/assets/{vid_id}/file", params={"raw": True}).content[:4] == b"CRID"
    res = c.post("/api/export/folder", json={"ids": [vid_id]}).json()
    assert res["ok"] == 1 and (tmp / "out" / "HD/Gacha/Gacha_Test.mp4").is_file()
    # 封面：临时转换后截一帧，转换出的视频不留下
    for f in (tmp / "lib/cache/video").glob("*.mp4"):
        f.unlink()

    from PIL import Image

    def fake_ffmpeg(args, **kw):
        if args[0] != "ffmpeg":
            return real_run(args, **kw)
        Image.new("RGB", (480, 270), "red").save(args[-1])
        return subprocess.CompletedProcess(args, 0, b"", b"")

    real_run = subprocess.run
    with monkeypatch.context() as m:
        m.setattr("zzzlib.media.find_ffmpeg", lambda s: "ffmpeg")
        m.setattr(subprocess, "run", fake_ffmpeg)
        r = c.get(f"/api/assets/{vid_id}/thumb")
    assert r.status_code == 200 and r.content[8:12] == b"WEBP"
    assert not list((tmp / "lib/cache").rglob("*.mp4"))
    # 缺密钥时说明原因，而不是显示工具的原始输出
    from zzzlib import media
    from zzzlib.db import get_db

    with pytest.raises(media.MediaError, match="密钥库"):
        db = get_db(tmp / "lib")
        usm = media.video_file(settings.load(), db, db.one("SELECT * FROM assets WHERE id=?", (vid_id,)))
        shutil.copy(usm, usm.with_name("NoKey.usm"))
        with db.write() as w:
            w.execute("UPDATE sources SET key=replace(key, 'Gacha_Test', 'NoKey') WHERE kind='usm'")
            w.execute("UPDATE assets SET size=size+1 WHERE id=?", (vid_id,))
        media.video_playable(settings.load(), db, db.one("SELECT * FROM assets WHERE id=?", (vid_id,)))
    st = c.get("/api/stats").json()
    assert st["counts"]["image"] == 2 and st["baseline"] == "3.4.0"


def test_audio_64bit_id(env):
    """external 音频的 ID 可能超过 2**63，不能让 SQLite 溢出，接口要返回原始 ID。"""
    tmp, settings = env
    wem_id = 9229805592419356660
    game = make_game(tmp, {})
    audio = game / "games/ZenlessZoneZero Game/ZenlessZoneZero_Data/StreamingAssets/Audio/Windows/Full"
    audio.mkdir(parents=True)
    (audio / "Big.pck").write_bytes(fake_pck(wem_id))
    s = settings.save({"game_dir": str(game), "library_dir": str(tmp / "lib")})
    from fastapi.testclient import TestClient
    from zzzlib import unpack
    from zzzlib.app import app

    job = run_job(lambda j: unpack.run_unpack(j, s, ["audio"]))
    assert job.status == "done", list(job.log)
    c = TestClient(app)
    items = [a for a in c.get("/api/assets", params={"kind": "audio"}).json()["items"] if a["folder"].endswith("/Big")]
    assert [(a["wem_id"], a["name"]) for a in items] == [(wem_id, str(wem_id))]
    detail = c.get(f"/api/assets/{items[0]['id']}").json()
    assert detail["wem_id"] == wem_id and detail["export_name"].endswith(f"/{wem_id}.wav")


def test_wide_thumbnail(env):
    """横图在列表里铺得很宽，缩略图不能只有 320 宽。"""
    from PIL import Image
    from zzzlib import media

    tmp, settings = env
    settings.save({"library_dir": str(tmp / "lib")})
    (tmp / "lib/assets").mkdir(parents=True)
    Image.new("RGB", (3440, 1080)).save(tmp / "lib/assets/a.png")
    sizes = [Image.open(media.thumbnail(settings.load(), {"id": 1, "file": "a.png"}, wide=w)).size for w in (False, True)]
    assert sizes == [(320, 100), (1019, 320)]


def test_clear_cache(env, monkeypatch):
    """只清理选中的缓存，不碰素材和数据库。"""
    from fastapi.testclient import TestClient
    from zzzlib import app as app_mod

    tmp, settings = env
    settings.save({"library_dir": str(tmp / "lib")})
    files = {k: tmp / "lib" / k for k in ("cache/thumbs/1.webp", "cache/audio/a.wav", "cache/video/tmp1/out.mp4", "assets/1.png")}
    for f in files.values():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * 10)
    c = TestClient(app_mod.app)
    assert {x["key"]: x["size"] for x in c.get("/api/cache").json()} == {"thumbs": 10, "video": 10, "audio": 10, "models": 0, "zips": 0}

    clear = lambda *keys: c.post("/api/cache/clear", json={"keys": keys})  # noqa: E731
    assert clear("../assets").status_code == 400
    assert clear("thumbs").status_code == 200
    assert [f.exists() for f in files.values()] == [False, True, True, True]
    clear("video")  # 正在转换的视频先留着
    assert files["cache/video/tmp1/out.mp4"].exists()
    os.utime(tmp / "lib/cache/video/tmp1", (0, 0))
    clear("video", "audio")
    assert [f.exists() for f in files.values()] == [False, False, False, True]
    monkeypatch.setattr(app_mod.jobs, "busy", lambda: True)
    assert clear("thumbs").status_code == 409


def test_install_buttons_have_backend(env):
    """设置页每个安装按钮请求的工具，后端都要认识。"""
    import re

    from zzzlib import tools

    vue = (ROOT / "web/src/views/Settings.vue").read_text("utf-8")
    ids = set(re.findall(r"id: '(\w+)'", re.search(r"const TOOLS = \[(.*?)\n\]", vue, re.S)[1]))
    assert "ffmpeg" in ids
    assert ids <= set(tools.TOOLS) | {"hoyo_usm", "voices"}


def test_hoyo_usm_keys(env, monkeypatch):
    """pip 装的 hoyo-usm 不带密钥库：安装时要一起下载，并在调用时传给它。"""

    from zzzlib import tools
    from zzzlib.jobs import Job

    tmp, settings = env
    scripts = tmp / "app/.venv/Scripts"
    scripts.mkdir(parents=True)
    exe = scripts / "hoyo-usm.exe"
    exe.touch()
    monkeypatch.setattr(tools.sys, "executable", str(scripts / "python.exe"))
    monkeypatch.setattr(tools.subprocess, "run", lambda a, **k: subprocess.CompletedProcess(a, 0, b"export", b""))
    monkeypatch.setattr(tools, "_download", lambda job, url: url.encode())
    cmd = [str(exe)]
    ok, msg = tools.check_hoyo_usm(cmd)
    assert not ok and "密钥库" in msg
    tools.install_hoyo_usm(Job("tools", "t"))
    assert tools.check_hoyo_usm(cmd)[0]
    assert (Path(tools.hoyo_keys_args(cmd)[1]) / "nap_keys.json").is_file()
    # 用户自备的 hoyo-usm 用它自己的密钥库
    assert tools.hoyo_keys_args([str(tmp / "other/hoyo-usm.exe")]) == []


def test_category_rules():
    from zzzlib.category import classify

    sprites = {"Forging_B"}
    cases = {
        "Forging_B.png": "ui",  # 名字像 3D 贴图，但有同名 Sprite
        "NPC_Female_Size01_Clothes_507_002_D.png": "model",
        "M_30_HLOD_M.png": "model",
        "Zenkov_Collection_066_BagBig.png": "seq",
        "EventIcon_Jane_Start.png": "seq",
        "Eff_Smoke_083.png": "fx",
        "Lightmap-3_comp_light.png": "light",
        "sactx-256x256-DXT5-ArcadePage_Packer-1009f34d.png": "atlas",
        "Map3D_Stage_Suburbs_1_1_3.png": "map",
        "Map3D_Stage_Suburbs_1_5_Area_D.png": "map",
        "SmallBoss004.png": "seq",
        "Texture2D#8835.png": "other",
    }
    assert {n: classify("_无容器/Texture2D/1", n, sprites) for n in cases} == cases
    assert classify("_无容器/Sprite/1", "Eff_Glow_Img.png", set()) == "ui"


def test_unpack_selected_categories(env, monkeypatch):
    """只解包部分种类；以后多勾了自动补上；没勾的已有图片保留。"""
    tmp, settings = env
    blk = "Sprite/Coin_D.png|8|8\nTexture2D/Coin_D.png|10|10\nTexture2D/Wall_D.png|16|16\nTexture2D/Eff_Fire.png|4|4"
    game = make_game(tmp, {"1.blk": blk, "2.blk": "Texture2D/Roof_N.png|16|16"})
    settings.save({"game_dir": str(game), "library_dir": str(tmp / "lib"), "animestudio_cli": tool_path(tmp, "fake_animestudio.py")})
    from fastapi.testclient import TestClient
    from zzzlib import unpack
    from zzzlib.app import app
    from zzzlib.db import get_db

    # .cmd 包装不能传正则里的 ^ 和 |，这里直接用 Python 启动假工具
    calls = []
    build = unpack.build_cli_command

    def build_py(*a, **k):
        calls.append(build(*a, **k))
        return [sys.executable, str(Path(__file__).with_name("fake_animestudio.py")), *calls[-1][1:]]

    monkeypatch.setattr(unpack, "build_cli_command", build_py)
    c = TestClient(app)

    def run(cats, **extra):
        calls.clear()
        assert c.post("/api/job/unpack", json={"kinds": ["image"], "categories": cats, **extra}).status_code == 200
        while c.get("/api/job").json()["status"] == "running":
            time.sleep(0.05)
        assert c.get("/api/job").json()["status"] == "done", c.get("/api/job").json()["log"]

    def names(**params):
        r = c.get("/api/assets", params={"kind": "image", **params}).json()
        assert r["total"] == len(c.get("/api/assets/ids", params={"kind": "image", **params}).json())
        return sorted(f"{a['folder'].split('/')[1]}/{a['name']}" for a in r["items"])

    coins = ["Sprite/Coin_D.png", "Texture2D/Coin_D.png"]
    assert c.post("/api/job/unpack", json={"kinds": ["image"], "categories": []}).status_code == 400
    run(["ui"])
    assert names() == coins
    assert c.get("/api/settings").json()["image_categories"] == ["ui"]
    run(["ui"])
    assert calls == []  # 没有变化，不重做

    # 多勾 3D 贴图：自动补上，原有的不动
    run(["ui", "model"])
    assert names() == [*coins, "Texture2D/Roof_N.png", "Texture2D/Wall_D.png"]
    assert names(category="model") == ["Texture2D/Roof_N.png", "Texture2D/Wall_D.png"]
    assert c.get("/api/stats").json()["categories"] == {"ui": 2, "model": 2}
    assert sum(f["count"] for f in c.get("/api/folders", params={"category": "ui"}).json()) == 2

    # 少勾后强制重做、游戏文件消失：没勾的种类都保留
    run(["ui"], force=True)
    assert len(names()) == 4
    manifest = game / "games/ZenlessZoneZero Game/ZenlessZoneZero_Data/StreamingAssets/res_version"
    original = manifest.read_text("utf-8")
    files = [f for f in json.loads(original)["files"] if not f["remoteName"].endswith("1.blk")]
    manifest.write_text(json.dumps({"files": files}), "utf-8")
    (manifest.parent / "Blocks/1.blk").unlink()
    run(["ui"])
    assert names() == ["Texture2D/Roof_N.png", "Texture2D/Wall_D.png"]

    # 全选：不按名字筛选；文件回来后恢复
    (manifest.parent / "Blocks/1.blk").write_text(blk, "utf-8")
    manifest.write_text(original, "utf-8")
    run(["ui", "seq", "atlas", "map", "fx", "model", "light", "other"])
    assert names() == [*coins, "Texture2D/Eff_Fire.png", "Texture2D/Roof_N.png", "Texture2D/Wall_D.png"]
    assert not any("--names" in a for a in calls)

    # 旧素材库没有种类：重新打开时自动补上
    from zzzlib import db as db_mod

    db = get_db(tmp / "lib")
    with db.write() as w:
        w.execute("UPDATE assets SET category=NULL")
        w.execute("DELETE FROM meta WHERE key='category_rules'")
    monkeypatch.setattr(db_mod, "_db", None)
    assert c.get("/api/stats").json()["categories"] == {"ui": 2, "model": 2, "fx": 1}


def test_unpack_selected_topics(env, monkeypatch):
    """只解包某个种类里的几个小类。"""
    tmp, settings = env
    blk = "Sprite/IconRole01.png|8|8\nSprite/Btn_Ok.png|8|8\nTexture2D/Monster_A_D.png|16|16\nTexture2D/Device_B_D.png|4|4"
    game = make_game(tmp, {"1.blk": blk})
    settings.save({"game_dir": str(game), "library_dir": str(tmp / "lib"), "animestudio_cli": tool_path(tmp, "fake_animestudio.py")})
    from fastapi.testclient import TestClient
    from zzzlib import unpack
    from zzzlib.app import app

    build = unpack.build_cli_command
    monkeypatch.setattr(
        unpack, "build_cli_command",
        lambda *a, **k: [sys.executable, str(Path(__file__).with_name("fake_animestudio.py")), *build(*a, **k)[1:]],
    )
    c = TestClient(app)

    def run(cats, **extra):
        assert c.post("/api/job/unpack", json={"kinds": ["image"], "categories": cats, **extra}).status_code == 200
        while c.get("/api/job").json()["status"] == "running":
            time.sleep(0.05)
        assert c.get("/api/job").json()["status"] == "done", c.get("/api/job").json()["log"]
        return sorted(a["name"] for a in c.get("/api/assets", params={"kind": "image"}).json()["items"])

    assert c.post("/api/job/unpack", json={"kinds": ["image"], "categories": ["ui/没有这个"]}).status_code == 400
    assert run(["ui/role", "model/敌人"]) == ["IconRole01.png", "Monster_A_D.png"]
    assert c.get("/api/settings").json()["image_categories"] == ["ui/role", "model/敌人"]
    missing = c.get("/api/stats").json()["missing"]
    assert {"ui/misc", "model/道具"} <= set(missing) and not {"ui/role", "model/敌人"} & set(missing)
    # 多勾了自动补上；少勾后强制重做，没勾的保留
    assert run(["ui", "model/敌人"]) == ["Btn_Ok.png", "IconRole01.png", "Monster_A_D.png"]
    assert run(["model/道具"], force=True) == ["Btn_Ok.png", "Device_B_D.png", "IconRole01.png", "Monster_A_D.png"]
    assert not {"ui/misc", "ui/role", "model/敌人"} & set(c.get("/api/stats").json()["missing"])  # 没选但以前解过

    # 删掉没选的：文件没了，收藏的留下，标签还在，再选上能恢复
    rows = {a["name"]: a for a in c.get("/api/assets", params={"kind": "image"}).json()["items"]}
    file = tmp / "lib" / "assets" / "_无容器/Texture2D/1/Monster_A_D.png"
    assert file.is_file()
    c.patch(f"/api/assets/{rows['Btn_Ok.png']['id']}", json={"favorite": True})
    c.patch(f"/api/assets/{rows['Monster_A_D.png']['id']}", json={"note": "记一下"})
    drop = ["ui/misc", "ui/role", "model/敌人"]
    assert c.post("/api/job/clean", json={"drop": drop, "keep": drop}).status_code == 400
    assert c.post("/api/job/clean", json={"drop": drop, "keep": ["model/道具"]}).status_code == 200
    while c.get("/api/job").json()["status"] == "running":
        time.sleep(0.05)
    assert c.get("/api/job").json()["status"] == "done", c.get("/api/job").json()["log"]
    assert not file.exists()
    assert c.get("/api/settings").json()["image_categories"] == ["model/道具"]
    assert sorted(a["name"] for a in c.get("/api/assets", params={"kind": "image"}).json()["items"]) == ["Btn_Ok.png", "Device_B_D.png"]
    assert not any(t["free"] for t in c.get("/api/image-types").json()["ui"])
    assert run(["model/道具"]) == ["Btn_Ok.png", "Device_B_D.png"]  # 不会自己跑回来
    assert run(["ui", "model"]) == ["Btn_Ok.png", "Device_B_D.png", "IconRole01.png", "Monster_A_D.png"]
    assert file.is_file()
    assert c.get(f"/api/assets/{rows['Monster_A_D.png']['id']}").json()["note"] == "记一下"

    # 一个种类的小类全选上，就记成整个种类
    types = c.get("/api/image-types").json()
    assert {t["id"] for t in types["model"] if t["size"]} == {"model/敌人", "model/道具"}
    run([t["id"] for t in types["model"]])
    assert c.get("/api/settings").json()["image_categories"] == ["model"]


def test_topic_rules():
    from zzzlib.category import topic_of

    cases = {
        "C02a_01_09_01.png": "story/C02a",
        "Ellen00_01_02_01.png": "story/Ellen",
        "S2Chapter03_02_f.png": "story/S2Chapter3",
        "S2Chapter10_02.png": "story/S2Chapter10",
        "GalGame_Whitfield_Cam43_02.png": "dialog/Whitfield",
        "Galgame_Stage_Suburbs_2_1_Cam37_01.png": "dialog/Suburbs",
        "Whitfield04_Night.png": "scene/夜晚",
        "IconRole27_01.png": "role/全身立绘",
        "IconRole13_GaCha_S.png": "role/抽卡头像",
        "IconRoleSelect1631_01.png": "role/半身像",
        "Mindscape_1261_3.png": "role/意象影画",
        "IconNPC30001.png": "role/NPC 半身像",
        "IconNPCCircle30001.png": "role/NPC 头像",
        "Callingcard59Big.png": "collect/名片图标", "ImgCardEvent03.png": "collect/名片", "ImgCardRole0021.png": "role/名片",
        "TowerS203.png": "collect/勋章", "IconInterknotActivityCollaboration01.png": "interknot/头像",
        "weapon_7_single_size_512_512_1f.png": "misc",
        "C_01.png": "misc",
    }
    assert {n: topic_of(n) for n in cases} == cases
    cases = {
        ("model", "Ellen_Body_Map1_D.png"): "角色/Ellen",
        ("model", "NPC_Male_Size02_Hair_030_001_A.png"): "NPC/男性",
        ("model", "Roscaelifer_Building_College_05_01_D.png"): "场景/Roscaelifer",
        ("model", "B_7_HLOD_D.png"): "场景远景",
        ("seq", "companion_80_attack_size_256_256_8f.png"): "小游戏",
        ("fx", "Eff_Smoke_083.png"): "烟雾和火焰",
        ("map", "Map3D_Stage_Suburbs_1_1_3.png"): "关卡/Suburbs",
        ("other", "whatever.png"): "其他",
    }
    assert {k: topic_of(k[1], k[0]) for k in cases} == cases


def test_item_names():
    from zzzlib.category import _size_word, topic_of
    from zzzlib.items import item_name

    for name, want in {
        "Weapon_S_1021": "钢铁肉垫", "Weapon_S_1021_GaCha": "钢铁肉垫", "Weapon_B_Common_01Big": "「月相」-望", "Weapon_S_9999": None,
        "ItemSuitFreedomBluesBig_S": "自由蓝调", "SuitFreedomBlues": "自由蓝调", "ItemSuitBranch&BladeSong_A": "折枝剑歌", "SuitBg": None, "TowerS203": "无边末路Ⅲ",
    }.items():
        assert item_name(name) == want, name
    assert topic_of("ItemSuitSoulRockSmall_B.png") == topic_of("SuitSoulRock.png") == "weapon/驱动盘"
    assert topic_of("SuitPosition01.png") == "misc"
    assert {_size_word.sub("", f"ItemSuitSoulRock{s}_B") for s in ("Big", "", "Small")} == {"ItemSuitSoulRock_B"}


def test_video_rules():
    from zzzlib import videos

    for path, want in {
        "HD/Procedure/C052_EP040": ("剧情", "过场动画/C05"),
        "HD/Procedure/C777_EP050": ("剧情", "过场动画/C777"),
        "HD/MainStory/PageVideo/Chapter02/Chapter02M1": ("剧情", "章节动画/Chapter02"),
        "HD/Battle/TutorialAvatarVideo1191_2": ("教学", "角色/艾莲"),
        "HD/StrategyGuide/Role46_01": ("教学", "角色/爱丽丝"),
        "HD/Battle/TutorialAvatarVideo9991_1": ("教学", "角色/9991"),
        "HD/Activity/Tutorial_BangbooDefence_2": ("教学", "玩法"),
        "HD/Activity/GachaPopup/GachaPopup_SunBringer_Loop": ("活动", "其他"),
        "HD/Weapon/Weapon_S_1041": ("音擎", "S 级"),
        "HD/Yorozuya/Metro/MetroNightFog": ("场景", "委托地点/Metro"),
        "HD/New/Something": ("其他", "其他"),
    }.items():
        folder, _, name = path.rpartition("/")
        assert videos.classify(folder, name + ".usm") == want, path
    rank = videos.RULES.rank
    assert rank("剧情", "其他") < rank("教学", "角色/安比") < rank("教学", "角色/艾莲") < rank("教学", "战斗")


def test_voices(env):
    """剧情语音：按名单补上原名、说话人和台词，纠正语言，按角色和台词筛选。"""
    import gzip

    from fastapi.testclient import TestClient
    from zzzlib import voices
    from zzzlib.app import app
    from zzzlib.db import get_db

    # 真实数据：文件名和游戏里的编号
    path = "ex/VO_Galgame/Ver1_0/VO_Ellen/GalGame_Chapter120_Ellen_101_019.wem"
    assert voices.wem_id("") == 0xCBF29CE484222325 - (1 << 64)
    assert voices.wem_id("Chinese(PRC)/" + path) == voices.wem_id("chinese(prc)/" + path.lower())
    assert voices.clean_text("{F#你好}{M#你好}<color=#FFF>！</color>{F#她}{M#他}") == "你好！她 / 他"
    assert voices.pick_names([("Korean(KR)/ex/a.wem", "x", "Korean", "A"), ("Chinese(PRC)/ex/a.wem", "字", "Chinese", "A"), ("", "", "Chinese", "B")])         == [["ex/a.wem", "A", "字"]]

    tmp, settings = env
    s = settings.save({"library_dir": str(tmp / "lib")})
    db = get_db(s.library_path)
    with db.write() as c:
        c.execute("INSERT INTO sources(id, key, kind) VALUES (1, 'Audio/Windows/Full/Cn/101.pck', 'pck')")
        for i, (wem, bank, lang) in enumerate([
            (voices.wem_id("chinese(prc)/" + path), None, "sfx"), (1 << 40, None, "sfx"), (5, 7, "sfx"), (6, 7, "chinese(prc)"),
        ]):
            c.execute("INSERT INTO assets(kind, uid, name, folder, source_id, wem_id, bank_id, lang) VALUES ('audio',?,?,'音效/101',1,?,?,?)",
                      (f"a{i}", str(wem), wem, bank, lang))
    voices.NAMES_FILE.parent.mkdir(parents=True, exist_ok=True)
    voices.NAMES_FILE.write_bytes(gzip.compress(json.dumps([[path, "ellen", "困了。"]]).encode()))
    voices.rebuild(db)
    cats = [(r["category"], r["topic"], r["lang"], r["folder"]) for r in db.query("SELECT * FROM assets ORDER BY uid")]
    assert cats == [
        ("剧情对话", "主线/Chapter120", "chinese(prc)", "中文/101"), ("其他语音", "没查到名字", "chinese(prc)", "中文/101"),
        ("音效", "音效", "sfx", "音效/101"), ("其他语音", "战斗和角色", "chinese(prc)", "音效/101"),
    ]
    api = TestClient(app)
    for params in ({"role": "1191"}, {"q": "困了"}, {"q": "Ellen_101"}):
        r = api.get("/api/assets", params={"kind": "audio", **params}).json()
        assert [(a["speaker"], a["text"]) for a in r["items"]] == [("艾莲", "困了。")], params
    assert api.get("/api/assets/1").json()["export_name"] == "中文/101/GalGame_Chapter120_Ellen_101_019.wav"
    assert list(api.get("/api/stats", params={"kind": "audio"}).json()["categories"]) == ["剧情对话", "其他语音", "音效"]
    assert [x["id"] for x in api.get("/api/roles", params={"kind": "audio"}).json()] == ["1191"]


def test_roles():
    from zzzlib.roles import role_of

    cases = {
        "IconRole21": "1191", "IconRoleCircle21_01": "1191", "Mindscape_1191_2": "1191", "EllenOnCampus_Body_2_N": "1191",
        "ImgCardRoleS0021": "1191", "IconRole1601_01": "1601", "IconRole1602": "1601", "Ellen00_01_02_01": "1191",
        "EventIconBilly_Down": "1081", "SPBilly_Body_Map2_M": "1531", "EventIcon_Ben_Up": "1121", "Bench_01": None,
        "SilverAnby_Body_D": "1381", "EventStateSwitchTrigger_Press": None, "Summer_Body_D": "1491", "ActivitySummer01": None,
        "IconRoleGeneralBell": "belle", "BellTower": None, "IconRoleSelectEmpty": None,
        "Weapon_S_1191": "1191", "Weapon_S_Common_04": "1551", "Weapon_A_Common_04": None,
    }
    assert {n: role_of(n) for n in cases} == cases


def test_seq_groups():
    from zzzlib.category import find_seq_groups

    names = [
        "Zenkov_Collection_066_Pro", "Zenkov_Collection_066_BagBig", "Zenkov_Collection_066_BagSmall",
        "Zenkov_Collection_066_Idle", "Zenkov_Collection_066_Idle_NonBG",
        "Zenkov_Collection_070_BagBig", "Zenkov_Collection_070_0_BagBig", "Zenkov_Collection_070_0_Idle",
        "SmallBoss005", "SmallBoss005Big", "SmallBoss005Small", "SmallBoss006", "EventIconGrave", "EventIconGrave_Mini",
    ]
    size = {"Pro": 4, "Small": 1, "Mini": 1, "Big": 3}
    rows = [
        {"id": i, "name": n + ".png", "width": w, "height": w}
        for i, n in enumerate(names)
        for w in [next((s for k, s in size.items() if n.endswith(k)), 2)]
    ]
    groups = {names[k]: sorted(names[i] for i in ids) for k, ids in find_seq_groups(rows).items()}
    assert groups == {
        "Zenkov_Collection_066_BagBig": sorted(names[:5]),
        "Zenkov_Collection_070_0_BagBig": names[6:8],
        "SmallBoss005Big": names[8:11],
        "EventIconGrave": names[12:],
    }


def test_frames(env, monkeypatch):
    """序列帧：识别格子、缩略动图、手动调整、合成视频。"""
    from PIL import Image, ImageDraw
    from zzzlib import frames, media, unpack

    # 4 列，共 10 帧：一个圆在花纹背景上移动
    sheet = Image.new("RGBA", (512, 512))
    d = ImageDraw.Draw(sheet)
    for i in range(10):
        x, y = i % 4 * 128, i // 4 * 128
        d.rectangle((x, y, x + 127, y + 127), (40, 60, 90, 255))
        d.line((x, y + 127, x + 127, y), (200, 180, 40, 255), 9)
        d.ellipse((x + 20 + i * 2, y + 30, x + 60 + i * 2, y + 70), (250, 80, 60, 255))
    assert frames.detect(sheet) == (128, 128, 4, 10, False)
    assert frames.detect(Image.new("RGBA", (256, 256), "red")) is None
    assert frames.detect(Image.new("RGBA", (384, 192)), "loot_5_die_size_256_256_8f.png") == (96, 96, 4, 8, False)
    assert frames.detect(Image.new("RGBA", (512, 512)), "weapon_8_single_size_512_512_1f.png") is None
    # 转圈的画面隔 5 行最像，但每一行处都像，一行才是一帧
    dips = [frames.Dip(x, x, p) for x, p in ((128, 0.57), (256, 0.61), (384, 0.76), (511, 0.59), (640, 0.36))]
    assert frames._single(dips, dips[-1]).lag == 128
    assert frames._single(dips[1:], dips[-1]).lag == 640

    tmp, settings = env
    game = make_game(tmp, {"1.blk": "Texture2D/HIA_Seq_001.png|512|512\nTexture2D/Wall_D.png|16|16"})
    s = settings.save({"game_dir": str(game), "library_dir": str(tmp / "lib"), "animestudio_cli": tool_path(tmp, "fake_animestudio.py")})
    from fastapi.testclient import TestClient
    from zzzlib.app import app

    c = TestClient(app)
    run_job(lambda j: unpack.run_unpack(j, s, ["image"]))
    a, wall = (c.get("/api/assets", params={"category": cat}).json()["items"][0] for cat in ("seq", "model"))
    sheet.save(next((tmp / "lib" / "assets").rglob("HIA_Seq_001.png")))
    url = f"/api/assets/{a['id']}"
    assert c.get(f"/api/assets/{wall['id']}/play").status_code == 400
    assert c.get(url + "/frames").json()["grid"] == {"w": 128, "h": 128, "cols": 4, "count": 10, "flip": False}

    def play():
        r = c.get(url + "/play")
        assert r.status_code == 200
        with Image.open(io.BytesIO(r.content)) as im:
            return im.size, im.n_frames

    assert play() == ((128, 128), 10)
    c.put(url + "/frames", json={"w": 256, "h": 128, "count": 5})
    assert play() == ((240, 120), 5)
    assert c.get(url).json()["frames"]
    assert c.put(url + "/frames", json={}).json()["grid"]["count"] == 10
    assert c.get(url).json()["frames"] == ""

    r = c.get(url + "/video?fps=24&fmt=webp")
    assert "HIA_Seq_001.webp" in r.headers["content-disposition"]
    with Image.open(io.BytesIO(r.content)) as im:
        assert im.n_frames == 10
    with zipfile.ZipFile(io.BytesIO(c.post("/api/export/zip", json={"ids": [a["id"]], "seq": "webp"}).content)) as z:
        assert Path(z.namelist()[0]).name == "HIA_Seq_001.webp"

    if media.find_ffmpeg(s):
        r = c.get(url + "/video?fps=12")
        assert r.status_code == 200 and r.content[4:8] == b"ftyp" and "HIA_Seq_001.mp4" in r.headers["content-disposition"]
        # 批量导出：序列帧变成视频，其他图片不变
        ids = [a["id"], wall["id"]]
        with zipfile.ZipFile(io.BytesIO(c.post("/api/export/zip", json={"ids": ids, "seq": "mp4"}).content)) as z:
            assert sorted(Path(n).name for n in z.namelist()) == ["HIA_Seq_001.mp4", "Wall_D.png"]
    with zipfile.ZipFile(io.BytesIO(c.post("/api/export/zip", json={"ids": [a["id"]]}).content)) as z:
        assert Path(z.namelist()[0]).name == "HIA_Seq_001.png"
    monkeypatch.setattr(media, "find_ffmpeg", lambda s: None)
    assert "ffmpeg" in c.get(url + "/video?fps=15").json()["detail"]


def _sheet(path: Path, count: int, size=(1024, 512)):
    """count 帧的序列帧：每格 128×128，一个黄点每帧往右挪一点。"""
    from PIL import Image, ImageDraw

    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(count):
        x, y = (i % 8) * 128, (i // 8) * 128
        d.rectangle([x + 20, y + 20, x + 108, y + 108], fill=(40, 90, 200, 255))
        d.ellipse([x + 30 + i * 4, y + 40, x + 60 + i * 4, y + 70], fill=(250, 220, 40, 255))
    im.save(path)
    return path


def test_sniff_sequences(tmp_path):
    """名字认不出种类的图，看内容判断是不是序列帧；帧太少、太小、顶点动画数据都不算。"""
    from zzzlib import frames

    many = frames.sniff(_sheet(tmp_path / "a.png", 14), "ItemBubble_GachaTicket1.png")
    assert json.loads(many)["grid"][3] == 14 and frames.is_seq("ItemBubble_GachaTicket1.png", many)
    few = frames.sniff(_sheet(tmp_path / "b.png", 4), "Fish_Shell.png")
    assert not frames.is_seq("Fish_Shell.png", few)
    assert not frames.is_seq("NPC_Male_Size03_AnimationTexture.png", many)
    assert frames.sniff(_sheet(tmp_path / "c.png", 2, (256, 128)), "Small.png") is None
    assert not frames.is_seq("x.png", None) and not frames.is_seq("x.png", "坏的")


def test_sniffed_sequence_survives_rebuild(env):
    """看内容认出的序列帧，规则变化重新分类时还是序列帧；解包时选了序列帧就要全部导出才看得到它们。"""
    from zzzlib import category, frames
    from zzzlib.db import Database

    tmp, _settings = env
    db = Database(tmp / "lib" / "library.db")
    seq = frames.record(1, frames.Grid(128, 128, 8, 14))
    with db.write() as c:
        src = c.execute("INSERT INTO sources(key, kind, location, size, fingerprint) VALUES ('1.blk', 'blk', 'x', 1, 'f')").lastrowid
        for i, (name, saved) in enumerate([("ItemBubble_IconCoin.png", seq), ("Tex.png", frames.record(1, None))]):
            c.execute(
                "INSERT INTO assets(kind, uid, name, folder, source_id, category, frames) VALUES ('image', ?, ?, 'x/Texture2D/1', "
                + str(src) + ", 'other', ?)",
                (f"image:{i}", name, saved),
            )
        c.execute("DELETE FROM meta WHERE key='category_rules'")
    category.rebuild(db)
    assert {r["name"]: r["category"] for r in db.query("SELECT name, category FROM assets")} == {
        "ItemBubble_IconCoin.png": "seq", "Tex.png": "other",
    }
    assert category.texture_name_filters(frozenset({"seq/其他"}), set()) is None
    assert category.texture_name_filters(frozenset({"ui/story"}), set()) is not None


def test_mindscape_groups():
    from zzzlib.category import find_groups

    def row(i, name, folder="x/Sprite/1", source=1, w=1786, h=834):
        return {"id": i, "name": name, "folder": folder, "source_id": source, "width": w, "height": h}

    rows = [
        row(1, "Mindscape_1011_1.png", source=2, w=2500), row(2, "Mindscape_1011_2.png"), row(3, "Mindscape_1011_3.png"),
        row(4, "Mindscape_1011_3.png", "x/Texture2D/1", w=2580, h=1080), row(5, "Mindscape_1021_3.png"), row(6, "Mindscape_Bg_1.png"),
    ]
    groups = find_groups(rows)
    assert list(groups) == [3] and sorted(groups[3]) == [1, 2, 3, 4]


def test_weapon_gacha_groups():
    """音擎抽卡用的 _GaCha 小图和音擎图是同一张，跨来源文件合并；抽卡大图 GachaEF 不合并。"""
    from zzzlib.category import find_groups

    def row(i, name, source, w, folder="x/Sprite/1"):
        return {"id": i, "name": name, "folder": folder, "source_id": source, "width": w, "height": w}

    rows = [
        row(1, "Weapon_S_1191.png", 1, 373), row(2, "Weapon_S_1191.png", 1, 400, "x/Texture2D/1"),
        row(3, "Weapon_S_1191Big.png", 2, 203), row(4, "Weapon_S_1191_GaCha.png", 3, 115),
        row(5, "Weapon_S_1191_GaCha.png", 3, 120, "x/Texture2D/3"), row(6, "Weapon_S_1191_GachaEF.png", 4, 940),
        row(7, "Weapon_S_1211.png", 1, 383), row(8, "Weapon_S_1211Smal.png", 5, 77),  # 游戏里拼错的 Small
    ]
    groups = find_groups(rows)
    assert list(groups) == [1, 7] and sorted(groups[1]) == [1, 2, 3, 4, 5] and sorted(groups[7]) == [7, 8]


def test_merge_versions(env, monkeypatch):
    """同一张图的不同版本合成一张；重新解包后重算；旧素材库自动归类。"""
    tmp, settings = env
    blk = "\n".join([
        "Sprite/Callingcard59.png|15|14", "Sprite/Callingcard59Big.png|25|24", "Sprite/Callingcard59Small.png|8|7",
        "Texture2D/Callingcard59.png|16|16",
        "Sprite/Cover01.png|192|108", "Sprite/CoverSmall01.png|25|19",  # 长宽比不同，不合并
        "Sprite/Bg01.png|10|10",
        "Texture2D/Wall_D.png|16|16",
    ])
    # 普通界面图跨文件同名多半是不同的图，名片这类才跨文件合并
    blocks = {"1.blk": blk, "2.blk": "Sprite/Bg01.png|10|10\nSprite/Callingcard59.png|12|12\nTexture2D/Wall_D.png|16|16"}
    game = make_game(tmp, blocks)
    s = settings.save({"game_dir": str(game), "library_dir": str(tmp / "lib"), "animestudio_cli": tool_path(tmp, "fake_animestudio.py")})
    from fastapi.testclient import TestClient
    from zzzlib import db as db_mod
    from zzzlib import unpack
    from zzzlib.app import app

    c = TestClient(app)

    def unpack_images():
        job = run_job(lambda j: unpack.run_unpack(j, s, ["image"]))
        assert job.status == "done", list(job.log)

    def get(**params):
        r = c.get("/api/assets", params={"merge": True, **params}).json()
        assert sorted(i["id"] for i in r["items"]) == sorted(c.get("/api/assets/ids", params={"merge": True, **params}).json())
        assert r["total"] == len(r["items"])
        return sorted(i["name"] for i in r["items"]), r["items"]

    merged = ["Bg01.png", "Bg01.png", "Callingcard59Big.png", "Cover01.png", "CoverSmall01.png", "Wall_D.png"]
    unpack_images()
    assert get()[0] == merged
    assert c.get("/api/assets").json()["total"] == 11
    assert c.get("/api/roles").json() == []
    names, items = get(topic="collect")
    assert names == ["Callingcard59Big.png"] and items[0]["sizes"] == 3
    assert len(c.get(f"/api/assets/{items[0]['id']}").json()["versions"]) == 5
    assert [i["name"] for i in get(category="ui", topic="misc")[1]] == ["Bg01.png", "Bg01.png", "Cover01.png", "CoverSmall01.png"]
    assert get(q="59Small")[0] == ["Callingcard59Small.png"]  # 只命中小图时也能找到
    assert get(folder="_无容器/Texture2D")[0] == ["Callingcard59.png", "Wall_D.png"]
    st = c.get("/api/stats", params={"merge": True}).json()
    assert st["categories"] == {"ui": 5, "model": 1} and st["topics"] == {"ui": {"collect/名片图标": 1, "misc": 4}, "model": {"其他": 1}}
    assert c.get("/api/stats").json()["topics"]["ui"]["collect/名片图标"] == 5

    # 旧素材库：重新打开时自动归类
    with db_mod.get_db(s.library_path).write() as w:
        w.execute("UPDATE assets SET topic=NULL, group_id=NULL")
        w.execute("UPDATE meta SET value='1' WHERE key='category_rules'")
    monkeypatch.setattr(db_mod, "_db", None)
    assert get()[0] == merged

    # 代表图从游戏里消失：换一张当代表
    game = make_game(tmp / "new", {**blocks, "1.blk": blk.replace("Sprite/Callingcard59Big.png|25|24\n", "")}, version="3.5.0")
    s = settings.save({"game_dir": str(game)})
    unpack_images()
    assert get(topic="collect")[0] == ["Callingcard59.png"]
    assert get(removed=True)[0] == ["Callingcard59Big.png"]


def test_models(env, monkeypatch):
    """按对照表找到贴图用在哪个模型上；没解过的部件现场解，游戏更新后文件没了要说明原因。"""
    from fastapi.testclient import TestClient
    from zzzlib import app as app_mod, db as db_mod, models, unpack

    tmp, settings = env
    game = make_game(tmp, {"1.blk": "Texture2D/Ann_Body_D.png|8|8\nTexture2D/Ann_Body_N.png|8|8\nTexture2D/Other_D.png|8|8\nMesh/Mesh_Ann_Body|0|0"})
    lib = tmp / "lib"
    s = settings.save({
        "game_dir": str(game), "library_dir": str(lib), "animestudio_cli": tool_path(tmp, "fake_animestudio.py"), "workers": 2,
    })
    assert run_job(lambda j: unpack.run_unpack(j, s, ["image"])).status == "done"
    part = lambda name, file: {"name": name, "mesh": f"Mesh_{name}", "file": file, "textures": ["Ann_Body_D", None]}  # noqa: E731
    table = {"version": "99.0", "models": [{"name": "Ann", "parts": [part("Ann_Body", "1.blk"), part("Ann_Weapon", "gone.blk")]}]}
    (lib / "models.json").write_text(json.dumps(table), "utf-8")

    c = TestClient(app_mod.app)
    ids = {r["name"]: r["id"] for r in db_mod.get_db(lib).query("SELECT id, name FROM assets")}
    has = {n: c.get(f"/api/assets/{i}").json()["model"] for n, i in ids.items()}
    assert has == {"Ann_Body_D.png": "Ann", "Ann_Body_N.png": "Ann", "Other_D.png": None}
    (model,) = c.get(f"/api/assets/{ids['Ann_Body_N.png']}/models").json()
    assert [(p["name"], p["on"], p["textures"]) for p in model["parts"]] == [
        ("Ann_Body", True, [ids["Ann_Body_D.png"], None]), ("Ann_Weapon", False, [ids["Ann_Body_D.png"], None]),
    ]
    assert [models.topic(n) for n in ("Ann", "Monster_Ann", "NPC_Ann", "Bangboo_Ann", "NPC_Annboo", "NPC_BangbooAnn")] == [
        "角色模型", "敌人模型", "NPC 模型", "邦布模型", "邦布模型", "邦布模型",
    ]
    assert c.get("/api/models/Ann/Ann_Body").text.startswith("v 0 0 0")
    r = c.get("/api/models/Ann/Ann_Weapon")
    assert r.status_code == 422 and "解包" in r.json()["detail"]

    # 游戏版本和对照表不同：重新查找，再把模型全部解出来
    table["models"][0]["parts"].pop()
    monkeypatch.setattr(models, "_scan", lambda *a: table["models"])
    job = run_job(lambda j: unpack.run_unpack(j, s, ["model"]))
    assert job.status == "done" and job.stats["model"]["added"] == 1
    assert json.loads((lib / "models.json").read_text("utf-8"))["version"] == "3.4.0"


def test_model_cards(env):
    """同一个模型的贴图在列表里合成一张，封面由浏览器画好存进来，导出时带上全部贴图。"""
    import io as _io
    from PIL import Image
    from fastapi.testclient import TestClient
    from zzzlib import app as app_mod, unpack

    tmp, settings = env
    names = ("Ann_Body_D", "Ann_Body_N", "Ann_Face_D", "Other_D")
    game = make_game(tmp, {"1.blk": "@".join(f"Texture2D/{n}.png|8|8" for n in names).replace("@", chr(10))})
    lib = tmp / "lib"
    lib.mkdir()
    parts = [{"name": n, "mesh": n, "file": "1.blk", "textures": [f"{n}_D"]} for n in ("Ann_Body", "Ann_Face")]
    (lib / "models.json").write_text(json.dumps({"version": "99.0", "models": [{"name": "Ann", "parts": parts}]}), "utf-8")
    s = settings.save({
        "game_dir": str(game), "library_dir": str(lib), "animestudio_cli": tool_path(tmp, "fake_animestudio.py"),
        "export_dir": str(tmp / "out"), "workers": 1,
    })
    assert run_job(lambda j: unpack.run_unpack(j, s, ["image"])).status == "done"

    c = TestClient(app_mod.app)
    cards = lambda merge: {i["name"]: i for i in c.get("/api/assets", params={"merge": merge}).json()["items"]}  # noqa: E731
    assert len(cards(False)) == 4 and not any("model" in i for i in cards(False).values())
    card = cards(True)["Ann_Body_D.png"]
    assert len(cards(True)) == 2 and card["sizes"] == 3 and card["model"] == {"name": "Ann", "thumb": 0}
    assert c.get("/api/stats", params={"merge": True}).json()["topics"]["model"] == {"角色模型": 1, "其他": 1}
    assert [v["name"] for v in c.get(f"/api/assets/{card['id']}").json()["versions"]] == ["Ann_Body_D.png", "Ann_Body_N.png", "Ann_Face_D.png"]

    assert c.get("/api/models/Ann/thumb").status_code == 404
    png = _io.BytesIO()
    Image.new("RGBA", (600, 600)).save(png, "PNG")
    put = lambda name, data: c.put(f"/api/models/{name}/thumb", content=data, headers={"Content-Type": "image/png"}).status_code  # noqa: E731
    assert (put("Ann", png.getvalue()), put("Ann", b"x"), put("Bob", png.getvalue())) == (200, 422, 422)
    assert c.get("/api/models/Ann/thumb").status_code == 200 and cards(True)["Ann_Body_D.png"]["model"]["thumb"]

    assert c.post("/api/export/folder", json={"ids": [card["id"]], "merge": True}).json()["ok"] == 3
    assert c.post("/api/export/folder", json={"ids": [card["id"]]}).json()["ok"] == 1


def test_model_map(tmp_path):
    """资源清单按行读，路径只留文件名。"""
    from zzzlib import models

    p = tmp_path / "map.json"
    p.write_text(json.dumps([{"Name": "a: b", "Container": "", "Source": "E:\\x\\1.blk", "PathID": -5, "Type": "Mesh"}], indent=2), "utf-8")
    assert list(models.read_map(p)) == [("Mesh", "a: b", "1.blk", -5)]


def test_align():
    """部件和脸有同一根骨骼但方向不同时，算出转正用的矩阵；隔着别的部件连起来的也算。整个躺着的扶起来。"""
    from zzzlib import models

    same = [[1.0, 0, 0, 5], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    moved = [[1.0, 0, 0, 7], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    turned = [[1.0, 0, 0, 5], [0, 0, -1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]]
    parts = {"Body": {1: turned, 2: turned, 3: turned}, "Face": {1: same}, "Tail": {3: turned}, "Hair": {1: same, 4: same}, "Gun": {9: same}, "Hat": {4: moved}}
    assert models.align(parts) == {
        "Body": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1],
        "Tail": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1],
        "Hat": [1, 0, 0, -2, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
    }
    stand = [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]
    assert models.align({"Body": {1: same}}, {"Body": [(-1, 1), (0, 2), (-0.3, 0.3)]}) == {"Body": stand}
    assert models.align({"Body": {1: same}}, {"Body": [(-1, 1), (-0.3, 0.3), (0, 2)]}) == {}
    nothing = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]  # 占位的骨骼不算
    assert models.align({"Face": {1: turned}, "Eye": {1: nothing}}) == {}


def test_spares():
    """一个敌人的几套外观放在同一个模型里时只留一套，本来就挨着的部件不动。"""
    from zzzlib import models

    body, head = [(-1, 1), (-1, 1), (0, 2)], [(-0.3, 0.3), (-0.3, 0.3), (1.5, 2)]
    boxes = {
        "Monster_Ann": body, "Monster_AnnGrey": body, "Monster_AnnGrey_Badge": [(0, 0.1)] * 3, "Monster_Ann_Head": head,
        "Ann_Hair_01": head, "Ann_Hair_02": head, "Ann_Arm_1": [(1, 2), (0, 1), (0, 1)], "Ann_Arm_2": [(1, 2), (0, 1), (0.2, 1.2)],
    }
    assert models.find_spares("Monster_Ann", boxes) == {"Monster_AnnGrey", "Monster_AnnGrey_Badge", "Ann_Hair_02"}


def test_atlas_named_frames_bottom_up():
    """名字写了 _500x800_atlas_16384x8192_N 的图：缩小过、从左下角往上排、最上一行被切掉一截。"""
    from PIL import Image
    from zzzlib import frames

    # 原图 16384 宽缩成 4096，每帧 600x830 → 150x207.5，一行 27 帧；12 帧排两行
    im = Image.new("RGBA", (4096, 400))
    for i in range(30):
        x, y = (i % 27) * 150, 400 - (i // 27 + 1) * 207.5
        im.paste((i * 8, 0, 0, 255), (round(x), max(0, round(y)), round(x) + 150, round(y + 207.5)))
    grid = frames.detect(im, "116_100100022_600x830_atlas_16384x8192_30.png")
    assert grid == (150, 207.5, 27, 30, True)
    out = list(frames.split(im, grid))
    assert len(out) == 30 and all(f.size == (150, 208) for f in out)
    assert out[0].getpixel((75, 100))[0] == 0 and out[28].getpixel((75, 150))[0] == 28 * 8
    assert out[28].getpixel((75, 5))[3] == 0  # 被切掉的上半截留空


def test_tv_sized_sequences_go_to_hollow_tv():
    """名字认不出的序列帧，每帧是空洞电视的画面大小（256x188，可能缩小过）就归到空洞电视。"""
    from zzzlib import category, frames

    tv = frames.record(1, frames.Grid(256, 188, 4, 16))
    assert category.topic_of("Devilboo_Down.png", "seq", tv) == "空洞电视"
    assert category.unit_of("Devilboo_Down.png", "seq", frames.record(1, frames.Grid(128, 94, 8, 30))) == "seq/空洞电视"
    assert category.topic_of("Devilboo_Down.png", "seq", frames.record(1, frames.Grid(256, 256, 4, 16))) == "其他"
    assert category.topic_of("Devilboo_Down.png", "seq") == "其他"
    assert category.topic_of("Gacha_Foo.png", "seq", tv) == "抽卡"  # 名字认得出的按名字


def test_minigame_sequences():
    """小游戏：名字里的帧数后面还有后缀或空格；同一来源文件里名字认不出的序列帧也算小游戏。"""
    from PIL import Image
    from zzzlib import category, frames

    assert category.classify("x", "vehicle_5_move_size_256_256_8f_back.png", set()) == "seq"
    assert category.topic_of("vehicle_4_move_size_256_256_16f .png", "seq") == "小游戏"
    assert category.topic_of("Bullet_Common8_Loop.png", "seq") == category.topic_of("BOSS_1_END.png", "seq") == "小游戏"
    assert frames.detect(Image.new("RGBA", (1024, 512)), "vehicle_5_move_size_256_256_8f_back.png") == (256, 256, 4, 8, False)

    class Db:
        rows = [
            {"id": 1, "name": "vehicle_1_idle_size_256_256_4f_back.png", "source_id": 7},
            {"id": 2, "name": "MineBoom.png", "source_id": 7},
            {"id": 3, "name": "MineBoom.png", "source_id": 8},
        ]
        rows = [{"folder": "f", "width": 1, "height": 1, "size": 1, "category": "seq", "topic": None, "role": None,
                 "title": None, "group_id": None, "frames": None, **r} for r in rows]
        path = Path("nowhere/library.db")
        changes = []

        def query(self, *_):
            return self.rows

        def write(self):
            db = self

            class C:
                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    pass

                def execute(self, *_):
                    pass

                def executemany(self, _sql, rows):
                    db.changes += rows
            return C()

    db = Db()
    category.regroup(db)
    assert {r[-1]: r[0] for r in db.changes} == {1: "小游戏", 2: "小游戏", 3: "其他"}


def test_relic_sequences():
    from zzzlib import category

    for name in ("AbyssS2_Relic_001.png", "AbyssS2_Relic_Kafka1.png", "Zenkov_Relic_004.png", "Coop_Relic_002.png"):
        assert category.classify("x", name, set()) == "seq"
        assert category.topic_of(name, "seq") == "遗物"


def test_bangboo_web_and_camp_icons():
    from zzzlib import category

    assert category.topic_of("BangbooMicroWebRoleCircle3129.png") == "bangboo/头像"
    assert category.topic_of("BangbooMicroWebRole3129.png") == "bangboo/照片"
    assert category.topic_of("BangbooMicroWebRoleBg02.png") == "misc"
    assert category.topic_of("IconCampE.S.D.png") == category.topic_of("SocialCircle_HeadIcon_2013.png") == "role/阵营图标"


def test_npc_bubbles():
    from zzzlib import category

    assert category.topic_of("IconNPCBubble14.png") == category.topic_of("IconNpcBubble_Inside01.png") == "bubble/NPC 气泡"
    assert category.topic_of("IconMissionBubble31.png") == "bubble/任务气泡"


def test_map_pics():
    from zzzlib import category

    assert category.topic_of("Map14_Pic.png") == "scene/地图图标"
    assert category.topic_of("Map14_Pic_Bg.png") == "misc"
