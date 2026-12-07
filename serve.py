# -*- coding: utf-8 -*-
"""把 reports/latest.html 挂成本地网页，浏览器 / 手机随时看。

用法：
  python serve.py              # http://127.0.0.1:8765/
  python serve.py --lan        # 同时允许同 Wi-Fi 的手机访问
  python serve.py --port 9000
"""
from __future__ import annotations

import argparse
import http.server
import socket
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            self.path = "/latest.html"
        return super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()

    def log_message(self, fmt, *args):  # 安静点，只留错误
        pass


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main() -> int:
    p = argparse.ArgumentParser(description="团购雷达报告网页")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--lan", action="store_true", help="绑定 0.0.0.0，允许局域网访问")
    args = p.parse_args()

    REPORTS.mkdir(parents=True, exist_ok=True)
    if not (REPORTS / "latest.html").exists():
        print("还没有报告，先跑一次：python radar.py scan")

    bind = "0.0.0.0" if args.lan else "127.0.0.1"
    handler = partial(Handler, directory=str(REPORTS))
    with http.server.ThreadingHTTPServer((bind, args.port), handler) as httpd:
        print(f"报告网页： http://127.0.0.1:{args.port}/")
        if args.lan:
            print(f"手机访问： http://{lan_ip()}:{args.port}/")
        print("Ctrl+C 停止。报告会在每次 scan 后自动更新，刷新页面即可。")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
