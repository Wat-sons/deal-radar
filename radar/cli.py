# -*- coding: utf-8 -*-
"""命令行入口与扫描编排。"""
from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from . import config as cfgmod
from . import detect, notify, report
from .db import Store
from .models import make_sku
from .sources import build


def _fix_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def _paths(cfg: dict) -> tuple[Path, Path]:
    root = Path(cfg["_root"])
    db = root / cfg["storage"]["db"]
    rep = root / cfg["storage"]["reports"]
    rep.mkdir(parents=True, exist_ok=True)
    return db, rep


def _append_log(root: Path, text: str) -> None:
    logdir = root / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    p = logdir / "scan.log"
    try:
        if p.exists() and p.stat().st_size > 1_000_000:
            p.replace(logdir / "scan.old.log")
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")
    except OSError:
        pass


def run_scan(cfg: dict, pages: int | None = None, dry_run: bool = False,
             only_brand: str | None = None, open_report: bool = False) -> dict:
    db_path, rep_dir = _paths(cfg)
    store = Store(str(db_path))
    first_run = store.count_deals() == 0
    started = datetime.now()

    brands = [b for b in cfg["brands"] if not only_brand or b["name"] == only_brand]
    sources = build(cfg)
    if not sources:
        raise SystemExit("没有启用的数据源，检查 config.json 的 sources")

    all_deals = {}
    errors = []
    for src in sources:
        scfg = cfg["sources"].get(src.name, {})
        n_pages = pages or (int(scfg.get("backfill_pages", 6)) if first_run else int(scfg.get("pages", 2)))
        templates = scfg.get("keyword_templates") or ["{brand}"]
        for b in brands:
            kws = b.get("keywords") or [t.format(brand=b.get("keyword") or b["name"]) for t in templates]
            got = []
            for kw in kws:
                try:
                    got.extend(src.fetch(kw, n_pages))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{src.name}/{kw}: {e}")
            print(f"  [{src.name}] {b['name']}: {len(got)} 条（{len(kws)} 个关键词）")
            for d in got:
                all_deals[(d.source, d.source_id)] = d
    if errors:
        for e in errors:
            print(f"  ! {e}", file=sys.stderr)

    new_count = store.upsert_deals(all_deals.values())

    hits = []
    for d in all_deals.values():
        if not detect.is_fresh(d, cfg):
            continue
        hit = detect.evaluate(d, store, cfg)
        # --dry-run 只预览判定结果，不受 24h 冷却影响
        if hit and (dry_run or detect.needs_notify(d, hit, store, cfg)):
            hits.append(hit)

    # 同款多条（不同爆料人）只留最便宜的一条，避免刷屏
    best: dict = {}
    for h in hits:
        key = (h.deal.brand, h.deal.sku)
        if key not in best or h.deal.price < best[key].deal.price:
            best[key] = h
    hits = list(best.values())

    hits.sort(key=lambda h: (-h.score, h.deal.price))
    if first_run and not dry_run:
        cap = int(cfg["detect"].get("first_run_max_alerts", 5))
        hits = hits[:cap]

    result = {}
    quiet = notify.in_quiet_hours(cfg)
    if hits and not dry_run and not quiet:
        result = notify.dispatch(hits, cfg)
        store.record_alerts(hits)
    elif hits and quiet:
        print("⏰ 夜间免打扰，只写报告不推送")

    stats = {
        "total": store.count_deals(),
        "new": new_count,
        "scanned": len(all_deals),
        "elapsed": round((datetime.now() - started).total_seconds(), 1),
        "by_brand": {},
    }
    max_price = float(cfg["detect"].get("max_price") or 0)
    combo_only = bool(cfg["detect"].get("only_combo", True))
    brand_rows = store.brand_stats(max_price=max_price, combo_only=combo_only)
    for row in brand_rows:
        stats["by_brand"][row["brand"]] = row["n"]
    stats["all"] = stats["total"]
    stats["total"] = sum(stats["by_brand"].values())
    stats["max_price"] = max_price
    stats["thresholds"] = threshold_text(cfg)

    recent = store.recent(limit=40, max_price=max_price, combo_only=combo_only)
    focus_rows, seen_focus = [], {}
    for b in brands:
        pats = (b.get("focus") or {}).get("patterns") or []
        for r in store.deals_matching(pats, max_price=max_price, days=30, limit=12):
            key = make_sku(r["title"], r["brand"])
            if key not in seen_focus or r["price"] < seen_focus[key]["price"]:
                seen_focus[key] = r
    focus_rows = sorted(seen_focus.values(), key=lambda r: (r["brand"], r["price"]))
    alerts = store.recent_alerts(hours=24)
    rp = rep_dir / "latest.html"
    report.render(hits, recent, rp, stats, alerts=alerts, focus=focus_rows)
    if open_report:
        webbrowser.open(rp.as_uri())

    store.set_meta("last_scan", datetime.now().isoformat(timespec="seconds"))
    store.close()

    # ------------------------------------------------------------ 控制台输出
    print()
    if errors:
        print(f"⚠ 有 {len(errors)} 个源失败（见上）")
    print(f"扫描 {len(all_deals)} 条，新增 {new_count} 条，命中 {len(hits)} 条，"
          f"耗时 {stats['elapsed']}s")
    if hits:
        print("-" * 72)
        for h in hits:
            d = h.deal
            print(f"  ¥{d.price:<7g} {d.brand:<4} {d.title[:26]:<28} {h.reason_text()}")
        print("-" * 72)
        if result:
            print("通知：" + "，".join(f"{k}={'✓' if v else '×'}" for k, v in result.items()))
    else:
        print("本轮没有新的白菜价。")
    print(f"报告：{rp}")
    _append_log(Path(cfg["_root"]),
                f"scan ok deals={len(all_deals)} new={new_count} hits={len(hits)} "
                f"errors={len(errors)} toast={result.get('toast')}")
    return {"hits": hits, "stats": stats, "report": str(rp), "errors": errors}


