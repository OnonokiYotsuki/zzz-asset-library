"""界面原型：python prototypes/serve.py，然后打开 http://127.0.0.1:8770

素材来自正在运行的素材库（8765 端口）。这里只转发读取请求，原型里的收藏、导出都不会改动素材库。
"""
import shutil
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BACKEND = "http://127.0.0.1:8765"
PASS = ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Cache-Control", "ETag")


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # 复用连接，缩略图多的时候快很多

    def do_GET(self):
        if not self.path.startswith("/api/"):
            return super().do_GET()
        headers = {"Range": self.headers["Range"]} if self.headers["Range"] else {}
        try:
            r = urllib.request.urlopen(urllib.request.Request(BACKEND + self.path, headers=headers))
        except urllib.error.HTTPError as e:
            r = e
        except OSError:
            return self.send_error(502, "library is not running")
        with r:
            self.send_response(r.status)
            for k in PASS:
                if r.headers[k]:
                    self.send_header(k, r.headers[k])
            if not r.headers["Content-Length"]:
                self.send_header("Connection", "close")
            self.end_headers()
            try:
                shutil.copyfileobj(r, self.wfile)
            except ConnectionError:
                self.close_connection = True  # 浏览器提前关掉了（比如拖动进度条）

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("原型：http://127.0.0.1:8770")
    ThreadingHTTPServer(("127.0.0.1", 8770), partial(Handler, directory=Path(__file__).parent)).serve_forever()
