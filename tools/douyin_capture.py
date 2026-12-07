# -*- coding: utf-8 -*-
"""打开抖音搜索页，等人拖滑块，通过后把结果抓下来存 JSON。"""
import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KW = "麦当劳团购"
OUT = ROOT / "reports" / "_dy_result.json"

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(ROOT / "browser_profile" / "douyin"), channel="chrome", headless=False,
        user_agent=UA, locale="zh-CN", viewport={"width": 1280, "height": 900},
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(f"https://www.douyin.com/search/{KW}?type=general",
              wait_until="domcontentloaded", timeout=60000)
    print("窗口已打开，请拖滑块。等待结果…", flush=True)

    got = False
    deadline = time.time() + 240
    while time.time() < deadline:
        page.wait_for_timeout(3000)
        try:
            txt = page.inner_text("body")
        except Exception:  # noqa: BLE001
            continue
        if "¥" in txt or "￥" in txt:
            got = True
            break
    page.wait_for_timeout(3000)

    txt = page.inner_text("body")
    cards = page.eval_on_selector_all(
        "a[href*='/video/'], a[href*='/note/'], div[data-e2e]",
        "els=>els.slice(0,200).map(e=>e.innerText.replace(/\\s+/g,' ').trim()).filter(t=>t.length>6&&t.length<200)",
    )
    data = {
        "kw": KW,
        "solved": got,
        "body_len": len(txt),
        "prices": re.findall(r"[¥￥]\s*([0-9]+(?:\.[0-9]+)?)", txt)[:40],
        "cards": [c for c in cards if re.search(r"[¥￥]|[0-9]+元", c)][:40],
        "text": txt[:4000],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"solved={got} body={len(txt)} prices={len(data['prices'])} cards={len(data['cards'])}", flush=True)
    page.screenshot(path=str(ROOT / "reports" / "dy_solved.png"))
    ctx.close()
