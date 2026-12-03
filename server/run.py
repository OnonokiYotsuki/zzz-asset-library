"""启动 ZZZ 素材库：python server/run.py [--port 8765] [--no-browser]"""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    url = f"http://{args.host}:{args.port}"
    print(f"ZZZ 素材库已启动：{url}  （关闭这个窗口即可退出）")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run("zzzlib.app:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
