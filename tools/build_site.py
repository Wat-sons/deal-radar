#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 prototype/ 静态资产与 SQLite 数据构建可发布的 GitHub Pages 站点。

这个脚本只负责“发布构建”：
  - 复制 prototype 的页面、CSS、JS、SVG、Logo、字体（不复制证据/测试/文档）
  - 读取 data/radar.db，重新导出 data/site-data.json / .js
  - 写入 public/，供 Actions 发布到 gh-pages

不访问网络、不修改 DB、不改变任何采集/判定/阈值规则。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from radar import config as cfgmod  # noqa: E402
from tools.export_site_data import build_export  # noqa: E402

STATIC_DIRS = ("css", "js", "assets")


class BuildError(RuntimeError):
    """构建输入或输出位置不安全。"""


def _ensure_safe_output(out_dir: Path, source_dir: Path) -> Path:
    """拒绝覆盖仓库根目录、源目录或它们的父子目录，避免误删。"""
    out = out_dir.resolve()
    source = source_dir.resolve()
    root = ROOT.resolve()
    if out == root or out == source:
        raise BuildError(f"拒绝使用受保护目录作为输出：{out}")
    if out.is_relative_to(source) or source.is_relative_to(out):
        raise BuildError(f"输出目录与原型源目录不能互相包含：{out} / {source}")
    if out.exists() and not out.is_dir():
        raise BuildError(f"输出路径已存在但不是目录：{out}")
    if out.exists() and (out / ".git").exists():
        raise BuildError(f"输出目录看起来是一个 Git 仓库，拒绝清空：{out}")
    return out


def _write_data_files(payload: dict, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=False)
    (data_dir / "site-data.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (data_dir / "site-data.js").write_text(
        "window.DEAL_RADAR_DATA = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )


def build_site(
    out_dir: Path,
    source_dir: Path = ROOT / "prototype",
    config_path: Path = ROOT / "config.json",
    db_path: Path = ROOT / "data" / "radar.db",
    generated_at: datetime | None = None,
) -> Path:
    """构建静态站点并返回解析后的输出目录。"""
    source = Path(source_dir).resolve()
    out = _ensure_safe_output(Path(out_dir), source)
    if not (source / "index.html").is_file():
        raise BuildError(f"找不到原型入口：{source / 'index.html'}")
    for name in STATIC_DIRS:
        if not (source / name).is_dir():
            raise BuildError(f"找不到原型静态目录：{source / name}")
    db = Path(db_path).resolve()
    if not db.is_file():
        raise BuildError(f"找不到 SQLite 数据库：{db}")
    config = Path(config_path).resolve()
    if not config.is_file():
        raise BuildError(f"找不到配置文件：{config}")

    cfg = cfgmod.load(config)
    stamp = generated_at or datetime.now().astimezone()
    payload = build_export(db, cfg, stamp)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copy2(source / "index.html", out / "index.html")
    for name in STATIC_DIRS:
        shutil.copytree(source / name, out / name)
    _write_data_files(payload, out / "data")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Deal Radar 新版静态站点")
    parser.add_argument("--out", default=str(ROOT / "public"))
    parser.add_argument("--source", default=str(ROOT / "prototype"))
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    parser.add_argument("--db", default=str(ROOT / "data" / "radar.db"))
    parser.add_argument("--now", help="测试用：ISO 时间，默认当前本地时间")
    args = parser.parse_args()

    stamp = (
        datetime.fromisoformat(args.now).astimezone()
        if args.now
        else datetime.now().astimezone()
    )
    try:
        out = build_site(
            out_dir=Path(args.out),
            source_dir=Path(args.source),
            config_path=Path(args.config),
            db_path=Path(args.db),
            generated_at=stamp,
        )
    except BuildError as exc:
        print(f"构建失败：{exc}", file=sys.stderr)
        return 2

    payload = json.loads((out / "data" / "site-data.json").read_text(encoding="utf-8"))
    print(
        "站点已构建：" + str(out) +
        f"（{payload['stats']['allCount']} 条商品 / "
        f"{payload['stats']['scopeCount']} 条收录 / "
        f"{len(payload['alerts24h'])} 条 24h 提醒）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
