#!/usr/bin/env python3
"""测试用的假 hoyo-usm：export 时在 -o 目录生成 <文件名>.mp4。"""
import sys
from pathlib import Path

args = sys.argv[1:]
if "--help" in args:
    print("usage: hoyo-usm {check,status,list,probe,export,gui}")
    sys.exit(0)
assert args[0] == "export" and "--game" in args
out = Path(args[args.index("-o") + 1])
src = Path(next(a for a in args if a.endswith(".usm")))
if "Missing" in src.name:
    print("错误：缺 key", file=sys.stderr)
    sys.exit(1)
if "NoKey" in src.name:
    (out / "_export_log_zzz.json").write_text('{"results": [{"msg": "缺密钥"}]}', "utf-8")
    sys.exit(0)
(out / (src.stem + ".mp4")).write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
