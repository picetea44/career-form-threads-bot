"""링커리어 채용 목록. 페이지의 __NEXT_DATA__ 에 공고별 마감일이 들어 있어 정보형 글의 1차 소스로 쓴다.

항목: 제목, 기관명, 마감 시각(epoch ms), 고용 형태(NEW/INTERN/...). 마감이 지난 공고와 14일 넘게 남은 공고는 뺀다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from .base import Item, clean, get

URL = "https://linkareer.com/list/recruit"
KST = timezone(timedelta(hours=9))
WINDOW_DAYS = 14
JOB_TYPE_KO = {"NEW": "신입", "INTERN": "인턴", "EXPERIENCED": "경력", "ANY": "경력무관"}


def parse_next_data(html: str, now: datetime | None = None) -> list[Item]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    state = data.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})
    now = now or datetime.now(KST)
    items: list[Item] = []
    for key, v in state.items():
        if not key.startswith("Activity:") or not isinstance(v, dict):
            continue
        close_ms = v.get("recruitCloseAt")
        title = clean(v.get("title", ""))
        org = clean(v.get("organizationName", ""))
        if not title or not close_ms:
            continue
        close = datetime.fromtimestamp(close_ms / 1000, KST)
        if close < now or close > now + timedelta(days=WINDOW_DAYS):
            continue
        aid = key.split(":", 1)[1]
        kinds = [JOB_TYPE_KO.get(t, t) for t in (v.get("jobTypes") or [])]
        days_left = (close.date() - now.date()).days
        items.append(
            Item(
                source="linkareer",
                title=title,
                url=f"https://linkareer.com/activity/{aid}",
                snippet=f"{org} | 마감 {close.strftime('%Y-%m-%d %H:%M')} (D-{days_left}) | {' '.join(kinds)}",
                score=max(0, WINDOW_DAYS - days_left),  # 마감 임박할수록 높게
                tags=["채용공고", *kinds],
            )
        )
    items.sort(key=lambda it: -it.score)
    return items


def fetch() -> list[Item]:
    return parse_next_data(get(URL).text)
