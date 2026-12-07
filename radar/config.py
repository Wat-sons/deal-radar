# -*- coding: utf-8 -*-
"""配置加载：config.json 覆盖默认值，支持环境变量覆盖 webhook。"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    "brands": [
        {
            "name": "麦当劳",
            "keyword": "麦当劳",
            "floor": 15.0,
            "keywords": ["麦当劳", "麦当劳 团购", "麦当劳 套餐", "麦当劳 优惠券",
                         "麦当劳 好价", "麦当劳 1+1", "麦当劳 4+2", "麦当劳 抖音团购"],
            "focus": {"patterns": ["4+2"], "ceiling": 42.0},
        },
        {
            "name": "肯德基",
            "keyword": "肯德基",
            "floor": 15.0,
            "keywords": ["肯德基", "肯德基 团购", "肯德基 套餐", "肯德基 优惠券",
                         "肯德基 好价", "肯德基 疯狂星期四", "肯德基 4+2", "肯德基 抖音团购"],
            "focus": {"patterns": ["4+2"], "ceiling": 35.0},
        },
        {
            "name": "塔斯汀",
            "keyword": "塔斯汀",
            "floor": 14.0,
            "keywords": ["塔斯汀", "塔斯汀 团购", "塔斯汀 套餐", "塔斯汀 优惠券",
                         "塔斯汀 好价", "塔斯汀 3+2", "塔斯汀 4+4", "塔斯汀 4+2",
                         "塔斯汀 抖音团购"],
            "focus": {"patterns": ["3+2", "4+4", "4+2", "2+4"], "ceiling": 30.0},
        },
    ],
    "sources": {
        "smzdm": {
            "enabled": True,
            "pages": 2,             # 增量扫描每个关键词翻几页（每页 20 条，一般第 3 页就空了）
            "backfill_pages": 3,    # 首次建库翻几页
            "order": "time",
            "delay_seconds": 1.2,
            "min_interval_minutes": 20,
            # 品牌没配 keywords 时的兜底模板；{brand} 会被替换成品牌名
            "keyword_templates": ["{brand}", "{brand} 团购", "{brand} 套餐"],
        }
    },
    "detect": {
        "only_combo": True,         # 只对套餐/组合提醒，单点（一份薯条）不打扰
        "require_meal": True,       # 进一步要求像一顿饭（有堡/饭/卷/餐），排除纯小食拼盘
        "max_price": 50.0,          # 只看这个价以内的套餐；0 = 不限
        "min_price": 3.0,           # 低于这个价的基本是「2元券/代金券」凑数，直接跳过
        "discount_ratio": 0.5,      # 现价 <= 原价 50% 即算打折狠
        "portion_percentile": 0.0,  # >0 时启用「低于同品牌同份量档 N 分位」，如 0.2 表示最便宜 20%
        "portion_min_samples": 20,
        "sku_min_samples": 2,
        "max_age_days": 7,          # 只看最近 N 天的新条目（0 = 不限）
        "cooldown_hours": 24,
        "price_drop_retrigger": 0.03,
        "first_run_max_alerts": 5,
    },
    "notify": {
        "toast": True,
        "report": True,
        "console": True,
        "max_items": 8,
        "quiet_hours": [23, 7],   # 夜间免打扰；设为 [] 关闭
        "webhook": {"enabled": False, "type": "wecom", "url": ""},
        "email": {
            "enabled": False,
            "smtp_host": "smtp.qq.com",
            "smtp_port": 465,
            "user": "",
            "password": "",
            "to": "",
        },
    },
    "storage": {"db": "data/radar.db", "reports": "reports"},
    # 自定义阈值：标题里含 contains 的商品，价格 ≤ max_price 就提醒（优先于全局 50 元上限）
    # 用 `python radar.py threshold --add "随心配4+2" --price 30` 添加
    "watch": [],
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: str | os.PathLike | None = None) -> dict:
    p = Path(path) if path else CONFIG_PATH
    cfg = copy.deepcopy(DEFAULTS)
    if p.exists():
        with open(p, encoding="utf-8") as f:
            cfg = _merge(cfg, json.load(f))

    # 环境变量覆盖（方便临时用，不必把密钥写进文件）
    wh = cfg["notify"]["webhook"]
    if os.environ.get("RADAR_WEBHOOK_URL"):
        wh["url"] = os.environ["RADAR_WEBHOOK_URL"]
        wh["enabled"] = True
    if os.environ.get("RADAR_WEBHOOK_TYPE"):
        wh["type"] = os.environ["RADAR_WEBHOOK_TYPE"]

    cfg["_root"] = str(ROOT)
    cfg["_path"] = str(p)
    return cfg


def save(cfg: dict, path: str | os.PathLike | None = None) -> Path:
    p = Path(path) if path else CONFIG_PATH
    clean = {k: v for k, v in cfg.items() if not k.startswith("_")}
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    return p


def brand_floor(cfg: dict, brand: str) -> float:
    for b in cfg["brands"]:
        if b["name"] == brand:
            return float(b.get("floor", 0))
    return 0.0


def brand_focus(cfg: dict, brand: str) -> dict:
    for b in cfg["brands"]:
        if b["name"] == brand:
            return b.get("focus") or {}
    return {}
