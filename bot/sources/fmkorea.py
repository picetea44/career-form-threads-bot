"""에펨코리아 포텐 터짐. Cloudflare 때문에 클라우드 IP에서는 막힐 수 있다."""
from __future__ import annotations

from bs4 import BeautifulSoup

from .base import Item, clean, get, matches_topic, to_int

URL = "https://www.fmkorea.com/best"
BASE = "https://www.fmkorea.com"


def fetch() -> list[Item]:
    soup = BeautifulSoup(get(URL).text, "lxml")
    items: list[Item] = []
    for li in soup.select("div.fm_best_widget li.li"):
        a = li.select_one("h3.title a")
        if not a:
            continue
        title_el = a.select_one(".ellipsis-target")
        title = clean(title_el.get_text() if title_el else a.get_text())
        if not matches_topic(title):
            continue
        vote = li.select_one(".pc_voted_count .count")
        items.append(
            Item(
                source="fmkorea",
                title=title,
                url=BASE + a["href"],
                score=to_int(vote.get_text() if vote else "0"),
                tags=["유머", "커뮤니티"],
            )
        )
    return items
