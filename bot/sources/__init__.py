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
    "google_news_urgent": google_news.fetch_urgent,
    "linkareer": linkareer.fetch,
    "moel": moel.fetch,
}

# 발행 전 갱신 모드: 공고·보도자료·급한 뉴스만 (커뮤니티와 일반 뉴스는 아침 초안 루틴이 본다)
UPDATE_SOURCES = ["linkareer", "moel", "google_news_urgent"]
# 아침 초안 모드: 갱신 전용 뉴스 검색어는 제외
DAILY_SOURCES = [name for name in SOURCES if name != "google_news_urgent"]

__all__ = ["SOURCES", "DAILY_SOURCES", "UPDATE_SOURCES", "Item"]