def cmd_init(args) -> int:
    p = Path(args.config) if args.config else cfgmod.CONFIG_PATH
    if p.exists() and not args.force:
        print(f"配置已存在：{p}（加 --force 覆盖）")
    else:
        import copy
        cfgmod.save(copy.deepcopy(cfgmod.DEFAULTS), p)
        print(f"已写入默认配置：{p}")
    cfg = cfgmod.load(p)
    db, rep = _paths(cfg)
    db.parent.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)
    print(f"数据库：{db}\n报告目录：{rep}")
    return 0


def cmd_scan(args) -> int:
    cfg = cfgmod.load(args.config)
    res = run_scan(cfg, pages=args.pages, dry_run=args.dry_run,
                   only_brand=args.brand, open_report=args.open)
    if args.json:
        import json
        print(json.dumps({
            "hits": [{"brand": h.deal.brand, "title": h.deal.title, "price": h.deal.price,
                      "reasons": [t for _, t in h.reasons], "url": h.deal.url} for h in res["hits"]],
            "stats": res["stats"],
        }, ensure_ascii=False, indent=2))
    return 0 if not res["errors"] else 2


def cmd_watch(args) -> int:
    cfg = cfgmod.load(args.config)
    interval = args.interval or int(cfg["sources"].get("smzdm", {}).get("min_interval_minutes", 20))
    print(f"持续监控：每 {interval} 分钟一轮，Ctrl+C 退出")
    while True:
        try:
            run_scan(cfg, pages=args.pages)
        except KeyboardInterrupt:
            print("\n已退出。")
            return 0
        except Exception as e:  # noqa: BLE001
            print(f"本轮失败：{e}", file=sys.stderr)
        try:
            time.sleep(interval * 60)
        except KeyboardInterrupt:
            print("\n已退出。")
            return 0


def cmd_report(args) -> int:
    cfg = cfgmod.load(args.config)
    db_path, rep_dir = _paths(cfg)
    store = Store(str(db_path))
    max_price = float(cfg["detect"].get("max_price") or 0)
    combo_only = bool(cfg["detect"].get("only_combo", True))
    rows = store.brand_stats(max_price=max_price, combo_only=combo_only)
    stats = {"total": sum(r["n"] for r in rows), "new": 0, "all": store.count_deals(),
             "max_price": max_price, "thresholds": threshold_text(cfg),
             "by_brand": {r["brand"]: r["n"] for r in rows}}
    rp = report.render([], store.recent(limit=60, max_price=max_price, combo_only=combo_only),
                       rep_dir / "latest.html", stats,
                       alerts=store.recent_alerts(hours=24),
                       focus=sum((store.deals_matching((b.get("focus") or {}).get("patterns") or [],
                                                       max_price=max_price, days=30, limit=8)
                                  for b in cfg["brands"]), []))
    store.close()
    print(f"报告已生成：{rp}")
    if args.open:
        webbrowser.open(rp.as_uri())
    return 0


