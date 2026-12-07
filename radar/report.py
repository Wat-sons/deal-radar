# -*- coding: utf-8 -*-
"""HTML 报告生成。"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .models import Hit

BRAND_COLOR = {
    "麦当劳": "#d92b2b",
    "肯德基": "#c8102e",
    "塔斯汀": "#e07b00",
}

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f1115;color:#e8eaed;font:15px/1.6 "Microsoft YaHei","PingFang SC",system-ui,sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;margin:0 0 4px}
.sub{color:#8b93a1;font-size:13px;margin-bottom:22px}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:24px}
.chip{background:#191d24;border:1px solid #262c36;border-radius:999px;padding:6px 14px;font-size:13px;color:#c3c9d4}
.chip b{color:#fff}
h2{font-size:16px;margin:28px 0 12px;color:#cfd5df;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.card{background:#161a21;border:1px solid #242a34;border-radius:14px;padding:16px 16px 14px;position:relative;overflow:hidden}
.card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--c,#444)}
.brand{display:inline-block;font-size:12px;padding:1px 8px;border-radius:6px;background:var(--c,#444);color:#fff;margin-bottom:8px}
.title{font-size:14px;color:#e8eaed;margin-bottom:10px;min-height:42px}
.price{font-size:26px;font-weight:700;color:#ffd166;line-height:1.1}
.price small{font-size:13px;color:#8b93a1;text-decoration:line-through;margin-left:8px;font-weight:400}
.meta{color:#7f8896;font-size:12px;margin-top:8px}
.tags{margin-top:10px;display:flex;gap:6px;flex-wrap:wrap}
.tag{font-size:11px;padding:2px 8px;border-radius:999px;background:#22170f;color:#ffb066;border:1px solid #3a2a1c}
.tag.sku{background:#0f1d17;color:#6ee7a8;border-color:#1d3a2c}
.tag.floor{background:#2a1214;color:#ff8b8b;border-color:#3d1a1e}
.tag.discount{background:#151a2a;color:#8bb4ff;border-color:#1e2742}
a{color:#7fb2ff;text-decoration:none;font-size:12px}
a:hover{text-decoration:underline}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #1e242e}
th{color:#8b93a1;font-weight:500;font-size:12px}
td.p{color:#ffd166;font-weight:600;white-space:nowrap}
.muted{color:#6c7480}
.empty{color:#6c7480;padding:20px;border:1px dashed #2a313c;border-radius:12px}
footer{margin-top:40px;color:#5f6673;font-size:12px}
"""


def _price_cell(h: Hit) -> str:
    d = h.deal
    if d.original_price and d.original_price > d.price:
        return f"<div class='price'>¥{d.price:g}<small>¥{d.original_price:g}</small></div>"
    return f"<div class='price'>¥{d.price:g}</div>"


