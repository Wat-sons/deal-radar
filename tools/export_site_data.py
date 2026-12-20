#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读导出：把现有 SQLite + 阈值配置转成前端可消费的 JSON 快照。

本脚本不访问网络、不写数据库，也不改变任何既有判定。

用法：
    python tools/export_site_data.py
    python tools/export_site_data.py --out prototype/data
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from radar import config as cfgmod  # noqa: E402
from radar.models import match_focus  # noqa: E402

SCHEMA_VERSION = 1
TIMEZONE = "Asia/Shanghai"
SHANGHAI_TZ = ZoneInfo(TIMEZONE)
PRICE_TYPE = "reported_price"
SOURCE_NAMES = {"smzdm": "什么值得买"}

TRIGGER_LABELS = {
    "floor": "跌破白菜线",
    "sku_low": "同款新低",
    "discount": "高折扣",
    "custom": "命中自定义线",
    "focus": "命中重点规格线",
    "portion_low": "低于同档分位",
    "unknown": "规则命中",
}


def _iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def _money(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return round(float(value), 2)


def _trigger(reason: str) -> tuple[str, str]:
    """把现有 alerts.reasons 原文映射成稳定的视觉标签，不改变原文。"""
    reason = reason or ""
    if "白菜线" in reason:
        code = "floor"
    elif "同款新低" in reason:
        code = "sku_low"
    elif "原价" in reason and "折" in reason:
        code = "discount"
    elif "自定义线" in reason:
        code = "custom"
    elif "重点款" in reason or "重点规格" in reason:
        code = "focus"
    elif "分位" in reason:
        code = "portion_low"
    else:
        code = "unknown"
    return code, TRIGGER_LABELS[code]


def _focus_map(cfg: dict) -> dict[str, list[str]]:
    return {
        b["name"]: list((b.get("focus") or {}).get("patterns") or [])
        for b in cfg.get("brands") or []
    }


def _serialize_deal(row: sqlite3.Row, cfg: dict, focus_map: dict[str, list[str]],
                    max_price: float, min_price: float) -> dict:
    brand = row["brand"] or ""
    title = row["title"] or ""
    focus_spec = match_focus(title, focus_map.get(brand, []))
    price = _money(row["price"])
    in_report_scope = bool(
        (row["combo"] or 0) == 1 and price is not None and 0 < price <= max_price
    )
    return {
        "id": f"{row['source']}:{row['source_id']}",
        "source": row["source"],
        "sourceId": str(row["source_id"]),
        # 统一字段名；缺失值保持 null，不用 0 或推测值填充。
        "brand": brand,
        "productName": title,
        "price": price,
        "originalPrice": _money(row["original_price"]),
        "priceType": PRICE_TYPE,
        "platform": row["platform"] or None,
        "sourceSite": SOURCE_NAMES.get(row["source"], row["source"] or "未知来源"),
        "sourceUrl": _iso(row["url"]),
        "buyUrl": _iso(row["buy_url"]),
        "publishedAt": _iso(row["published_at"]),
        "firstCapturedAt": _iso(row["first_seen"]),
        "lastSeenAt": _iso(row["last_seen"]),
        "sku": row["sku"] or None,
        "portion": row["portion"] or "other",
        "combo": bool(row["combo"]),
        "focusSpec": focus_spec,
        "inReportScope": in_report_scope,
        "withinGlobalPriceBand": bool(
            price is not None and min_price <= price <= max_price
        ),
    }


def _serialize_alert(row: sqlite3.Row, cfg: dict, focus_map: dict[str, list[str]]) -> dict:
    reason = row["reasons"] or ""
    code, label = _trigger(reason)
    alert_price = _money(row["alert_price"])
    return {
        "id": f"alert:{row['alert_id']}",
        "alertId": int(row["alert_id"]),
        "dealId": f"{row['source']}:{row['source_id']}",
        "source": row["source"],
        "sourceId": str(row["source_id"]),
        "brand": row["brand"] or "",
        "productName": row["title"] or "",
        "price": alert_price,
        "originalPrice": _money(row["original_price"]),
        "priceType": PRICE_TYPE,
        "platform": row["platform"] or None,
        "sourceSite": SOURCE_NAMES.get(row["source"], row["source"] or "未知来源"),
        "sourceUrl": _iso(row["url"]),
        "buyUrl": _iso(row["buy_url"]),
        "publishedAt": _iso(row["published_at"]),
        "firstCapturedAt": _iso(row["first_seen"]),
        "lastSeenAt": _iso(row["last_seen"]),
        "sku": row["sku"] or None,
        "portion": row["portion"] or "other",
        "combo": bool(row["combo"]),
        "focusSpec": match_focus(row["title"] or "", focus_map.get(row["brand"] or "", [])),
        "alertAt": _iso(row["sent_at"]),
        "alertPrice": alert_price,
        "reason": reason,
        "triggerCode": code,
        "triggerLabel": label,
    }


def build_export(db_path: Path, cfg: dict, generated_at: datetime) -> dict:
    # 不依赖 Host 时区：naive 时间按上海时间解释，aware 时间先换算到上海时间。
    local_at = (
        generated_at.replace(tzinfo=SHANGHAI_TZ)
        if generated_at.tzinfo is None
        else generated_at.astimezone(SHANGHAI_TZ)
    )
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        detect = cfg.get("detect") or {}
        max_price = float(detect.get("max_price") or 0) or float("inf")
        min_price = float(detect.get("min_price") or 0)
        focus_map = _focus_map(cfg)

        raw_deals = conn.execute(
            "SELECT * FROM deals WHERE price IS NOT NULL AND price > 0 "
            "ORDER BY COALESCE(NULLIF(published_at, ''), first_seen) DESC, last_seen DESC"
        ).fetchall()
        deals = [
            _serialize_deal(r, cfg, focus_map, max_price, min_price) for r in raw_deals
        ]

        report_scope = [d for d in deals if d["inReportScope"]]
        brand_order = [b["name"] for b in cfg.get("brands") or []]
        by_brand_scope = {name: 0 for name in brand_order}
        for d in report_scope:
            if d["brand"] in by_brand_scope:
                by_brand_scope[d["brand"]] += 1

        platforms_scope: dict[str, int] = {}
        platforms_all: dict[str, int] = {}
        for d in deals:
            name = d["platform"] or "未注明"
            platforms_all[name] = platforms_all.get(name, 0) + 1
            if d["inReportScope"]:
                platforms_scope[name] = platforms_scope.get(name, 0) + 1

        cutoff = (local_at.replace(tzinfo=None) - timedelta(hours=24)).isoformat(timespec="seconds")
        alert_rows = conn.execute(
            """
            SELECT a.id AS alert_id, a.source, a.source_id, a.price AS alert_price,
                   a.reasons, a.sent_at,
                   d.brand, d.title, d.original_price, d.platform, d.url, d.buy_url,
                   d.published_at, d.first_seen, d.last_seen, d.portion, d.sku, d.combo
            FROM alerts a
            JOIN deals d ON d.source = a.source AND d.source_id = a.source_id
            WHERE a.sent_at >= ?
            ORDER BY a.sent_at DESC, a.id DESC
            """,
            (cutoff,),
        ).fetchall()
        # 沿用旧页面 recent_alerts 的口径：同一爆料在窗口内只展示最新一条提醒。
        seen_alert_deals: set[tuple[str, str]] = set()
        alerts = []
        for row in alert_rows:
            key = (row["source"], str(row["source_id"]))
            if key in seen_alert_deals:
                continue
            seen_alert_deals.add(key)
            alerts.append(_serialize_alert(row, cfg, focus_map))
        alerts.sort(key=lambda a: a["alertAt"] or "", reverse=True)

        last_scan = conn.execute(
            "SELECT v FROM meta WHERE k = 'last_scan'"
        ).fetchone()
    finally:
        conn.close()

    brands_cfg = []
    for b in cfg.get("brands") or []:
        focus = b.get("focus") or {}
        brands_cfg.append({
            "name": b["name"],
            "floor": float(b.get("floor") or 0),
            "focusPatterns": list(focus.get("patterns") or []),
            "focusCeiling": float(focus.get("ceiling") or 0),
            "scopeCount": by_brand_scope.get(b["name"], 0),
        })

    detect_public = {
        k: detect.get(k) for k in (
            "only_combo", "require_meal", "max_price", "min_price",
            "discount_ratio", "portion_percentile", "portion_min_samples",
            "sku_min_samples", "max_age_days", "cooldown_hours",
            "price_drop_retrigger", "first_run_max_alerts",
        )
    }

    return {
        "schemaVersion": SCHEMA_VERSION,
        "meta": {
            "generatedAt": local_at.isoformat(timespec="seconds"),
            "lastScanAt": (last_scan["v"] if last_scan else None),
            "timeZone": TIMEZONE,
            "currency": "CNY",
            "sourceDb": "data/radar.db",
            "exporter": "tools/export_site_data.py",
        },
        "priceSemantics": {
            "price": "什么值得买搜索结果 article_price（爆料标价）；代码没有校验它一定等于最终实付价。",
            "originalPrice": "仅当来源正文匹配到原价/售价等语句时才有值；缺失为 null，不推算。",
            "threshold": "来自 config.json 的品牌白菜线或重点规格线，不是由商品价格反推。",
        },
        "stats": {
            "scopeCount": len(report_scope),
            "allCount": len(deals),
            "newCount": None,
            "byBrand": by_brand_scope,
            "alerts24h": len(alerts),
        },
        "rules": {
            "detect": detect_public,
            "brands": brands_cfg,
            "watch": [
                {
                    "contains": w.get("contains") or "",
                    "brand": w.get("brand") or "",
                    "maxPrice": float(w.get("max_price") or 0),
                }
                for w in (cfg.get("watch") or [])
            ],
        },
        "platforms": {
            "scope": [
                {"name": name, "count": count}
                for name, count in sorted(platforms_scope.items(), key=lambda kv: -kv[1])
            ],
            "all": [
                {"name": name, "count": count}
                for name, count in sorted(platforms_all.items(), key=lambda kv: -kv[1])
            ],
        },
        "alerts24h": alerts,
        "deals": deals,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 Deal Radar 前端 JSON 快照（只读）")
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    parser.add_argument("--db", default=str(ROOT / "data" / "radar.db"))
    parser.add_argument("--out", default=str(ROOT / "prototype" / "data"))
    parser.add_argument("--now", help="测试用：ISO 时间，默认当前本地时间")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.fromisoformat(args.now) if args.now else datetime.now().astimezone()
    cfg = cfgmod.load(args.config)
    payload = build_export(Path(args.db), cfg, generated_at)

    json_path = out_dir / "site-data.json"
    js_path = out_dir / "site-data.js"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    js_path.write_text(
        "window.DEAL_RADAR_DATA = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    print(
        f"导出完成：{len(payload['deals'])} 条商品 / "
        f"{payload['stats']['scopeCount']} 条收录范围 / "
        f"{len(payload['alerts24h'])} 条 24h 提醒"
    )
    print(f"  {json_path} ({json_path.stat().st_size:,} bytes)")
    print(f"  {js_path} ({js_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