def cmd_stats(args) -> int:
    cfg = cfgmod.load(args.config)
    db_path, _ = _paths(cfg)
    store = Store(str(db_path))
    max_price = float(cfg["detect"].get("max_price") or 0)
    combo_only = bool(cfg["detect"].get("only_combo", True))
    print(f"数据库：{db_path}")
    scope = f"只看 ¥{max_price:g} 以内套餐" if max_price else "全部商品"
    print(f"累计商品：{store.count_deals()}　最近扫描：{store.get_meta('last_scan', '从未')}")
    print(f"统计口径：{scope}")
    rows = store.brand_stats(max_price=max_price, combo_only=combo_only)
    if rows:
        print(f"\n{'品牌':<6}{'条数':>6}{'最低价':>9}{'均价':>9}")
        for r in rows:
            print(f"{r['brand']:<6}{r['n']:>6}{r['min_p']:>9.2f}{(r['avg_p'] or 0):>9.2f}")
        print(f"{'合计':<6}{sum(r['n'] for r in rows):>6}")
    else:
        print("还没有数据。")
    store.close()
    return 0


def threshold_text(cfg: dict) -> str:
    """把当前阈值拼成一行，给报告和控制台看。"""
    parts = []
    for b in cfg["brands"]:
        seg = f"{b['name']} ≤¥{float(b.get('floor', 0)):g}"
        f = b.get("focus") or {}
        if f.get("patterns") and float(f.get("ceiling") or 0) > 0:
            seg += f"（{'/'.join(f['patterns'])} ≤{float(f['ceiling']):g}）"
        parts.append(seg)
    mp = float(cfg["detect"].get("max_price") or 0)
    if mp:
        parts.append(f"全局 ≤¥{mp:g}")
    mn = float(cfg["detect"].get("min_price") or 0)
    if mn:
        parts.append(f"≥¥{mn:g}")
    for w in cfg.get("watch") or []:
        brand = f"{w['brand']}·" if w.get("brand") else ""
        parts.append(f"{brand}「{w['contains']}」≤¥{float(w['max_price']):g}")
    return " · ".join(parts)


def cmd_login(args) -> int:
    from .login import login
    ok = login(args.platform, args.timeout)
    return 0 if ok else 1


def _ask(prompt: str, default: str = "") -> str:
    try:
        v = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return "\x00"
    return v or default


