from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field

import requests

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# 취업·직장·학생 관련 글만 1차로 거른다. 최종 선택은 Claude 가 한다.
TOPIC_KEYWORDS = [
    "취업", "취준", "구직", "이직", "퇴사", "입사", "신입", "경력", "면접", "자소서",
    "자기소개서", "이력서", "포트폴리오", "공채", "채용", "인턴", "연봉", "월급", "급여",
    "회사", "직장", "상사", "부장", "팀장", "사수", "직원", "출근", "퇴근", "야근",
    "회식", "워라밸", "재택", "연차", "휴가", "대기업", "중소기업", "스타트업", "공무원",
    "공기업", "대학생", "졸업", "학점", "학교", "대학", "학생", "전공", "복학", "휴학",
    "알바", "아르바이트", "스펙", "토익", "자격증", "코딩테스트", "개발자", "취직",
    "백수", "무직", "N잡", "커리어", "사회초년생", "직딩", "직장인",
]
_kw_re = re.compile("|".join(map(re.escape, TOPIC_KEYWORDS)))


@dataclass
class Item:
    source: str
    title: str
    url: str
    snippet: str = ""
    score: int = 0  # 추천수·조회수 등, 소스마다 의미가 다름
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def matches_topic(text: str) -> bool:
    return bool(_kw_re.search(text))


def get(url: str, timeout: int = 15, **kwargs) -> requests.Response:
    headers = {**HEADERS, **kwargs.pop("headers", {})}
    resp = requests.get(url, headers=headers, timeout=timeout, **kwargs)
    resp.raise_for_status()
    return resp


def to_int(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()
