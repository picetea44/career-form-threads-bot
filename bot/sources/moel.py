"""고용노동부 보도자료 목록. 청년 고용 정책, 지원 제도, 채용 행사 공지가 올라온다."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import Item, clean, get

URL = "https://www.moel.go.kr/news/enews/report/enewsList.do"
BASE = "https://www.moel.go.kr/news/enews/report/"
KEYWORDS = re.compile(r"청년|취업|채용|일자리|구직|고용보험|실업|인턴|직업훈련|국민취업|내일배움|박람회|공채|신입")


def fetch() -> list[Item]:
    soup = BeautifulSoup(get(URL).text, "lxml")
    items: list[Item] = []
    seen: set[str] = set()
    for a in soup.select("a[href*='enewsView.do']"):
        title = clean(a.get_text())
        href = a.get("href", "")
        if not title or len(title) < 8 or href in seen:
            continue
        seen.add(href)
        if not KEYWORDS.search(title):
            continue
        url = href if href.startswith("http") else BASE + href.lstrip("./")
        items.append(Item(source="moel", title=title, url=url, snippet="고용노동부 보도자료", score=0, tags=["정책", "보도자료"]))
    return items
