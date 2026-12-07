# -*- coding: utf-8 -*-
"""SQLite 存储：商品、价格点、已提醒记录。"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

from .models import Deal

SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (
    source        TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    brand         TEXT,
    title         TEXT,
    price         REAL,
    original_price REAL,
    platform      TEXT,
    url           TEXT,
    buy_url       TEXT,
    published_at  TEXT,
    content       TEXT,
    portion       TEXT,
    sku           TEXT,
    combo         INTEGER DEFAULT 0,
    first_seen    TEXT,
    last_seen     TEXT,
    PRIMARY KEY (source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_deals_brand ON deals(brand, published_at);
CREATE INDEX IF NOT EXISTS idx_deals_sku ON deals(sku);
CREATE INDEX IF NOT EXISTS idx_deals_price ON deals(price);

CREATE TABLE IF NOT EXISTS price_points (
    source    TEXT,
    source_id TEXT,
    ts        TEXT,
    price     REAL
);
CREATE INDEX IF NOT EXISTS idx_pp ON price_points(source, source_id);

CREATE TABLE IF NOT EXISTS alerts (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source    TEXT,
    source_id TEXT,
    price     REAL,
    reasons   TEXT,
    sent_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_alerts ON alerts(source, source_id, sent_at);

CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
);
"""


class Store:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(deals)")}
        if "combo" not in cols:
            self.conn.execute("ALTER TABLE deals ADD COLUMN combo INTEGER DEFAULT 0")

    # ------------------------------------------------------------ 写入
    def upsert_deals(self, deals: Iterable[Deal]) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        n = 0
        for d in deals:
            row = d.to_row()
            cur = self.conn.execute(
                "SELECT price FROM deals WHERE source=? AND source_id=?",
                (row["source"], row["source_id"]),
            ).fetchone()
            if cur is None:
                self.conn.execute(
                    """INSERT INTO deals(source,source_id,brand,title,price,original_price,
                        platform,url,buy_url,published_at,content,portion,sku,combo,first_seen,last_seen)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (row["source"], row["source_id"], row["brand"], row["title"], row["price"],
                     row["original_price"], row["platform"], row["url"], row["buy_url"],
                     row["published_at"], row["content"], row["portion"], row["sku"],
                     row["combo"], now, now),
                )
                self._add_point(d.source, d.source_id, d.price, now)
                n += 1
            else:
                self.conn.execute(
                    """UPDATE deals SET brand=?,title=?,price=?,original_price=?,platform=?,
                       url=?,buy_url=?,published_at=?,content=?,portion=?,sku=?,combo=?,last_seen=?
                       WHERE source=? AND source_id=?""",
                    (row["brand"], row["title"], row["price"], row["original_price"], row["platform"],
                     row["url"], row["buy_url"], row["published_at"], row["content"], row["portion"],
                     row["sku"], row["combo"], now, row["source"], row["source_id"]),
                )
                if abs((cur["price"] or 0) - d.price) > 1e-9:
                    self._add_point(d.source, d.source_id, d.price, now)
        self.conn.commit()
        return n

    def _add_point(self, source: str, source_id: str, price: float, ts: str) -> None:
        self.conn.execute(
            "INSERT INTO price_points(source,source_id,ts,price) VALUES(?,?,?,?)",
            (source, source_id, ts, price),
        )

    # ------------------------------------------------------------ 查询
    def count_deals(self) -> int:
        return self.conn.execute("SELECT COUNT(*) c FROM deals").fetchone()["c"]

    def prices_for_portion(self, brand: str, portion: str, days: int = 120,
                           combo_only: bool = False) -> list[float]:
        since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        sql = "SELECT price FROM deals WHERE brand=? AND portion=? AND price>0 AND first_seen>=?"
        args = [brand, portion, since]
        if combo_only:
            sql += " AND combo=1"
        rows = self.conn.execute(sql, args).fetchall()
        return sorted(r["price"] for r in rows)

    def sku_prices(self, sku: str, exclude: tuple[str, str]) -> list[float]:
        rows = self.conn.execute(
            "SELECT price FROM deals WHERE sku=? AND price>0 AND NOT(source=? AND source_id=?)",
            (sku, exclude[0], exclude[1]),
        ).fetchall()
        return sorted(r["price"] for r in rows)

    def last_alert(self, source: str, source_id: str) -> Optional[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM alerts WHERE source=? AND source_id=? ORDER BY sent_at DESC LIMIT 1",
            (source, source_id),
        ).fetchone()

    def record_alerts(self, hits) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        for h in hits:
            self.conn.execute(
                "INSERT INTO alerts(source,source_id,price,reasons,sent_at) VALUES(?,?,?,?,?)",
                (h.deal.source, h.deal.source_id, h.deal.price, h.reason_text(), now),
            )
        self.conn.commit()

    def deals_matching(self, patterns, max_price: float | None = None, days: int = 30,
                       limit: int = 30) -> list[sqlite3.Row]:
        """按标题片段（如 4+2 / 3+2）捞最近的商品，给报告的重点关注区用。"""
        patterns = [p for p in (patterns or []) if p]
        if not patterns:
            return []
        since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        where = " OR ".join(["title LIKE ?"] * len(patterns))
        sql = f"SELECT * FROM deals WHERE ({where}) AND first_seen>=?"
        args = [f"%{p}%" for p in patterns] + [since]
        if max_price:
            sql += " AND price<=?"
            args.append(float(max_price))
        sql += " ORDER BY COALESCE(published_at, first_seen) DESC LIMIT ?"
        args.append(limit)
        return self.conn.execute(sql, args).fetchall()

    def recent_alerts(self, hours: int = 24) -> list[sqlite3.Row]:
        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        return self.conn.execute(
            """SELECT a.sent_at, a.price AS alert_price, a.reasons,
                      d.title, d.brand, d.platform, d.url, d.published_at
               FROM alerts a JOIN deals d
                 ON d.source = a.source AND d.source_id = a.source_id
               WHERE a.sent_at >= ?
               GROUP BY a.source, a.source_id
               ORDER BY a.sent_at DESC""",
            (since,),
        ).fetchall()

    def recent(self, brand: Optional[str] = None, limit: int = 30,
               max_price: float | None = None, combo_only: bool = False) -> list[sqlite3.Row]:
        where, args = [], []
        if brand:
            where.append("brand=?")
            args.append(brand)
        if max_price:
            where.append("price<=?")
            args.append(float(max_price))
        if combo_only:
            where.append("combo=1")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        args.append(limit)
        return self.conn.execute(
            f"SELECT * FROM deals{clause} ORDER BY COALESCE(published_at, first_seen) DESC LIMIT ?",
            args,
        ).fetchall()

    def brand_stats(self, max_price: float | None = None, combo_only: bool = False) -> list[sqlite3.Row]:
        where, args = ["price>0"], []
        if max_price:
            where.append("price<=?")
            args.append(float(max_price))
        if combo_only:
            where.append("combo=1")
        return self.conn.execute(
            f"""SELECT brand, COUNT(*) n, MIN(price) min_p, AVG(price) avg_p,
                       SUM(CASE WHEN price<=15 THEN 1 ELSE 0 END) cheap_n
                FROM deals WHERE {' AND '.join(where)}
                GROUP BY brand ORDER BY n DESC""",
            args,
        ).fetchall()

    # ------------------------------------------------------------ 元信息
    def get_meta(self, k: str, default: Optional[str] = None) -> Optional[str]:
        row = self.conn.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return row["v"] if row else default

    def set_meta(self, k: str, v: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v)
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
