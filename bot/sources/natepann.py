"""네이트판 톡커들의 선택 (랭킹). 직장·학교 고민 글이 많다."""
from __future__ import annotations

from bs4 import BeautifulSoup

from .base import Item, clean, get, matches_topic, to_int

URL = "https://pann.nate.com/talk/ranking"
BASE = "https://pann.nate.com"


def fetch() -> list[Item]:
    soup = BeautifulSoup(get(URL).text, "lxml")
    items: list[Item] = []
    for li in soup.select("ul.post_wrap li"):
        a = li.select_one("dt h2 a")
        if not a:
            continue
        title = clean(a.get("title") or a.get_text())
        txt = li.select_one("dd.txt a")
        snippet = clean(txt.get_text()) if txt else ""
        if not matches_topic(title + " " + snippet):
            continue
        count = li.select_one("dd.info .count")
        items.append(
            Item(
                source="natepann",
                title=title,
                url=BASE + a["href"],
                snippet=snippet,
                score=to_int(count.get_text() if count else "0"),
                tags=["고민", "커뮤니티"],
            )
        )
    return items
