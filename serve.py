# -*- coding: utf-8 -*-
"""把 reports/latest.html 挂成本地网页，并提供一个改阈值的设置页。

用法：
  python serve.py              # http://127.0.0.1:8765/   设置页 /settings
  python serve.py --lan        # 允许同 Wi-Fi 的手机访问
  python serve.py --port 9000
"""
from __future__ import annotations

import argparse
import html
import http.server
import json
import socket
import subprocess
import sys
import urllib.parse
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
sys.path.insert(0, str(ROOT))

from radar import config as cfgmod  # noqa: E402

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f1115;color:#e8eaed;font:15px/1.6 "Microsoft YaHei","PingFang SC",system-ui,sans-serif}
.wrap{max-width:820px;margin:0 auto;padding:28px 20px 70px}
h1{font-size:21px;margin:0 0 6px}
.sub{color:#8b93a1;font-size:13px;margin-bottom:22px}
.card{background:#161a21;border:1px solid #242a34;border-radius:14px;padding:18px;margin-bottom:16px}
h2{font-size:14px;color:#cfd5df;margin:0 0 12px;font-weight:600}
label{display:block;color:#8b93a1;font-size:12px;margin-bottom:4px}
input[type=number],input[type=text],textarea{width:100%;background:#0f1115;border:1px solid #2a313c;color:#e8eaed;
  border-radius:8px;padding:7px 10px;font-size:14px;font-family:inherit}
input:focus,textarea:focus{outline:none;border-color:#3d6ff5}
.row{display:flex;gap:12px;align-items:flex-end;margin-bottom:10px}
.row>div{flex:1}
button{background:#3d6ff5;color:#fff;border:0;border-radius:9px;padding:10px 18px;font-size:14px;cursor:pointer;font-weight:600}
button.ghost{background:#232936;color:#cfd5df}
button:hover{filter:brightness(1.1)}
a{color:#7fb2ff;text-decoration:none}
.ok{background:#12251a;border:1px solid #1f4a30;color:#6ee7a8;border-radius:10px;padding:10px 14px;margin-bottom:16px;font-size:13px}
.err{background:#2a1214;border:1px solid #4a1f24;color:#ff8b8b;border-radius:10px;padding:10px 14px;margin-bottom:16px;font-size:13px}
.hint{color:#6c7480;font-size:12px;margin-top:8px}
code{background:#0f1115;padding:1px 6px;border-radius:5px;color:#ffd166}
"""


def _load() -> dict:
    return cfgmod.load()


def render_settings(msg: str = "", err: str = "") -> str:
    cfg = _load()
    det = cfg["detect"]
    brands = cfg["brands"]
    watch = cfg.get("watch") or []

    rows = []
    for b in brands:
        f = b.get("focus") or {}
        pats = "、".join(f.get("patterns") or []) or "（无）"
        rows.append(f"""
        <div class="row">
          <div style="flex:0 0 90px"><label>品牌</label><div style="padding:7px 0">{html.escape(b['name'])}</div></div>
          <div><label>白菜线 ¥</label>
            <input type="number" step="0.1" name="floor__{html.escape(b['name'])}" value="{float(b.get('floor', 0)):g}"></div>
          <div><label>重点规格 {html.escape(pats)} ≤ ¥</label>
            <input type="number" step="0.1" name="ceiling__{html.escape(b['name'])}" value="{float(f.get('ceiling') or 0):g}"></div>
        </div>""")

    watch_txt = "\n".join(
        f"{w.get('contains','')}|{w.get('brand','')}|{float(w.get('max_price') or 0):g}" for w in watch
    )

    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>阈值设置 · 团购雷达</title><style>{CSS}</style></head><body><div class="wrap">
<h1>阈值设置</h1>
<div class="sub">改完点保存，下一轮扫描生效 · <a href="/">← 回报告</a></div>
{('<div class="ok">' + html.escape(msg) + '</div>') if msg else ''}
{('<div class="err">' + html.escape(err) + '</div>') if err else ''}
<form method="post" action="/settings">
  <div class="card">
    <h2>品牌线</h2>
    {''.join(rows)}
    <div class="hint">重点规格的阈值填 0 = 只打 ⭐ 不额外提醒。</div>
  </div>

  <div class="card">
    <h2>全局</h2>
    <div class="row">
      <div><label>只看这个价以内（0 = 不限）</label>
        <input type="number" step="0.1" name="max_price" value="{float(det.get('max_price') or 0):g}"></div>
      <div><label>低于这个价忽略（代金券凑数）</label>
        <input type="number" step="0.1" name="min_price" value="{float(det.get('min_price') or 0):g}"></div>
    </div>
  </div>

  <div class="card">
    <h2>指定商品线（每行一条：关键词|品牌|价格，品牌可留空）</h2>
    <textarea name="watch" rows="4" placeholder="随心配4+2|麦当劳|30">{html.escape(watch_txt)}</textarea>
    <div class="hint">例：<code>3+2|塔斯汀|25</code>。这条线优先于全局上限。</div>
  </div>

  <div class="card">
    <button type="submit">保存</button>
    <button type="submit" class="ghost" name="sync" value="1">保存并同步到 GitHub</button>
    <div class="hint">「同步」会用本机 git 把 config.json 提交并推上去，云端下一轮就按新阈值跑。</div>
  </div>
</form>
<div class="sub">当前生效：{html.escape(_threshold_text(cfg))}</div>
</div></body></html>"""


def _threshold_text(cfg: dict) -> str:
    from radar.cli import threshold_text
    return threshold_text(cfg)


def _apply_form(form: dict) -> tuple[bool, str]:
    cfg = _load()
    det = cfg["detect"]
    try:
        if "max_price" in form:
            det["max_price"] = float(form["max_price"] or 0)
        if "min_price" in form:
            det["min_price"] = float(form["min_price"] or 0)

        for b in cfg["brands"]:
            key_f = f"floor__{b['name']}"
            if key_f in form:
                b["floor"] = float(form[key_f] or 0)
            key_c = f"ceiling__{b['name']}"
            if key_c in form:
                f = b.setdefault("focus", {"patterns": [], "ceiling": 0})
                f["ceiling"] = float(form[key_c] or 0)

        if "watch" in form:
            items = []
            for line in form["watch"].splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.replace("｜", "|").split("|")]
                if len(parts) < 3:
                    return False, f"格式不对：{line}（要 关键词|品牌|价格）"
                kw, brand, price = parts[0], parts[1], parts[2]
                try:
                    cap = float(price)
                except ValueError:
                    return False, f"价格不是数字：{line}"
                items.append({"contains": kw, "brand": brand, "max_price": cap})
            cfg["watch"] = items
    except ValueError as e:
        return False, f"数字格式不对：{e}"

    cfgmod.save(cfg)
    return True, "已保存"


def _git_sync() -> tuple[bool, str]:
    git = "D:\\Git\\cmd\\git.exe" if Path("D:\\Git\\cmd\\git.exe").exists() else "git"

    def run(args, timeout=120):
        return subprocess.run([git] + args, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)

    run(["add", "config.json"])
    staged = run(["diff", "--cached", "--quiet"]).returncode != 0
    if staged:
        c = run(["-c", "core.autocrlf=false", "commit", "-m", "web: 更新阈值"])
        if c.returncode != 0:
            return False, (c.stderr or c.stdout).strip()[-300:]
    p = run(["push", "origin", "main"])
    if p.returncode != 0:
        return False, (p.stderr or p.stdout).strip()[-300:]
    return True, "已推送到 GitHub" if staged else "没有改动，已跳过推送"


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send_report()
        if path == "/latest.html":
            return self._send_report()
        if path == "/settings":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            msg = "已保存" if q.get("saved") else ""
            return self._send_html(render_settings(msg=msg))
        return super().do_GET()

    def _send_report(self):
        """报告页插一个「⚙ 阈值」浮动按钮，方便随手改。"""
        f = REPORTS / "latest.html"
        if not f.exists():
            return self._send_html("<h1>还没有报告</h1><p>先跑一次 python radar.py scan</p>", status=404)
        content = f.read_text(encoding="utf-8")
        bar = (
            "<a href='/settings' style='position:fixed;right:18px;bottom:18px;z-index:9;"
            "background:#3d6ff5;color:#fff;padding:10px 16px;border-radius:999px;"
            "text-decoration:none;font:600 14px/1 \"Microsoft YaHei\",sans-serif;"
            "box-shadow:0 4px 16px rgba(0,0,0,.4)'>⚙ 阈值</a>"
        )
        if "</body>" in content:
            content = content.replace("</body>", bar + "</body>")
        self._send_html(content)

    def do_POST(self):  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if path != "/settings":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace")
        form = {k: v[0] for k, v in urllib.parse.parse_qs(body, keep_blank_values=True).items()}

        ok, msg = _apply_form(form)
        if ok and form.get("sync"):
            ok2, msg2 = _git_sync()
            ok, msg = ok2, ("已保存；" + msg2 if ok2 else "已保存，但同步失败：" + msg2)
        if not ok:
            return self._send_html(render_settings(err=msg), status=400)
        self.send_response(303)
        self.send_header("Location", "/settings?saved=1")
        self.end_headers()

    def _send_html(self, content: str, status: int = 200):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()

    def log_message(self, fmt, *args):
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
    p = argparse.ArgumentParser(description="团购雷达报告网页 + 阈值设置")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--lan", action="store_true", help="绑定 0.0.0.0，允许局域网访问")
    args = p.parse_args()

    REPORTS.mkdir(parents=True, exist_ok=True)
    if not (REPORTS / "latest.html").exists():
        print("还没有报告，先跑一次：python radar.py scan")

    bind = "0.0.0.0" if args.lan else "127.0.0.1"
    handler = partial(Handler, directory=str(REPORTS))
    with http.server.ThreadingHTTPServer((bind, args.port), handler) as httpd:
        print(f"报告：  http://127.0.0.1:{args.port}/")
        print(f"设置：  http://127.0.0.1:{args.port}/settings")
        if args.lan:
            print(f"手机：  http://{lan_ip()}:{args.port}/settings")
        print("Ctrl+C 停止。")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
