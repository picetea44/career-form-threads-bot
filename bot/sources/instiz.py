"""인스티즈 인티포털 (이슈·유머)."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import Item, clean, get, matches_topic, to_int

URL = "https://www.instiz.net/pt"


def fetch() -> list[Item]:
    soup = BeautifulSoup(get(URL).text, "lxml")
    items: list[Item] = []
    seen: set[str] = set()
    for td in soup.select("td.listsubject"):
        a = td.find("a", href=re.compile(r"/pt/\d+"))
        if not a:
            continue
        url = a["href"].split("?")[0]
        if url in seen:
            continue
        seen.add(url)
        text = clean(a.get_text(" ", strip=True))
        # 제목 끝에 붙는 댓글 수 숫자를 분리한다.
        m = re.match(r"^(.*?)(?:\s+(\d+))?$", text)
        title, comments = (m.group(1), m.group(2)) if m else (text, "0")
        if not matches_topic(title):
            continue
        items.append(
            Item(source="instiz", title=title, url=url, score=to_int(comments or "0"), tags=["이슈", "커뮤니티"])
        )
    return items