def threshold_wizard(cfg: dict, config_path) -> int:
    """交互式改阈值，不用记参数。"""
    while True:
        print()
        print("=" * 50)
        for i, b in enumerate(cfg["brands"], 1):
            f = b.get("focus") or {}
            extra = f"  重点 {'/'.join(f['patterns'])} ≤¥{float(f.get('ceiling') or 0):g}" if f.get("patterns") else ""
            print(f"  {i}. {b['name']}  白菜线 ≤¥{float(b.get('floor', 0)):g}{extra}")
        print(f"  {len(cfg['brands']) + 1}. 全局上限（现在 ¥{float(cfg['detect'].get('max_price') or 0):g}）")
        print(f"  {len(cfg['brands']) + 2}. 加一条「指定商品」线")
        print("  0. 退出")
        choice = _ask("选一个改：")
        if choice == "\x00" or choice == "0":
            print("已退出（改动已保存）。")
            return 0

        try:
            n = int(choice)
        except ValueError:
            print("请输入数字")
            continue

        if n == len(cfg["brands"]) + 1:
            v = _ask("新的全局上限（元，0 = 不限）：")
            if v == "\x00":
                return 0
            try:
                cfg["detect"]["max_price"] = float(v)
            except ValueError:
                print("价格要写数字，比如 45")
                continue
        elif n == len(cfg["brands"]) + 2:
            kw = _ask("商品名里的关键词（如 随心配4+2）：")
            if kw == "\x00":
                return 0
            price = _ask("不超过多少钱提醒（元）：")
            try:
                cap = float(price)
            except ValueError:
                print("价格要写数字")
                continue
            brand = _ask("限定品牌？直接回车=不限（1 麦当劳 / 2 肯德基 / 3 塔斯汀）：")
            bname = ""
            if brand in ("1", "2", "3"):
                bname = cfg["brands"][int(brand) - 1]["name"]
            cfg.setdefault("watch", []).append(
                {"contains": kw, "brand": bname, "max_price": cap})
        elif 1 <= n <= len(cfg["brands"]):
            b = cfg["brands"][n - 1]
            what = _ask("改哪个？1=白菜线  2=重点规格阈值：")
            if what == "1":
                v = _ask(f"{b['name']} 白菜线（现在 ¥{float(b.get('floor', 0)):g}）：")
                try:
                    b["floor"] = float(v)
                except ValueError:
                    print("价格要写数字")
                    continue
            elif what == "2":
                f = b.setdefault("focus", {"patterns": [], "ceiling": 0})
                print("  现有规格：" + ("、".join(f["patterns"]) or "无"))
                pat = _ask("规格（如 4+2，直接回车=只改现有阈值）：")
                if pat and pat not in f["patterns"]:
                    f["patterns"].append(pat)
                v = _ask(f"这个规格不超过多少钱提醒（现在 ¥{float(f.get('ceiling') or 0):g}）：")
                try:
                    f["ceiling"] = float(v)
                except ValueError:
                    print("价格要写数字")
                    continue
            else:
                continue
        else:
            continue

        p = cfgmod.save(cfg, config_path)
        print(f"✅ 已保存到 {p}，下一轮扫描生效。")


def cmd_threshold(args) -> int:
    cfg = cfgmod.load(args.config)
    if getattr(args, "interactive", False):
        return threshold_wizard(cfg, args.config)
    changed = False

    if args.floor is not None or args.focus or args.ceiling is not None:
        if not args.brand:
            print("改白菜线/重点线要带 --brand")
            return 1
        target = next((b for b in cfg["brands"] if b["name"] == args.brand), None)
        if not target:
            print(f"没有这个品牌：{args.brand}（可选：{', '.join(b['name'] for b in cfg['brands'])}）")
            return 1
        if args.floor is not None:
            target["floor"] = float(args.floor)
            changed = True
        if args.focus:
            f = target.setdefault("focus", {"patterns": [], "ceiling": 0})
            if args.focus not in f["patterns"]:
                f["patterns"].append(args.focus)
            if args.ceiling is not None:
                f["ceiling"] = float(args.ceiling)
            changed = True
        elif args.ceiling is not None and target.get("focus"):
            target["focus"]["ceiling"] = float(args.ceiling)
            changed = True

    if args.max_price is not None:
        cfg["detect"]["max_price"] = float(args.max_price)
        changed = True

    if args.add:
        if not args.price:
            print("--add 需要配 --price，例如：--add \"随心配4+2\" --price 30")
            return 1
        cfg.setdefault("watch", []).append({
            "contains": args.add,
            "brand": args.brand or "",
            "max_price": float(args.price),
        })
        changed = True

    if args.rm is not None:
        watch = cfg.get("watch") or []
        idx = args.rm - 1
        if 0 <= idx < len(watch):
            removed = watch.pop(idx)
            cfg["watch"] = watch
            changed = True
            print(f"已删除：{removed}")
        else:
            print(f"没有第 {args.rm} 条自定义阈值")
            return 1

    if changed:
        p = cfgmod.save(cfg, args.config)
        print(f"已保存：{p}\n")

    # ------------------------------------------------------------ 打印现状
    print("当前价格阈值")
    print("-" * 54)
    for b in cfg["brands"]:
        f = b.get("focus") or {}
        line = f"  {b['name']:<4} 白菜线 ≤¥{float(b.get('floor', 0)):g}"
        if f.get("patterns"):
            line += f"    重点 {'/'.join(f['patterns'])} ≤¥{float(f.get('ceiling') or 0):g}"
        print(line)
    print(f"  全局   超 ¥{float(cfg['detect'].get('max_price') or 0):g} 不提醒、不进列表")
    floor_p = float(cfg["detect"].get("min_price") or 0)
    if floor_p:
        print(f"  保底   低于 ¥{floor_p:g} 视为代金券凑数，忽略")
    watch = cfg.get("watch") or []
    if watch:
        print("\n自定义阈值（标题包含即生效，优先于全局上限）")
        for i, w in enumerate(watch, 1):
            brand = f"[{w['brand']}] " if w.get("brand") else ""
            print(f"  {i}. {brand}「{w['contains']}」≤ ¥{float(w['max_price']):g}")
    else:
        print("\n自定义阈值：无")
    print("\n改法：")
    print('  python radar.py threshold --brand 麦当劳 --floor 13.5')
    print('  python radar.py threshold --brand 塔斯汀 --focus 4+2 --ceiling 25')
    print('  python radar.py threshold --max 45')
    print('  python radar.py threshold --add "随心配4+2" --price 30 --brand 麦当劳')
    print('  python radar.py threshold --rm 1')
    return 0


