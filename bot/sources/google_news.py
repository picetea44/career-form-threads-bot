"""구글 뉴스 RSS. 취업·직장 관련 기사 제목을 주제 후보로 쓴다. 가장 안정적인 소스."""
from __future__ import annotations

from urllib.parse import quote

import feedparser

from .base import Item, clean

QUERIES = ["신입 채용", "취업준비생", "직장인 설문", "대학생 취업", "이직", "자소서", "채용 공고 마감"]


def fetch(per_query: int = 8) -> list[Item]:
    items: list[Item] = []
    for q in QUERIES:
        url = f"https://news.google.com/rss/search?q={quote(q)}&hl=ko&gl=KR&ceid=KR:ko"
        feed = feedparser.parse(url)
        for entry in feed.entries[:per_query]:
            items.append(
                Item(
                    source="google_news",
                    title=clean(entry.get("title", "")),
                    url=entry.get("link", ""),
                    snippet=clean(getattr(entry, "source", {}).get("title", "")) if hasattr(entry, "source") else "",
                    score=0,
                    tags=["뉴스", q],
                )
            )
    return items
