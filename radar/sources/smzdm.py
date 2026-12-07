# -*- coding: utf-8 -*-
"""什么值得买（SMZDM）采集器。

为什么用它：美团 / 抖音 / 京东的团购券价格，值得买上有大量人工搬运的「好价」爆料，
标题是商品名、价格是实付价、content 里写明「美团网 / 美团圈圈 / 抖音团购」，
既绕开了美团滑块和抖音登录，也能一次覆盖三个平台。
"""
from __future__ import annotations

import json
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from typing import Iterable

from ..models import Deal, detect_brand, extract_original_price, is_noise
from .base import Source, register

API = "https://search.smzdm.com/search_v4/search_data"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TAG_RE = re.compile(r"<[^>]+>")
PRICE_NUM = re.compile(r"\d+(?:\.\d+)?")

# 商城名 -> 统一平台名
PLATFORM_ALIAS = {
    "美团网": "美团",
    "美团团购": "美团",
    "美团": "美团",
    "抖音": "抖音",
    "京东": "京东",
    "京东商城": "京东",
    "天猫": "淘宝",
    "淘宝": "淘宝",
    "天猫超市": "淘宝",
    "饿了么": "饿了么",
    "肯德基": "肯德基官方",
    "麦当劳": "麦当劳官方",
}

PLATFORM_HINTS = [("美团", "美团"), ("抖音", "抖音"), ("京东", "京东"),
                  ("淘宝", "淘宝"), ("天猫", "淘宝"), ("饿了么", "饿了么")]


def _detect_platform(text: str) -> str:
    for kw, name in PLATFORM_HINTS:
        if kw in (text or ""):
            return name
    return "值得买"


def _strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", s or "")).strip()


def _parse_date(s: str) -> datetime | None:
    """article_date 有 'HH:MM' / 'MM-DD' / 'YY-MM-DD' / 'YYYY-MM-DD' 几种。"""
    s = (s or "").strip()
    if not s:
        return None
    now = datetime.now()
    try:
        if re.fullmatch(r"\d{1,2}:\d{2}", s):
            h, m = s.split(":")
            dt = now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
            return dt
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", s):
            return datetime.strptime(s, "%Y-%m-%d")
        if re.fullmatch(r"\d{2}-\d{1,2}-\d{1,2}", s):
            dt = datetime.strptime(s, "%y-%m-%d")
            return dt
        if re.fullmatch(r"\d{1,2}-\d{1,2}", s):
            dt = datetime.strptime(f"{now.year}-{s}", "%Y-%m-%d")
            if dt > now + timedelta(days=1):
                dt = dt.replace(year=now.year - 1)
            return dt
    except ValueError:
        return None
    return None


@register
class SmzdmSource(Source):
    name = "smzdm"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self.delay = float(self.cfg.get("delay_seconds", 1.2))
        self.order = self.cfg.get("order", "time")

    # ---------------------------------------------------------------- HTTP
    def _request(self, keyword: str, page: int, limit: int = 20, retries: int = 3) -> dict:
        params = {
            "f": "web",
            "type": "home",
            "keyword": keyword,
            "limit": str(limit),
            "page": str(page),
            "order": self.order,
            "search_scenarios": "home",
            "search_scene": "1",
            "search_tab": "home",
            "is_hoizontal": "2",
            "super_type": "0",
        }
        url = f"{API}?{urllib.parse.urlencode(params)}"
        headers = {
            "User-Agent": UA,
            "Referer": "https://search.smzdm.com/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        last = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=20) as resp:
                    raw = resp.read().decode("utf-8", "replace")
                data = json.loads(raw)
                if data.get("error_code") in ("0", 0):
                    return data
                last = RuntimeError(f"api error_code={data.get('error_code')} {data.get('error_msg')}")
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(1.5 * (attempt + 1) + random.random())
        raise RuntimeError(f"SMZDM 请求失败: {last}")

    # ---------------------------------------------------------------- 解析
    def _row_to_deal(self, row: dict) -> Deal | None:
        title = (row.get("article_title") or "").strip()
        if not title:
            return None
        # 好价（youhui）和本地生活发现流（faxian）都是商品；yuanchuang 等是文章，价格字段非数字会被下面过滤掉
        if row.get("article_channel_type") not in (None, "", "youhui", "faxian"):
            return None
        price_raw = str(row.get("article_price") or "").strip()
        m = PRICE_NUM.search(price_raw)
        if not m:
            return None
        price = float(m.group(0))
        if price <= 0:
            return None

        brand = detect_brand(title)
        if not brand or is_noise(title):
            return None

        content = _strip_html(row.get("article_content") or "")
        mall = row.get("article_mall") or []
        platform = ""
        if isinstance(mall, list) and mall and isinstance(mall[0], dict):
            name = (mall[0].get("article_title") or "").strip()
            platform = PLATFORM_ALIAS.get(name, "")
        if not platform:
            platform = _detect_platform(f"{title} {content}")

        article_id = str(row.get("article_id") or "").strip()
        if not article_id:
            return None

        deal = Deal(
            source=self.name,
            source_id=article_id,
            brand=brand,
            title=re.sub(r"\s+", " ", title),
            price=price,
            original_price=extract_original_price(content),
            platform=platform,
            url=row.get("article_url") or "",
            buy_url=row.get("direct_link") or row.get("article_link") or "",
            published_at=_parse_date(row.get("article_date") or row.get("article_format_date") or ""),
            content=content[:500],
            tags=[],
        )
        return deal

    def fetch(self, keyword: str, pages: int) -> Iterable[Deal]:
        out: list[Deal] = []
        seen = set()
        for page in range(1, max(1, pages) + 1):
            data = self._request(keyword, page)
            rows = ((data.get("data") or {}).get("rows")) or []
            if not rows:
                break
            for row in rows:
                deal = self._row_to_deal(row)
                if deal and deal.source_id not in seen:
                    seen.add(deal.source_id)
                    out.append(deal)
            time.sleep(self.delay + random.random() * 0.5)
        return out