def cmd_test_notify(args) -> int:
    cfg = cfgmod.load(args.config)
    from .models import Deal, Hit
    d = Deal(source="test", source_id="test-1", brand="麦当劳", title="随心配1+1 三件套",
             price=13.9, original_price=22.0, platform="美团网", url="https://www.smzdm.com/")
    h = Hit(deal=d, reasons=[("floor", "≤ 白菜线 ¥15"), ("discount", "原价 ¥22，6.3 折")], score=6)
    res = notify.dispatch([h], cfg)
    print("通知结果：" + ("，".join(f"{k}={'✓' if v else '×'}" for k, v in res.items()) or "没有启用任何通道"))
    return 0


def main(argv=None) -> int:
    _fix_console()
    p = argparse.ArgumentParser(prog="radar", description="麦当劳/肯德基/塔斯汀 团购白菜价雷达")
    p.add_argument("-c", "--config", help="配置文件路径（默认 ./config.json）")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="生成默认配置")
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("scan", help="扫描一轮")
    sp.add_argument("--pages", type=int, help="每个品牌翻几页（默认读配置）")
    sp.add_argument("--brand", help="只扫某个品牌")
    sp.add_argument("--dry-run", action="store_true", help="只判定不通知")
    sp.add_argument("--open", action="store_true", help="结束后打开报告")
    sp.add_argument("--json", action="store_true", help="额外输出 JSON")
    sp.set_defaults(func=cmd_scan)

    sp = sub.add_parser("watch", help="常驻轮询")
    sp.add_argument("--interval", type=int, help="分钟")
    sp.add_argument("--pages", type=int)
    sp.set_defaults(func=cmd_watch)

    sp = sub.add_parser("report", help="用已有数据重生成报告")
    sp.add_argument("--open", action="store_true")
    sp.set_defaults(func=cmd_report)

    sp = sub.add_parser("stats", help="看库存")
    sp.set_defaults(func=cmd_stats)

    sp = sub.add_parser("login", help="扫码登录抖音/美团，保存浏览器登录态")
    sp.add_argument("platform", nargs="?", default="douyin", choices=["douyin", "meituan", "dianping"])
    sp.add_argument("--timeout", type=int, default=300, help="等待登录的秒数")
    sp.set_defaults(func=cmd_login)

    sp = sub.add_parser("threshold", help="查看 / 调整价格阈值")
    sp.add_argument("-i", "--interactive", action="store_true", help="交互式逐项修改")
    sp.add_argument("--brand", help="品牌名，如 麦当劳")
    sp.add_argument("--floor", type=float, help="白菜线，如 13.5")
    sp.add_argument("--max", type=float, dest="max_price", help="全局上限，如 45")
    sp.add_argument("--focus", help="重点规格，如 4+2")
    sp.add_argument("--ceiling", type=float, help="重点规格的阈值")
    sp.add_argument("--add", help="新增自定义阈值：标题包含该词")
    sp.add_argument("--price", type=float, help="配合 --add 的价格线")
    sp.add_argument("--rm", type=int, help="删除第 N 条自定义阈值")
    sp.set_defaults(func=cmd_threshold)

    sp = sub.add_parser("test-notify", help="测试通知通道")
    sp.set_defaults(func=cmd_test_notify)

    args = p.parse_args(argv)
    return args.func(args)
