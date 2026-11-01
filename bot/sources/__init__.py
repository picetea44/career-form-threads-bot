"""수집 소스 레지스트리. 각 모듈은 fetch() -> list[Item] 을 제공한다."""
from __future__ import annotations

from . import dcinside, fmkorea, google_news, instiz, linkareer, moel, natepann, ruliweb
from .base import Item

SOURCES = {
    "dcinside": dcinside.fetch,
    "fmkorea": fmkorea.fetch,
    "ruliweb": ruliweb.fetch,
    "natepann": natepann.fetch,
    "instiz": instiz.fetch,
    "google_news": google_news.fetch,
    "linkareer": linkareer.fetch,
    "moel": moel.fetch,
}

__all__ = ["SOURCES", "Item"]
