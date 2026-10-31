"""디시인사이드 실시간 베스트."""
from __future__ import annotations

from bs4 import BeautifulSoup

from .base import Item, clean, get, matches_topic, to_int

URL = "https://gall.dcinside.com/board/lists/?id=dcbest"
BASE = "https://gall.dcinside.com"


def fetch(pages: int = 2) -> list[Item]:
    items: list[Item] = []
    for page in range(1, pages + 1):
        soup = BeautifulSoup(get(f"{URL}&page={page}").text, "lxml")
        for row in soup.select("tr.ub-content.us-post"):
            a = row.select_one("td.gall_tit a[href^='/board/view']")
            if not a:
                continue
            title = clean(a.get_text(" ", strip=True))
            if not matches_topic(title):
                continue
            items.append(
                Item(
                    source="dcinside",
                    title=title,
                    url=BASE + a["href"].split("&page=")[0],
                    score=to_int(row.select_one("td.gall_count").get_text()),
                    tags=["유머", "커뮤니티"],
                )
            )
    return items
