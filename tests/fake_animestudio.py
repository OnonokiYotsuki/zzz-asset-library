#!/usr/bin/env python3
"""测试用的假 AnimeStudio CLI：读 .blk 文件里的文本行，每行“容器路径|宽|高”生成一张 PNG。"""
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
for line in text.splitlines():
    if not line.strip():
        continue
    container, w, h = line.split("|")
    target = out / container if container else out / "Texture2D" / "noname.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (int(w), int(h)), (255, 200, 0, 255)).save(target)
print("Finished exporting")
