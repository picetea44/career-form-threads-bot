"""링커리어 채용 목록. 페이지의 __NEXT_DATA__ 에 공고별 마감일, 지역, 고용 형태가 들어 있어 정보형 글의 1차 소스로 쓴다.

목록은 최신 등록순만 지원한다 (orderBy 파라미터는 무시된다). 신입(NEW)과 인턴(INTERN) 필터로 각각 몇 페이지를 읽어
"새로 뜬 공고"와 "마감 임박 공고" 두 가지 후보를 만든다.

항목: 제목, 기관명, 마감 시각(epoch ms), 고용 형태(NEW/INTERN/...), 지역, 모집 인원(알 수 없으면 0), 스크랩 수.
마감이 지난 공고는 뺀다. 마감이 가까우면 '마감임박', 목록 앞쪽(최근 등록)이면 '신규', 제목이 공개채용이면 '공채' 태그를 붙인다.
막 올라온 공채는 마감이 멀고 스크랩도 아직 적어서 점수가 낮게 나오므로 따로 가산한다 (2026-11-06 안랩 공채가 초안에서 빠진 일).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from .base import Item, clean, get

URL = "https://linkareer.com/list/recruit?filterBy_status=OPEN"
KST = timezone(timedelta(hours=9))
SOON_DAYS = 14          # 이 안에 마감이면 '마감임박'
NEW_RANK = 20           # 최신순 상위 20개(1페이지)는 '신규'
MAX_DAYS = 60           # 마감이 이보다 멀면 제외
JOB_FILTERS = ["NEW", "INTERN"]
PAGES = 2
# 제목이 이 패턴이면 '공채'. 수시 채용 한 자리보다 찾는 사람이 훨씬 많다.
OPEN_RECRUIT_RE = re.compile(r"공개\s*채용|공채|신입\s*사원\s*(?:공개\s*)?(?:채용|모집)|대졸\s*신입")
OPEN_NEW_BONUS = 30     # '공채' 이면서 '신규' 인 공고의 점수 가산. 스크랩이 아직 적어도 상위권에 들게 한다.
OPEN_BONUS = 15         # '신규' 가 떨어진 '공채'. 하루 이틀 밀렸어도 후보 앞쪽에 남긴다.
JOB_TYPE_KO = {"NEW": "신입", "INTERN": "인턴", "EXPERIENCED": "경력", "ANY": "경력무관", "CONTRACT": "계약직"}


def _activities(html: str) -> list[tuple[str, dict]]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    state = data.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})
    out = []
    for key, v in state.items():
        if key.startswith("Activity:") and isinstance(v, dict):
            out.append((key.split(":", 1)[1], v))
    return out


def parse_next_data(html: str, now: datetime | None = None, rank_offset: int = 0) -> list[Item]:
    """한 페이지의 HTML 을 Item 목록으로. rank_offset 은 이 페이지가 최신순 몇 번째부터인지."""
    now = now or datetime.now(KST)
    items: list[Item] = []
    for rank, (aid, v) in enumerate(_activities(html), start=rank_offset):
        close_ms = v.get("recruitCloseAt")
        title = clean(v.get("title", ""))
        org = clean(v.get("organizationName", ""))
        if not title or not close_ms:
            continue
        close = datetime.fromtimestamp(close_ms / 1000, KST)
        if close < now or close > now + timedelta(days=MAX_DAYS):
            continue
        kinds = [JOB_TYPE_KO.get(t, t) for t in (v.get("jobTypes") or [])]
        regions = [r.get("name", "") for r in (v.get("regions") or []) if isinstance(r, dict)]
        scale = str(v.get("recruitScale") or "0")
        scraps = int(v.get("scrapCount") or 0)
        days_left = (close.date() - now.date()).days
        tags = ["채용공고", *kinds]
        if days_left <= SOON_DAYS:
            tags.append("마감임박")
        if rank < NEW_RANK:
            tags.append("신규")
        is_open = bool(OPEN_RECRUIT_RE.search(title))
        if is_open:
            tags.append("공채")
        score = max(0, SOON_DAYS - days_left) + min(scraps, 50)  # 마감 임박·스크랩 많을수록 높게
        if is_open:
            score += OPEN_NEW_BONUS if "신규" in tags else OPEN_BONUS
        parts = [org, f"마감 {close.strftime('%Y-%m-%d %H:%M')} (D-{days_left})", " ".join(kinds)]
        if regions:
            parts.append("/".join(regions))
        if scale not in ("0", ""):
            parts.append(f"{scale}명")
        if scraps:
            parts.append(f"스크랩 {scraps}")
        items.append(
            Item(
                source="linkareer",
                title=title,
                url=f"https://linkareer.com/activity/{aid}",
                snippet=" | ".join(p for p in parts if p),
                score=score,
                tags=tags,
            )
        )
    return items


def fetch() -> list[Item]:
    seen: set[str] = set()
    items: list[Item] = []
    for job in JOB_FILTERS:
        for page in range(1, PAGES + 1):
            html = get(f"{URL}&filterBy_jobTypes={job}&page={page}").text
            for it in parse_next_data(html, rank_offset=(page - 1) * 20):
                if it.url not in seen:
                    seen.add(it.url)
                    items.append(it)
    items.sort(key=lambda it: -it.score)
    return items
