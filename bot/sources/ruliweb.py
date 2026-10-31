"""루리웹 유머 베스트 (지금 인기)."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import Item, clean, get, matches_topic, to_int

URL = "https://bbs.ruliweb.com/best/humor/now"
BASE = "https://bbs.ruliweb.com"


def fetch() -> list[Item]:
    soup = BeautifulSoup(get(URL).text, "lxml")
    items: list[Item] = []
    for row in soup.select("tr.table_body"):
        a = row.select_one("td.subject a.subject_link, td.subject a.deco")
        if not a:
            continue
        strong = a.select_one("strong")
        title = clean(strong.get_text() if strong else a.get_text(" ", strip=True))
        title = re.sub(r"\s*\(\d+\)\s*$", "", title)  # 끝의 댓글 수 제거
        if not matches_topic(title):
            continue
        href = a["href"]
        if href.startswith("/"):
            href = BASE + href
        rec = row.select_one("td.recomd")
        items.append(
            Item(
                source="ruliweb",
                title=title,
                url=href,
                score=to_int(rec.get_text() if rec else "0"),
                tags=["유머", "커뮤니티"],
            )
        )
    return items
