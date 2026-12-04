#!/usr/bin/env python3
"""测试用的假 AnimeStudio CLI：读 .blk 文件里的文本行，每行“容器路径|宽|高”生成一张 PNG。

写成 Mesh/名字 的行生成一个 OBJ。路径写成 Texture2D/名字.png 或 Sprite/名字.png 表示没有容器的素材，会按 --types、--names 筛选。"""
import re
import sys
from pathlib import Path

from PIL import Image

args = sys.argv[1:]
blk, out = Path(args[0]), Path(args[1])
assert "--game" in args and args[args.index("--game") + 1] == "ZZZ"
text = blk.read_text("utf-8")
if text.startswith("CRASH"):
    print("System.Exception: boom")
    sys.exit(0)


def option(name):
    if name not in args:
        return []
    rest = args[args.index(name) + 1:]
    return rest[:next((i for i, a in enumerate(rest) if a.startswith("--")), len(rest))]


for line in text.splitlines():
    if not line.strip():
        continue
    container, w, h = line.split("|")
    kind, _, name = container.partition("/")
    if kind in ("Texture2D", "Sprite", "Mesh"):
        if kind not in option("--types"):
            continue
        names = option("--names")
        if names and not any(re.search(n, Path(name).stem, re.I) for n in names):
            continue
    if kind == "Mesh":
        (out / "Mesh").mkdir(exist_ok=True)
        (out / "Mesh" / f"{name}.obj").write_text("v 0 0 0\n", "utf-8")
        continue
    target = out / container if container else out / "Texture2D" / "noname.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (int(w), int(h)), (255, 200, 0, 255)).save(target)
print("Finished exporting")
