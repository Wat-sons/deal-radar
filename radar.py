# -*- coding: utf-8 -*-
"""团购雷达 —— 麦当劳 / 肯德基 / 塔斯汀 团购套餐白菜价监控。

用法：
  python radar.py init
  python radar.py scan --open
  python radar.py watch --interval 20
"""
import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from radar.cli import main  # noqa: E402


def _crash(exc: BaseException) -> None:
    try:
        logdir = ROOT / "logs"
        logdir.mkdir(exist_ok=True)
        with open(logdir / "error.log", "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {exc!r}\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        _crash(exc)
        print(f"出错了：{exc}（详情见 logs\\error.log）", file=sys.stderr)
        code = 1
    raise SystemExit(code)
