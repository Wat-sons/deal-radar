# -*- coding: utf-8 -*-
"""扫码登录：建一个持久化浏览器 profile，之后采集器复用这份登录态。"""
from __future__ import annotations

import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = ROOT / "browser_profile"

URLS = {
    "douyin": "https://www.douyin.com/",
    "meituan": "https://i.meituan.com/mttouch/page/home",
    "dianping": "https://www.dianping.com/",
}
LOGIN_COOKIES = {
    "douyin": ("sessionid", "sessionid_ss", "sid_tt"),
    "meituan": ("token", "ci", "_lxsdk_cuid"),
    "dianping": ("dper", "ctu", "cye"),
}


def login(platform: str = "douyin", timeout: int = 300, headless: bool = False) -> bool:
    from playwright.sync_api import sync_playwright

    platform = platform.lower()
    if platform not in URLS:
        raise SystemExit(f"不支持的平台：{platform}，可选 {', '.join(URLS)}")

    profile = PROFILE_DIR / platform
    profile.mkdir(parents=True, exist_ok=True)
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chrome", headless=headless,
            user_agent=ua, locale="zh-CN",
            viewport={"width": 1280, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        print(f"打开 {URLS[platform]}")
        try:
            page.goto(URLS[platform], wait_until="domcontentloaded", timeout=60000)
        except Exception as e:  # noqa: BLE001
            print(f"打开失败：{e}")

        print("=" * 56)
        print("请在弹出的 Chrome 窗口里完成登录：")
        if platform == "meituan":
            print("  1) 先拖动滑块通过身份核实")
            print("  2) 再用手机号验证码登录")
        else:
            print("  点右上角「登录」→ 扫码登录（用对应 App 扫）")
        print(f"最多等 {timeout} 秒，登录成功会自动保存并关闭窗口。")
        print("=" * 56)

        names = LOGIN_COOKIES[platform]
        deadline = time.time() + timeout
        ok = False
        while time.time() < deadline:
            try:
                cookies = ctx.cookies()
            except Exception:  # noqa: BLE001
                break
            got = {c["name"] for c in cookies}
            if any(n in got for n in names):
                ok = True
                print("✅ 检测到登录凭证，已写入 " + str(profile))
                page.wait_for_timeout(1500)
                break
            try:
                page.wait_for_timeout(2000)
            except Exception:  # noqa: BLE001
                break
        if not ok:
            print("⚠ 没检测到登录 cookie（可能超时或窗口被关了）")
        ctx.close()
        return ok


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="扫码登录并保存浏览器 profile")
    ap.add_argument("platform", nargs="?", default="douyin", choices=list(URLS))
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()
    raise SystemExit(0 if login(args.platform, args.timeout) else 1)
