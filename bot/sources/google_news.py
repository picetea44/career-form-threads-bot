"""구글 뉴스 RSS. 취업·직장 관련 기사 제목을 주제 후보로 쓴다. 가장 안정적인 소스."""
from __future__ import annotations

from urllib.parse import quote

import feedparser

from .base import Item, clean

# 정보형(공채, 마감, 제도)과 각색형(설문, 사례) 후보를 같이 모은다.
QUERIES = [
    "공채 마감", "신입 공채", "채용 공고", "채용 일정", "인턴 모집",
    "청년 취업 지원", "국민취업지원제도", "청년 일자리 정책", "채용박람회",
    "취업준비생", "직장인 설문", "대학생 취업", "이직", "자소서",
]


# 갱신 모드(발행 전 짧은 수집)에서 보는 급한 소식
URGENT_QUERIES = ["채용 접수 연장", "채용 서버 장애", "채용 마감 연장", "공채 접수 시작", "신입 채용 시작", "채용박람회 개최"]


def fetch(per_query: int = 6, queries: list[str] | None = None) -> list[Item]:
    items: list[Item] = []
    for q in queries or QUERIES:
        url = f"https://news.google.com/rss/search?q={quote(q)}&hl=ko&gl=KR&ceid=KR:ko"
        feed = feedparser.parse(url)
        for entry in feed.entries[:per_query]:
            items.append(
                Item(
                    source="google_news",
                    title=clean(entry.get("title", "")),
                    url=entry.get("link", ""),
                    snippet=" | ".join(
                        x for x in [
                            clean(getattr(entry, "source", {}).get("title", "")) if hasattr(entry, "source") else "",
                            f"기사 {entry.get('published', '')[:16]}" if entry.get("published") else "",
                        ] if x
                    ),
                    score=0,
                    tags=["뉴스", q],
                )
            )
    return items


def fetch_urgent() -> list[Item]:
    return fetch(per_query=5, queries=URGENT_QUERIES)
