"""序列帧：一段动画的每一帧按格子拼在一张大图里。识别格子，生成动图和视频。

格子大小没有记录，只能从画面里认：相邻两帧很像，所以把图平移正好一格时，和原图的差别会突然变小。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops

VERSION = 4  # 改了识别方法就加一，已经存下的结果会重新识别；api.js 的 cardUrl 也要改
SIZE = 1024  # 在缩小的图上识别就够准了
RATIOS = (188 / 256, 1)  # 游戏里最常见的格子高宽比
TV = (256, 188)  # 空洞电视的画面
BLANK = 5  # 和底色相差不到这么多（0–255）就算空白


class Grid(NamedTuple):
    w: float  # 每帧的宽高，图被整体缩小过时可能带小数
    h: float
    cols: int
    count: int
    flip: bool = False  # 从左下角开始往上一行行排


class Dip(NamedTuple):
    lag: int
    at: float  # 精确到小数的平移距离
    p: float  # 越小越明显


def _mean_diff(a: Image.Image, b: Image.Image) -> float:
    hist = ImageChops.difference(a, b).histogram()
    return sum(i * n for i, n in enumerate(hist) if n) / max(1, a.width * a.height)


def _dips(diff, limit: int, start: int = 8) -> list[Dip]:
    """找出差别突然变小的平移距离。"""
    d = {lag: diff(lag) for lag in range(4, limit + 1)}
    out = []
    for lag in range(start, limit - 2):
        if not (d[lag] <= d[lag - 1] and d[lag] <= d[lag + 1]):
            continue
        near = range(2, max(3, round(lag * 0.08)) + 1)
        before = max(d.get(lag - k, 0) for k in near)
        after = max(d.get(lag + k, 0) for k in near)
        p = d[lag] / (min(before, after or before) or float("inf"))
        # 谷底是 V 形
        at = lag + (d[lag - 1] - d[lag + 1]) / (2 * (max(d[lag - 1], d[lag + 1]) - d[lag]) or 1)
        if p < 0.98:
            out.append(Dip(lag, at, p))
    return out


def _smallest(dips: list[Dip], slack: float) -> Dip | None:
    """差不多明显的里面取最小的：平移两格、三格时也会变小。"""
    best = min((x.p for x in dips), default=0)
    return next((x for x in dips if x.p <= best + slack), None)


def _single(dips: list[Dip], found: Dip) -> Dip:
    """画面会转圈时，隔几格反而最像。如果它的每一等份处也都明显变小，一等份才是一格。"""
    for k in range(round(found.lag / 8), 1, -1):
        parts = [next((x for x in dips if abs(x.lag - found.lag * i / k) <= 1.5 and x.p < 0.8), None) for i in range(1, k)]
        if all(parts):
            return parts[0]
    return found


def _refine(dips: list[Dip], first: Dip) -> float:
    """用平移多格的结果把一格的大小算得更准。"""
    size, k = first.at, 2
    while hit := next((x for x in dips if abs(x.lag - size * k) <= 1.5 and x.p < 0.85), None):
        size, k = hit.at / k, k + 1
    return size


def _snap(x: float, usual) -> float:
    """离常见尺寸很近就取常见尺寸，免得每格差一点越偏越远。"""
    return next((y for y in usual if abs(x - y) <= y * 0.015), x)


def _fits(total: float, size: float) -> bool:
    return abs(total - max(1, round(total / size)) * size) <= 2


def _from_name(name: str, width: int, height: int) -> Grid | None:
    """小游戏的图在名字里写了每帧大小和帧数，如 companion_80_idle_size_256_256_8f。"""
    m = re.search(r"_size_(\d+)_(\d+)_(\d+)f(?:[._\s]|$)", name)
    if not m:
        return None
    fw, fh, count = map(int, m.groups())
    # 图可能被整体缩小过，取放得下全部帧的最大格子
    for cols in range(1, count + 1):
        w = width / cols
        h = w * fh / fw
        if cols * int(height / h + 0.01) >= count:
            return Grid(w, h, cols, count)
    return None


def _from_atlas(name: str, width: int) -> Grid | None:
    """活动小人的图写了每帧大小、原图大小和帧数，如 waiting_100100022_500x800_atlas_16384x8192_201。
    从左下角开始一行行往上排，最上面一行没排满；图缩小过，最上面一行还可能被切掉一点。"""
    m = re.search(r"_(\d+)x(\d+)_atlas_(\d+)x\d+_(\d+)(?:\.|$)", name)
    if not m:
        return None
    fw, fh, aw, count = map(int, m.groups())
    s = width / aw
    return Grid(fw * s, fh * s, max(1, aw // fw), count, True)


def detect(im: Image.Image, name: str = "") -> Grid | None:
    """认不出，或者只有一帧时返回 None。"""
    grid = _from_name(name, im.width, im.height) or _from_atlas(name, im.width)
    if grid:
        return grid if grid.count > 1 else None
    s = max(1, -(-max(im.size) // SIZE))
    w, h = im.width // s, im.height // s
    if min(w, h) < 16:
        return None
    im = im.convert("RGBA")
    # 透明是 0，不透明的黑色是 64，这样两者也分得开
    gray = im.convert("RGB").convert("L", (1 / 3, 1 / 3, 1 / 3, 0)).point([round(64 + x * 0.749) for x in range(256)])
    v = ImageChops.multiply(gray, im.getchannel("A")).reduce(s).crop((0, 0, w, h))

    bg = v.getpixel((w - 1, h - 1))
    content = v.point([255 if abs(x - bg) > BLANK else 0 for x in range(256)])
    used = (content.getbbox() or (0, 0, 0, h))[3]  # 去掉底部没用到的空白

    part = v.crop((0, 0, w, used)).resize((w, max(1, used // 3)), Image.Resampling.NEAREST)
    xs = _dips(
        lambda lag: _mean_diff(part.crop((0, 0, w - lag, part.height)), part.crop((lag, 0, w, part.height))),
        int(w * 0.52),
        max(8, round(w / 36)),  # 再小的多半是画面里的网点
    )
    first = _smallest(xs, 0.15)
    tv_w, tv_h = TV[0] / s, TV[1] / s
    is_tv = used < h and w >= tv_w * 2 and _fits(used, tv_h)
    found = first is not None and first.p <= (0.45 if is_tv else 0.85)
    if not found and not is_tv:
        return None
    cw = _snap(_refine(xs, first), [2**k / s for k in range(4, 11)]) if found else tv_w
    cols = int((w + 1.5) / cw)

    # 一行的最后一帧和下一行的第一帧是连着的，比上下对比更准
    off = round((cols - 1) * cw)
    width = min(round(cw), w - off)
    left, right = v.crop((0, 0, width, used)), v.crop((off, 0, off + width, used))
    ys = _dips(
        lambda lag: _mean_diff(right.crop((0, 0, width, used - lag)), left.crop((0, lag, width, used))),
        int(used * 0.67),
    )
    strong = _smallest(ys, 0.12)
    strong = strong and _single(ys, strong)
    usual = [r * cw for r in RATIOS if _fits(used, r * cw)]
    ch = next((x for x in usual if any(abs(y.lag - x) <= 1.5 and y.p < 0.95 for y in ys)), None)
    if not ch and is_tv and cw == tv_w and not (strong and strong.p < 0.3):
        ch = tv_h
    if not ch and strong and (strong.p < 0.6 or not usual):
        ch = _refine(ys, strong)
    ch = _snap(ch or (usual[0] if usual else used), [r * cw for r in RATIOS])
    rows = max(1, int((h + 1.5) / ch))

    def blank(i: int) -> bool:
        x, y = i % cols, i // cols
        box = ((x + 0.05) * cw, (y + 0.05) * ch, (x + 0.95) * cw, (y + 0.95) * ch)
        return content.crop(tuple(map(round, box))).getbbox() is None

    count = cols * rows
    while count > 1 and blank(count - 1):  # 末尾的空格子不算
        count -= 1
    return Grid(round(cw * s * 2) / 2, round(ch * s * 2) / 2, cols, count) if count > 1 else None


# 名字认不出种类的图，看内容：切得出这么多帧才算序列帧。少于这个的多半是能平铺的地砖、几条鱼这种
SEQ_MIN_FRAMES = 6
SEQ_MIN_SIDE = 256  # 更小的不看
_not_seq = re.compile(r"AnimationTexture|Font", re.I)  # 顶点动画数据、字体，看着像格子但不是动画


def record(size: int, grid: Grid | None, manual: bool = False) -> str:
    """存进数据库 assets.frames 的格子记录。size 是图片文件大小，图片更新后据此重新识别。"""
    return json.dumps({"size": size, "grid": grid, "manual": manual, "version": VERSION})


def sniff(path: Path, name: str) -> str | None:
    """给名字认不出种类的图识别一次格子，返回格子记录；太小的不看，返回 None。"""
    with Image.open(path) as im:
        if min(im.size) < SEQ_MIN_SIDE:
            return None
        return record(path.stat().st_size, detect(im, name))


def is_seq(name: str, saved: str | None) -> bool:
    """按存下的格子记录，名字认不出种类的这张图算不算序列帧。"""
    try:
        grid = json.loads(saved or "{}").get("grid")
    except ValueError:
        return False
    return bool(grid) and grid[3] >= SEQ_MIN_FRAMES and not _not_seq.search(name)


def is_tv(saved: str | None) -> bool:
    """按存下的格子记录，每帧是不是空洞电视的画面大小（可能整体缩小过）。"""
    try:
        grid = json.loads(saved or "{}").get("grid")
    except ValueError:
        return False
    return bool(grid) and grid[0] <= TV[0] and abs(grid[1] * TV[0] - grid[0] * TV[1]) <= grid[0] * 2


def manual(width: int, height: int, w: float, h: float, count: int = 0, flip: bool = False) -> Grid:
    """按手动填写的每帧宽高排格子，count 为 0 表示放满；flip 表示从左下角往上排。"""
    w, h = min(max(1, w), width), min(max(1, h), height)
    cols = max(1, int(width / w + 0.01))
    most = cols * max(1, int(height / h + 0.01))
    return Grid(w, h, cols, min(count or most, most), flip)


def default_fps(grid: Grid) -> int:
    return 12 if grid.count <= 16 else 24


def split(im: Image.Image, grid: Grid, size: tuple[int, int] | None = None, step: int = 1):
    """逐帧切出来，缩放到 size。"""
    size = size or (round(grid.w), round(grid.h))
    im = im.convert("RGBA").convert("RGBa")  # 先转好，不然每切一帧都要转一次整张图
    for i in range(0, grid.count, step):
        x, y = (i % grid.cols) * grid.w, (i // grid.cols) * grid.h
        if grid.flip:
            y = im.height - y - grid.h
        box = (x, max(0, y), min(x + grid.w, im.width), min(y + grid.h, im.height))
        if y < 0:  # 被切掉的上半截留空
            frame = Image.new("RGBa", (round(grid.w), round(grid.h)))
            frame.paste(im.crop(tuple(map(round, box))), (0, round(-y)))
            yield frame.resize(size, Image.Resampling.BILINEAR).convert("RGBA")
            continue
        yield im.resize(size, Image.Resampling.BILINEAR, box).convert("RGBA")
