from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from radar import config as cfgmod  # noqa: E402
from radar.db import Store  # noqa: E402
from radar.models import Deal  # noqa: E402
from tools.build_site import BuildError, build_site  # noqa: E402
from tools.export_site_data import build_export  # noqa: E402

PROTOTYPE = ROOT / "prototype"
CONFIG = ROOT / "config.json"
LIVE_DB = ROOT / "data" / "radar.db"


class TimezoneWindowTests(unittest.TestCase):
    def test_export_uses_shanghai_window_even_when_host_timezone_is_utc(self) -> None:
        cfg = cfgmod.load(str(CONFIG))
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "radar.db"
            store = Store(str(db))
            # Fixed UTC instant == 2026-12-20 15:10:11 Asia/Shanghai.
            generated_at = datetime(2026, 12, 20, 7, 10, 11, tzinfo=timezone.utc)
            for source_id, sent_at in (
                ("fresh", "2026-12-20T15:00:00"),
                ("just_outside", "2026-12-19T15:00:00"),
                ("inside_boundary", "2026-12-19T16:00:00"),
            ):
                deal = Deal(
                    source="smzdm",
                    source_id=source_id,
                    brand="麦当劳",
                    title="麦当劳 随心配4+2 测试款",
                    price=20.0,
                    platform="美团",
                    url="https://example.com/" + source_id,
                    published_at=datetime(2026, 12, 20, 0, 0, 0),
                    combo=True,
                )
                store.upsert_deals([deal])
                store.conn.execute(
                    "INSERT INTO alerts(source,source_id,price,reasons,sent_at) VALUES(?,?,?,?,?)",
                    ("smzdm", source_id, 20.0, "≤ 白菜线 ¥10", sent_at),
                )
            store.set_meta("last_scan", "2026-12-20T15:10:11")
            store.close()

            payload = build_export(db, cfg, generated_at)

        self.assertEqual(payload["meta"]["generatedAt"], "2026-12-20T15:10:11+08:00")
        self.assertEqual(
            [alert["sourceId"] for alert in payload["alerts24h"]],
            ["fresh", "inside_boundary"],
        )


class SiteBuildTests(unittest.TestCase):
    def test_build_site_copies_public_assets_and_writes_fresh_data(self) -> None:
        if not LIVE_DB.exists():
            self.skipTest("本地还没有 data/radar.db")
        generated_at = datetime(2026, 12, 20, 7, 10, 11, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "public"
            result = build_site(
                out_dir=out,
                source_dir=PROTOTYPE,
                config_path=CONFIG,
                db_path=LIVE_DB,
                generated_at=generated_at,
            )
            self.assertEqual(result, out.resolve())
            self.assertEqual(
                (out / "index.html").read_bytes(),
                (PROTOTYPE / "index.html").read_bytes(),
            )
            for relative in (
                "css/main.css",
                "css/fonts.css",
                "js/app.js",
                "js/utils.js",
                "assets/brand-mark.svg",
                "assets/mascot-excited.svg",
                "assets/logos/mcdonalds-official.jpg",
                "assets/fonts/deal-latin-subset.woff2",
            ):
                self.assertTrue((out / relative).is_file(), relative)
            for relative in (
                "evidence",
                "tests",
                "README.md",
                "QA_REPORT.md",
            ):
                self.assertFalse((out / relative).exists(), relative)

            payload = json.loads((out / "data" / "site-data.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["meta"]["generatedAt"], "2026-12-20T15:10:11+08:00")
            self.assertEqual(payload["meta"]["timeZone"], "Asia/Shanghai")
            self.assertGreater(len(payload["deals"]), 0)
            js = (out / "data" / "site-data.js").read_text(encoding="utf-8")
            prefix = "window.DEAL_RADAR_DATA = "
            self.assertTrue(js.startswith(prefix))
            self.assertEqual(
                json.loads(js[len(prefix):].strip().rstrip(";")),
                payload,
            )

            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("127.0.0.1", html)
            self.assertNotIn("localhost", html)
            for value in re.findall(r'(?:src|href)="([^"]+)"', html):
                if value.startswith(("#", "http://", "https://", "mailto:", "data:")):
                    continue
                self.assertFalse(value.startswith("/"), "GitHub Pages 子路径下会失败的绝对路径：" + value)
            for value in re.findall(r"url\('([^']+)'\)", (out / "css" / "fonts.css").read_text(encoding="utf-8")):
                self.assertFalse(value.startswith("/"))
                self.assertTrue((out / "css" / value).resolve().is_file(), value)

    def test_build_site_refuses_to_overwrite_source_tree(self) -> None:
        if not LIVE_DB.exists():
            self.skipTest("本地还没有 data/radar.db")
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "prototype"
            shutil.copytree(PROTOTYPE, source)
            before = (source / "index.html").read_bytes()
            with self.assertRaises(BuildError):
                build_site(
                    out_dir=source,
                    source_dir=source,
                    config_path=CONFIG,
                    db_path=LIVE_DB,
                )
            self.assertEqual((source / "index.html").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
