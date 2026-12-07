# -*- coding: utf-8 -*-
"""核心数据结构。"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

# ---------------------------------------------------------------- 品牌 / 品类

BRAND_ALIASES = {
    "麦当劳": ["麦当劳", "金拱门", "mcdonald", "mcd"],
    "肯德基": ["肯德基", "kfc", "肯爷爷"],
    "塔斯汀": ["塔斯汀", "tastin", "塔斯丁"],
}

PORTION_RULES = [
    ("family", ["全家", "多人", "三人", "3人", "四人", "4人", "分享", "桶"]),
    ("duo", ["双人", "2人", "二人", "情侣"]),
    ("solo", ["单人", "一人", "1人", "个人"]),
    ("breakfast", ["早餐", "早享", "咖啡"]),
]

CODE_RE = re.compile(r"(?<![A-Za-z])([A-Z]{1,4}\d{2,7})(?![0-9])")
PRICE_RE = re.compile(r"(?:活动售价|原价|售价|门市价|专柜价|日常价)[^\d]{0,4}(\d+(?:\.\d+)?)\s*元")

# 判断是不是「套餐/组合」而不是单点（薯条、一个派）
COMBO_RE = re.compile(r"餐|套|组合|拼|桶|件|盒|随心配|重奏|[0-9]\+[0-9]|\+")

# 明显不是餐品的蹭关键词商品
NOISE_RE = re.compile(r"手机壳|适用|配件|数据线|手办|模型|海报|贴纸|抱枕|T恤|积木")

# 真正能当一顿饭的组合（排除「薯条三重奏」这种纯小食拼盘）
MEAL_CORE_RE = re.compile(r"堡|饭|卷|粥|帕尼尼|麦满分|餐|桶|随心配|[0-9]\+[0-9]|[0-9一二三四五六七八九十]件")
SNACK_RE = re.compile(r"佐餐|小食|薯条|饮料|可乐|冰淇淋|圣代|甜筒|咖啡|奶茶|蛋糕|鸡米花")


def detect_brand(text: str) -> Optional[str]:
    low = (text or "").lower()
    for brand, aliases in BRAND_ALIASES.items():
        for a in aliases:
            if a.lower() in low:
                return brand
    return None


def detect_portion(title: str) -> str:
    for name, kws in PORTION_RULES:
        if any(k in title for k in kws):
            return name
    return "other"


def extract_code(title: str) -> Optional[str]:
    m = CODE_RE.search(title.upper())
    return m.group(1) if m else None


def is_combo(title: str) -> bool:
    return bool(COMBO_RE.search(title or ""))


def is_noise(title: str) -> bool:
    return bool(NOISE_RE.search(title or ""))


def is_meal(title: str) -> bool:
    t = title or ""
    if SNACK_RE.search(t) and not re.search(r"堡|饭|卷|帕尼尼|麦满分|桶", t):
        return False
    return bool(MEAL_CORE_RE.search(t))


def _norm_plus(s: str) -> str:
    return (s or "").replace("＋", "+").replace(" ", "").replace("　", "")


def match_focus(title: str, patterns) -> Optional[str]:
    """命中关注规格（如 4+2 / 3+2 / 4+4），返回命中的那个 pattern。"""
    t = _norm_plus(title)
    for p in patterns or []:
        key = _norm_plus(p)
        if key and key in t:
            return key
    return None


def normalize_title(title: str, brand: Optional[str]) -> str:
    """去掉品牌名、空格、标点，作为「同一商品」的粗粒度指纹。"""
    t = title or ""
    if brand:
        for a in BRAND_ALIASES.get(brand, []):
            t = re.sub(re.escape(a), "", t, flags=re.I)
    t = re.sub(r"[（）()【】\[\]·、，,。!！?？:：\s/\\|+-]", "", t)
    return t.lower()


def make_sku(title: str, brand: Optional[str]) -> str:
    """优先用标题里的商品编号（如 TG2224），否则用清洗后的标题。"""
    code = extract_code(title)
    if code:
        return f"{brand or 'X'}:{code}"
    return f"{brand or 'X'}:{normalize_title(title, brand)}"


def extract_original_price(text: str) -> Optional[float]:
    m = PRICE_RE.search(text or "")
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    return v if 0 < v < 100000 else None


# ---------------------------------------------------------------- 数据对象

@dataclass
class Deal:
    source: str
    source_id: str
    brand: str
    title: str
    price: float
    platform: str
    url: str
    buy_url: str = ""
    original_price: Optional[float] = None
    published_at: Optional[datetime] = None
    content: str = ""
    portion: str = "other"
    sku: str = ""
    combo: bool = False
    meal: bool = False
    tags: list = field(default_factory=list)

    def __post_init__(self):
        self.portion = self.portion or detect_portion(self.title)
        self.sku = self.sku or make_sku(self.title, self.brand)
        if not self.combo:
            self.combo = is_combo(self.title)
        if not self.meal:
            self.meal = is_meal(self.title)

    @property
    def discount(self) -> Optional[float]:
        if self.original_price and self.original_price > 0 and self.price:
            r = self.price / self.original_price
            return round(r, 2) if 0 < r < 1 else None
        return None

    @property
    def uid(self) -> str:
        return hashlib.md5(f"{self.source}:{self.source_id}".encode()).hexdigest()[:16]

    def to_row(self) -> dict:
        return {
            "source": self.source,
            "source_id": self.source_id,
            "brand": self.brand,
            "title": self.title,
            "price": self.price,
            "original_price": self.original_price,
            "platform": self.platform,
            "url": self.url,
            "buy_url": self.buy_url,
            "published_at": self.published_at.isoformat(timespec="seconds") if self.published_at else None,
            "content": self.content,
            "portion": self.portion,
            "sku": self.sku,
            "combo": 1 if self.combo else 0,
        }


@dataclass
class Hit:
    """一条命中「白菜价」判定记录。"""
    deal: Deal
    reasons: list           # [(code, text), ...]
    score: int
    baseline: dict = field(default_factory=dict)
    focus: str = ""         # 命中的关注规格，如 "4+2"

    @property
    def headline(self) -> str:
        star = f"⭐{self.focus} " if self.focus else ""
        return f"{star}{self.deal.brand} {self.deal.title} ¥{self.deal.price:g}"

    def reason_text(self) -> str:
        return " · ".join(t for _, t in self.reasons)
