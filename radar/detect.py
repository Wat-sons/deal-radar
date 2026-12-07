# -*- coding: utf-8 -*-
"""白菜价判定。

四条独立规则，任一命中即提醒：
  floor       现价跌破品牌「白菜线」（如麦当劳 15 元）
  sku_low     同款商品（标题里的编号/清洗名）比历史最低还低
  discount    相对原价打到 5 折及以下
  portion_low 低于同品牌同份量档 15 分位的 80%
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from . import config as cfgmod
from .models import Deal, Hit, match_focus

WEIGHTS = {"floor": 4, "sku_low": 3, "custom": 3, "discount": 2, "portion_low": 1, "focus": 2}

PORTION_CN = {
    "solo": "单人",
    "duo": "双人",
    "family": "多人/桶",
    "breakfast": "早餐",
    "other": "全品类",
}


def percentile(sorted_vals: list[float], q: float) -> Optional[float]:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def _match_watch(deal: Deal, watch: list) -> Optional[tuple[str, float]]:
    """返回命中的 (关键词, 阈值)。支持按品牌限定。"""
    title = (deal.title or "").replace(" ", "").replace("　", "")
    for w in watch:
        if w.get("brand") and w["brand"] != deal.brand:
            continue
        needle = (w.get("contains") or "").replace(" ", "")
        if not needle or needle not in title:
            continue
        try:
            cap = float(w.get("max_price") or 0)
        except (TypeError, ValueError):
            continue
        if cap > 0:
            return needle, cap
    return None


def evaluate(deal: Deal, store, cfg: dict) -> Optional[Hit]:
    det = cfg["detect"]
    reasons: list[tuple[str, str]] = []
    baseline: dict = {}

    only_combo = bool(det.get("only_combo", True))
    if only_combo and not deal.combo:
        return None
    if det.get("require_meal", True) and not deal.meal:
        return None
    max_price = float(det.get("max_price") or 0)
    min_price = float(det.get("min_price") or 0)
    if min_price and deal.price < min_price:
        return None

    # 0) 自定义阈值优先：命中 watch 条目就按你给的价格判断，不受全局 50 元上限约束
    custom = _match_watch(deal, cfg.get("watch") or [])
    if custom:
        needle, cap = custom
        if deal.price <= cap:
            reasons.append(("custom", f"自定义线 ¥{cap:g}（{needle}）"))
            baseline["custom_cap"] = cap
    else:
        if max_price and deal.price > max_price:
            return None

    # 0) 重点规格（4+2 / 3+2 / 4+4 …）单独放宽：只要够便宜就提醒
    focus_info = cfgmod.brand_focus(cfg, deal.brand)
    focus_hit = match_focus(deal.title, focus_info.get("patterns")) or ""
    if focus_hit:
        ceiling = float(focus_info.get("ceiling") or 0)
        if ceiling and deal.price <= ceiling:
            reasons.append(("focus", f"⭐{focus_hit} 重点款 ≤¥{ceiling:g}"))
            baseline["focus_ceiling"] = ceiling

    # 1) 白菜线
    floor = cfgmod.brand_floor(cfg, deal.brand)
    if floor and deal.price <= floor:
        reasons.append(("floor", f"≤ 白菜线 ¥{floor:g}"))

    # 2) 同款历史新低
    hist = store.sku_prices(deal.sku, (deal.source, deal.source_id))
    if len(hist) >= int(det["sku_min_samples"]):
        baseline["sku_min"] = hist[0]
        baseline["sku_n"] = len(hist)
        if deal.price < hist[0] - 0.005:
            drop = hist[0] - deal.price
            reasons.append(("sku_low", f"同款新低（此前最低 ¥{hist[0]:g}，再降 ¥{drop:.2f}）"))

    # 3) 折扣
    if deal.original_price and deal.original_price > 0:
        ratio = deal.price / deal.original_price
        baseline["original"] = deal.original_price
        if ratio <= float(det["discount_ratio"]):
            reasons.append(
                ("discount", f"原价 ¥{deal.original_price:g}，{(1 - ratio) * 10:.1f} 折")
            )

    # 4) 同品牌同份量档的分位（默认关闭，配置 portion_percentile > 0 才启用）
    q = float(det.get("portion_percentile") or 0)
    if q > 0:
        vals = store.prices_for_portion(deal.brand, deal.portion, combo_only=only_combo)
        if len(vals) >= int(det["portion_min_samples"]):
            p = percentile(vals, q)
            med = percentile(vals, 0.5)
            baseline["portion_p"] = round(p, 2)
            baseline["portion_median"] = round(med, 2)
            baseline["portion_n"] = len(vals)
            if p and deal.price <= p + 0.005:
                reasons.append(
                    ("portion_low",
                     f"同品牌{PORTION_CN.get(deal.portion, '同类')}最低 {int(q * 100)}%"
                     f"（中位 ¥{med:.2f}，共 {len(vals)} 条）")
                )

    if not reasons:
        return None
    score = sum(WEIGHTS.get(code, 1) for code, _ in reasons)
    return Hit(deal=deal, reasons=reasons, score=score, baseline=baseline, focus=focus_hit)


def is_fresh(deal: Deal, cfg: dict) -> bool:
    days = int(cfg["detect"].get("max_age_days") or 0)
    if days <= 0 or not deal.published_at:
        return True
    return deal.published_at >= datetime.now() - timedelta(days=days)


def needs_notify(deal: Deal, hit: Hit, store, cfg: dict) -> bool:
    """冷却：同一条商品 24h 内只提醒一次；除非又降了 3% 以上。"""
    det = cfg["detect"]
    last = store.last_alert(deal.source, deal.source_id)
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last["sent_at"])
    except (ValueError, TypeError):
        return True
    if datetime.now() - last_dt >= timedelta(hours=float(det["cooldown_hours"])):
        return True
    last_price = float(last["price"] or 0)
    if last_price > 0 and deal.price <= last_price * (1 - float(det["price_drop_retrigger"])):
        return True
    return False