def render(hits: list[Hit], recent: list, out_path: Path, stats: dict | None = None,
           alerts: list | None = None, focus: list | None = None) -> Path:
    stats = stats or {}
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    scope = ""
    if stats.get("max_price"):
        scope = f"　｜　只看 ¥{stats['max_price']:g} 以内的套餐"
    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>团购雷达 · 白菜价</title>",
        f"<style>{CSS}</style></head><body><div class='wrap'>",
        "<h1>团购雷达 · 白菜价</h1>",
        f"<div class='sub'>生成于 {now}{scope}　数据源：什么值得买（聚合美团 / 抖音 / 京东团购）</div>",
    ]

    chips = [
        f"<span class='chip'>本轮命中 <b>{len(hits)}</b></span>",
        f"<span class='chip'>套餐收录 <b>{stats.get('total', 0)}</b></span>",
        f"<span class='chip'>本轮新增 <b>{stats.get('new', 0)}</b></span>",
    ]
    if stats.get("all"):
        chips.append(f"<span class='chip'>库内全部 <b>{stats['all']}</b></span>")
    for brand, n in (stats.get("by_brand") or {}).items():
        chips.append(f"<span class='chip'>{html.escape(brand)} <b>{n}</b></span>")
    parts.append("<div class='stats'>" + "".join(chips) + "</div>")
    if stats.get("thresholds"):
        parts.append(f"<div class='sub' style='margin-top:-10px'>阈值：{html.escape(stats['thresholds'])}</div>")

    parts.append("<h2>🔥 本轮白菜价</h2>")
    if hits:
        parts.append("<div class='grid'>")
        for h in sorted(hits, key=lambda x: (-x.score, x.deal.price)):
            d = h.deal
            color = BRAND_COLOR.get(d.brand, "#555")
            tags = "".join(
                f"<span class='tag {code}'>{html.escape(text)}</span>" for code, text in h.reasons
            )
            star = (f"<span class='brand' style='--c:#b8860b'>⭐{html.escape(h.focus)}</span> "
                    if h.focus else "")
            when = d.published_at.strftime("%m-%d %H:%M") if d.published_at else ""
            if when.endswith("00:00"):
                when = when[:5]
            parts.append(
                f"<div class='card' style='--c:{color}'>"
                f"<span class='brand' style='--c:{color}'>{html.escape(d.brand)}</span>"
                f"{star}"
                f"<div class='title'>{html.escape(d.title)}</div>"
                f"{_price_cell(h)}"
                f"<div class='tags'>{tags}</div>"
                f"<div class='meta'>{html.escape(d.platform or '')} · {when}</div>"
                f"<div style='margin-top:8px'><a href='{html.escape(d.url)}' target='_blank'>去值得买看详情 ›</a></div>"
                "</div>"
            )
        parts.append("</div>")
    else:
        parts.append("<div class='empty'>这一轮没有跌破阈值的商品。</div>")

    if focus:
        parts.append("<h2>⭐ 重点关注款（4+2 / 3+2 / 4+4）</h2>")
        parts.append("<table><tr><th>价格</th><th>品牌</th><th>商品</th><th>平台</th><th>时间</th><th></th></tr>")
        for f in focus:
            d = dict(f)
            when = (d.get("published_at") or "")[:16].replace("T", " ").replace(" 00:00", "")
            parts.append(
                "<tr>"
                f"<td class='p'>¥{(d.get('price') or 0):g}</td>"
                f"<td>{html.escape(d.get('brand') or '')}</td>"
                f"<td>{html.escape(d.get('title') or '')}</td>"
                f"<td class='muted'>{html.escape(d.get('platform') or '')}</td>"
                f"<td class='muted'>{html.escape(when)}</td>"
                f"<td><a href='{html.escape(d.get('url') or '')}' target='_blank'>详情</a></td>"
                "</tr>"
            )
        parts.append("</table>")

    if alerts:
        parts.append("<h2>🔔 最近 24 小时提醒</h2>")
        parts.append("<table><tr><th>提醒于</th><th>价格</th><th>品牌</th><th>商品</th><th>触发原因</th><th></th></tr>")
        for a in alerts:
            d = dict(a)
            ts = (d.get("sent_at") or "")[5:16].replace("T", " ")
            parts.append(
                "<tr>"
                f"<td class='muted'>{html.escape(ts)}</td>"
                f"<td class='p'>¥{(d.get('alert_price') or 0):g}</td>"
                f"<td>{html.escape(d.get('brand') or '')}</td>"
                f"<td>{html.escape(d.get('title') or '')}</td>"
                f"<td class='muted'>{html.escape(d.get('reasons') or '')}</td>"
                f"<td><a href='{html.escape(d.get('url') or '')}' target='_blank'>详情</a></td>"
                "</tr>"
            )
        parts.append("</table>")

    parts.append("<h2>📋 最近抓到的团购（按时间）</h2>")
    if recent:
        parts.append("<table><tr><th>价格</th><th>品牌</th><th>商品</th><th>平台</th><th>时间</th><th></th></tr>")
        for r in recent:
            d = dict(r)
            price = d.get("price") or 0
            when = (d.get("published_at") or "")[:16].replace("T", " ").replace(" 00:00", "")
            parts.append(
                "<tr>"
                f"<td class='p'>¥{price:g}</td>"
                f"<td>{html.escape(d.get('brand') or '')}</td>"
                f"<td>{html.escape(d.get('title') or '')}</td>"
                f"<td class='muted'>{html.escape(d.get('platform') or '')}</td>"
                f"<td class='muted'>{html.escape(when)}</td>"
                f"<td><a href='{html.escape(d.get('url') or '')}' target='_blank'>详情</a></td>"
                "</tr>"
            )
        parts.append("</table>")
    else:
        parts.append("<div class='empty'>还没有数据，先跑一次 <code>python radar.py scan</code></div>")

    parts.append(
        "<footer>规则：跌破品牌白菜线 / 同款历史新低 / 原价 5 折以下（可选：低于同品类分位）。"
        "同一商品 24h 内只提醒一次。价格为值得买爆料实付价，下单前请自行核对。</footer>"
        "</div></body></html>"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts), encoding="utf-8")
    return out_path
