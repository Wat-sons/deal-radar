# -*- coding: utf-8 -*-
"""采集器基类 + 注册表。

新增平台只需继承 Source、实现 fetch()，再在 sources/__init__.py 里注册。
"""
from __future__ import annotations

import abc
from typing import Iterable

from ..models import Deal


class Source(abc.ABC):
    name: str = "base"

    def __init__(self, cfg: dict):
        self.cfg = cfg or {}

    @abc.abstractmethod
    def fetch(self, keyword: str, pages: int) -> Iterable[Deal]:
        """按关键词抓取，返回归一化后的 Deal。"""
        raise NotImplementedError

    def close(self) -> None:
        pass


REGISTRY: dict[str, type[Source]] = {}


def register(cls: type[Source]) -> type[Source]:
    REGISTRY[cls.name] = cls
    return cls


def build(cfg: dict) -> list[Source]:
    from . import smzdm  # noqa: F401  触发注册

    out = []
    for name, scfg in (cfg.get("sources") or {}).items():
        if not scfg.get("enabled", True):
            continue
        cls = REGISTRY.get(name)
        if not cls:
            continue
        out.append(cls(scfg))
    return out
