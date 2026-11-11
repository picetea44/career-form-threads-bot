"""채용 공고 등록 자동화: 링커리어 신규 공고 → Discord 승인 카드 → CareerForm 백엔드 공고 등록 API.

흐름 (Threads 초안과 같은 구조, 채널만 다르다)
1. `postings collect`  직전 후보 실행 이후 새로 올라온 공고를 모아 `data/postings/candidates.json` 에 쓴다.
2. Claude 가 후보를 보고 `data/postings/picks.json` 에 고른 공고와 직무 코드를 적는다 (공채는 전부, 나머지는 하루 5건까지).
3. `postings validate` / `postings notify`  고른 공고를 카드로 만들어 Discord 에 보낸다. 카드에는 백엔드에 보낼 JSON 이 그대로 들어간다.
4. `postings register`  사람이 ✅ 누른 카드를 백엔드에 등록한다. 등록하면 1분 안에 푸시가 나가므로 평일 낮에만 돈다.

상태의 원본은 Discord 다. 카드 메시지의 JSON 블록이 등록 요청 본문이고, 리액션이 상태다
(✅ 승인, ❌ 폐기, 🚀 등록됨, 🗑️ 폐기 처리됨, ⚠️ 등록 오류). 직무는 카드에 `직무: 백엔드, 프론트엔드` 답글을 달아 고칠 수 있다.

링크: 백엔드는 link 가 유일해야 한다(마감된 공고도 계속 차지한다). 기업 지원 페이지를 먼저 쓰고, 없거나 이미 등록된
다른 공고와 같으면 공고마다 고유한 링커리어 주소로 바꾼다. 같은 공고가 이미 등록돼 있으면 후보에서 뺀다.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlparse

from . import config
from .sources.base import clean, get
from .sources.linkareer import JOB_TYPE_KO, OPEN_RECRUIT_RE, _activities
from .sources.linkareer import URL as LIST_URL

KST = timezone(timedelta(hours=9))
WEEKDAYS = "월화수목금토일"
CANDIDATES_FILE = config.POSTINGS_DIR / "candidates.json"
PICKS_FILE = config.POSTINGS_DIR / "picks.json"
CATEGORIES_SNAPSHOT = Path(__file__).with_name("job_categories_v1.json")
JOB_FILTERS = ["NEW", "INTERN", "EXPERIENCED"]
MAX_PAGES = 15
MAX_COMPANY = 80
MAX_LEVEL = 20  # company 뒤 괄호에 넣는 지원 대상 표기 ("신입", "경력 2년차~")
MAX_LINK = 1024
OPEN_MARK = "[공채] "
API_PATH = "/api/v1/notifications/admin/postings"
REGISTERED_PREFIX = "등록 완료 "
ALERT_PREFIX = "⚠️ 공고 등록 서버 오류"
# java.net.URI 가 받아들이는 글자만. 한글이나 공백이 섞인 주소는 백엔드가 400 LINK 로 거절한다.
_URI_SAFE_RE = re.compile(r"^https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+$")
_CARD_RE = re.compile(
    r"📌 \*\*공고 `(?P<id>[0-9]{4}-[0-9]{2}-[0-9]{2}-p[0-9]+)`\*\* — (?P<title>[^\n]*)\n"
    r".*?출처: <(?P<source_url>[^>\n]*)>\n"
    r".*?```json\n(?P<json>.*?)\n```",
    re.DOTALL,
)
_CORRECTION_RE = re.compile(r"^\s*직무\s*[:：]\s*(?P<roles>.+)$", re.MULTILINE)


# ---------- 시간 ----------


def parse_iso(value: str | None) -> datetime | None:
    """백엔드 Instant 문자열(2026-11-24T08:00:00Z, 소수 초 자릿수 제각각)을 UTC datetime 으로."""
    if not value:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$", value.strip())
    if not m:
        return None
    dt = datetime.strptime(f"{m.group(1)}:{m.group(2) or '00'}", "%Y-%m-%dT%H:%M:%S")
    tz = m.group(3)
    if not tz or tz == "Z":
        return dt.replace(tzinfo=timezone.utc)
    sign = 1 if tz[0] == "+" else -1
    digits = tz[1:].replace(":", "")
    return dt.replace(tzinfo=timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))))


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def kst_label(dt: datetime) -> str:
    """11/24(화) 17:00 (KST)."""
    k = dt.astimezone(KST)
    return f"{k.month}/{k.day}({WEEKDAYS[k.weekday()]}) {k:%H:%M}"


def _from_ms(ms) -> datetime | None:
    return datetime.fromtimestamp(ms / 1000, timezone.utc) if ms else None


def window_start(now: datetime) -> datetime:
    """이번 후보 실행이 다룰 구간의 시작: 직전 후보 실행 시각(평일 POSTINGS_CANDIDATE_HOURS)에서 1시간 겹치게.

    월요일 오전 실행은 금요일 오후 실행 이후, 곧 주말에 올라온 공고를 함께 본다.
    """
    now = now.astimezone(KST)
    slots = []
    for back in range(0, 8):
        day = (now - timedelta(days=back)).date()
        if day.weekday() >= 5:
            continue
        for hour in config.POSTINGS_CANDIDATE_HOURS:
            slots.append(datetime(day.year, day.month, day.day, hour, tzinfo=KST))
    slots = sorted((s for s in slots if s <= now + timedelta(minutes=30)), reverse=True)
    # slots[0] 은 지금 실행에 해당하는 시각, slots[1] 이 직전 실행
    previous = slots[1] if len(slots) > 1 else now - timedelta(days=1)
    return previous - timedelta(hours=1)


def daytime_open(opens: datetime, now: datetime) -> tuple[datetime, str]:
    """접수 시작 전 공고는 서버가 opensAt 에 푸시를 보낸다. 그 시각이 밤이면 아침으로 옮긴다. (opensAt, 카드에 적을 설명)

    링커리어의 접수 시작은 날짜만 있는 값(00:00)이 많아서 그대로 등록하면 자정에 알림이 간다.
    이미 접수 중인 공고는 등록 직후 푸시가 나가므로 건드리지 않는다.
    """
    if opens <= now:
        return opens, ""
    k = opens.astimezone(KST)
    if k.hour < config.POSTINGS_PUSH_FROM_HOUR:
        moved = k.replace(hour=config.POSTINGS_PUSH_FROM_HOUR, minute=0, second=0, microsecond=0)
    elif k.hour > config.POSTINGS_PUSH_TO_HOUR:
        moved = (k + timedelta(days=1)).replace(hour=config.POSTINGS_PUSH_FROM_HOUR, minute=0, second=0, microsecond=0)
    else:
        return opens, ""
    return moved.astimezone(timezone.utc), f"접수 시작 {kst_label(opens)} 을 {kst_label(moved)} 로 옮김 (밤에 푸시가 나가지 않게)"


def in_register_window(now: datetime) -> bool:
    now = now.astimezone(KST)
    return now.weekday() < 5 and config.POSTINGS_REGISTER_FROM_HOUR <= now.hour <= config.POSTINGS_REGISTER_TO_HOUR


# ---------- 직무 분류 ----------


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


class Catalog:
    """백엔드 직무 분류. 코드 검증, 라벨 표시, 답글 정정(라벨 → 코드)에 쓴다."""

    def __init__(self, data: dict):
        self.version = data.get("version")
        self.categories = data.get("categories") or []
        self.labels: dict[str, str] = {}
        for c in self.categories:
            for r in c.get("roles") or []:
                self.labels[r["code"]] = r["label"]
        self.codes = list(self.labels)

    @classmethod
    def load(cls, api=None) -> "Catalog":
        """서버 분류를 먼저 쓰고, 못 읽으면 저장소 사본(bot/job_categories_v1.json)을 쓴다."""
        if api is not None:
            try:
                return cls(api.categories())
            except Exception as exc:  # noqa: BLE001 - 분류 조회 실패로 후보 작성이 멈추면 안 된다
                print(f"(경고) 서버 직무 분류 조회 실패, 저장소 사본 사용: {exc}")
        return cls(json.loads(CATEGORIES_SNAPSHOT.read_text(encoding="utf-8")))

    def label(self, code: str) -> str:
        return self.labels.get(code, code)

    def label_line(self, codes: list[str]) -> str:
        if codes and set(codes) == set(self.codes):
            return "전체 직무"
        return ", ".join(self.label(c) for c in codes)

    def unknown(self, codes: list[str]) -> list[str]:
        return [c for c in codes if c not in self.labels]

    def resolve(self, token: str) -> list[str] | None:
        """사람이 쓴 직무 이름 하나를 코드 목록으로. 코드, 소분류 라벨, 대분류 라벨, '전체' 를 받는다. 못 찾으면 None."""
        t = _norm(token)
        if not t:
            return None
        if t in ("전체", "전체직무", "전직무", "all"):
            return list(self.codes)
        for code in self.codes:
            if t == code.lower():
                return [code]
        exact = [code for code, label in self.labels.items() if _norm(label) == t]
        if exact:
            return exact[:1]
        for c in self.categories:
            if t in (_norm(c["label"]), c["code"].lower()):
                return [r["code"] for r in c["roles"]]
        part = [code for code, label in self.labels.items() if t in _norm(label)]
        return part if len(part) == 1 else None

    def help_text(self) -> str:
        return " / ".join(f"{c['label']}: " + ", ".join(r["label"] for r in c["roles"]) for c in self.categories)


def parse_correction(text: str, catalog: Catalog) -> tuple[list[str] | None, str | None]:
    """`직무: 백엔드, 프론트엔드` 답글 → (코드 목록, 오류). 직무 줄이 없으면 (None, None)."""
    m = _CORRECTION_RE.search(text or "")
    if not m:
        return None, None
    codes: list[str] = []
    bad: list[str] = []
    for token in re.split(r"[,，、]", m.group("roles")):
        token = token.strip().strip("`")
        if not token:
            continue
        found = catalog.resolve(token)
        if found is None:
            bad.append(token)
            continue
        codes += [c for c in found if c not in codes]
    if bad:
        return None, "모르는 직무: " + ", ".join(bad)
    if not codes:
        return None, "직무가 비어 있음"
    return codes, None


# ---------- 링커리어 수집 ----------


def _strip_html(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return clean(unescape(text))


def parse_detail(html: str, aid: str) -> dict | None:
    """공고 상세 페이지의 __NEXT_DATA__ 에서 등록에 필요한 값만 뽑는다."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    state = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})
    v = state.get(f"Activity:{aid}")
    if not isinstance(v, dict):
        return None

    def names(refs) -> list[str]:
        out = []
        for r in refs or []:
            node = state.get(r["__ref"], {}) if isinstance(r, dict) and "__ref" in r else r
            name = node.get("name") if isinstance(node, dict) else None
            if name and name != "전체" and name not in out:
                out.append(name)
        return out

    duties = [d.get("title") for k, d in state.items() if k.startswith("Duty:") and isinstance(d, dict) and d.get("title")]
    text_ref = (v.get("detailText") or {}).get("__ref", "")
    apply = (v.get("applyDetail") or "").strip()
    return {
        "aid": aid,
        "source_url": f"https://linkareer.com/activity/{aid}",
        "title": clean(v.get("title", "")),
        "company": clean(v.get("organizationName", "")),
        "org_type": v.get("organizationType") or "",
        "job_types": [JOB_TYPE_KO.get(t, t) for t in (v.get("jobTypes") or [])],
        "regions": [r.get("name", "") for r in (v.get("regions") or []) if isinstance(r, dict) and r.get("name")],
        "categories": names(v.get("categories")),
        "duties": duties[:20],
        "apply_url": apply if apply.lower().startswith(("http://", "https://")) else "",
        "created": _from_ms(v.get("createdAt")),
        "opens": _from_ms(v.get("recruitStartAt")),
        "closes": _from_ms(v.get("recruitCloseAt")),
        "status": v.get("status") or "",
        "text": _strip_html((state.get(text_ref) or {}).get("text", ""))[:700],
    }


def fetch_detail(aid: str) -> dict | None:
    try:
        detail = parse_detail(get(f"https://linkareer.com/activity/{aid}").text, aid)
    except Exception as exc:  # noqa: BLE001 - 한 건 실패로 수집을 멈추지 않는다
        print(f"(경고) 공고 {aid} 상세 조회 실패: {exc}")
        detail = None
    time.sleep(0.15)
    return detail


def fetch_list(job: str, page: int) -> list[tuple[str, dict]]:
    return _activities(get(f"{LIST_URL}&filterBy_jobTypes={job}&page={page}").text)


def collect(now: datetime, since: datetime, list_fn=fetch_list, detail_fn=fetch_detail) -> list[dict]:
    """since 이후 등록된 공고 전부 + 공채는 POSTINGS_OPEN_LOOKBACK_DAYS 안에 등록된 것까지.

    목록은 최신 등록순이고 등록 시각은 상세 페이지에만 있다. 그래서 구간 안은 전부 상세를 읽고,
    구간을 지난 뒤로는 페이지 첫 공고(어디까지 왔는지 확인용)와 제목이 공채인 것만 읽는다.
    """
    open_since = min(since, now - timedelta(days=config.POSTINGS_OPEN_LOOKBACK_DAYS))
    found: dict[str, dict] = {}
    cache: dict[str, dict | None] = {}  # 같은 공고가 신입·인턴·경력 목록에 겹쳐 나온다
    for job in JOB_FILTERS:
        every = True  # 구간 안: 모든 공고의 상세를 읽는다
        for page in range(1, MAX_PAGES + 1):
            try:
                acts = list_fn(job, page)
            except Exception as exc:  # noqa: BLE001
                print(f"(경고) 링커리어 목록 {job} {page}쪽 조회 실패: {exc}")
                break
            if not acts:
                break
            in_window = in_lookback = False
            for idx, (aid, v) in enumerate(acts):
                is_open = bool(OPEN_RECRUIT_RE.search(v.get("title") or ""))
                if not (every or is_open or idx == 0):
                    continue
                if aid not in cache:
                    cache[aid] = detail_fn(aid)
                detail = cache[aid]
                if not detail or not detail.get("created"):
                    continue
                detail["is_open"] = is_open
                detail["scraps"] = int(v.get("scrapCount") or 0)
                detail["views"] = int(v.get("viewCount") or 0)
                created = detail["created"]
                in_window = in_window or created >= since
                in_lookback = in_lookback or created >= open_since
                if created >= since or (is_open and created >= open_since):
                    found[aid] = detail
            if not in_lookback:
                break
            if every and not in_window:
                every = False
    return list(found.values())


# ---------- 링크 고르기와 중복 ----------


def norm_company(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사|\s+", "", name or "").lower()


def clean_company(name: str) -> str:
    return clean(re.sub(r"\(주\)|㈜|주식회사|\(유\)", " ", name or ""))


def company_with_level(company: str, level: str) -> str:
    """푸시에 보이는 회사 이름. 지원 대상이 있으면 "에이피알 (경력 2년차~)" 처럼 뒤에 붙인다."""
    return f"{company} ({level})" if level else company


def same_posting(company: str, closes: datetime | None, other: dict) -> bool:
    """회사가 같고 마감이 하루 안으로 같으면 같은 공고로 본다. other 는 {"company", "closesAt"}."""
    a, b = norm_company(company), norm_company(other.get("company", ""))
    if not a or not b or not (a == b or a in b or b in a):
        return False
    other_closes = parse_iso(other.get("closesAt"))
    if not closes or not other_closes:
        return False
    return abs((closes - other_closes).total_seconds()) <= 86400


def link_ok(url: str) -> bool:
    if not url or len(url) > MAX_LINK or not _URI_SAFE_RE.match(url):
        return False
    u = urlparse(url)
    return bool(u.hostname) and "@" not in (u.netloc or "")


def choose_link(c: dict, taken: dict[str, dict]) -> tuple[str | None, str]:
    """등록할 link 와 카드에 적을 설명. taken 은 이미 등록됐거나 대기 중인 link → {"company","closesAt"}.

    None 이면 이미 다뤄진 공고라 후보에서 뺀다 (설명이 이유).
    """
    src = c["source_url"]
    if src in taken:
        return None, "이 공고의 링커리어 주소가 이미 등록되어 있음"
    apply = c.get("apply_url") or ""
    if not apply:
        return src, "기업 지원 페이지 주소가 없어 링커리어 주소로 등록"
    if not link_ok(apply):
        return src, "기업 지원 페이지 주소를 서버가 받지 않는 형식이라 링커리어 주소로 등록"
    other = taken.get(apply)
    if other is None:
        return apply, ""
    # 카드로 올렸던 공고면 출처가 다르므로 다른 공고다 (같은 출처는 위에서 이미 걸렀다). 카드 없이 등록된 것만 회사와 마감으로 가린다.
    if not other.get("source_url") and same_posting(c["company"], c.get("closes"), other):
        return None, f"같은 공고가 이미 등록되어 있음: {other.get('company')}"
    return src, f"기업 지원 링크가 이미 등록된 다른 공고({other.get('company')})와 같아 링커리어 주소로 대체"


# ---------- Discord 카드 ----------


def payload_of(card: dict) -> dict:
    return {k: card[k] for k in ("company", "roles", "link", "opensAt", "closesAt")}


def format_card(card: dict, catalog: Catalog) -> str:
    """승인 카드. JSON 블록이 등록 요청 본문 그대로이고 parse_card 로 복원된다."""
    opens, closes = parse_iso(card["opensAt"]), parse_iso(card["closesAt"])
    facts = [x for x in (card.get("org_type"), " ".join(card.get("job_types") or []), "/".join(card.get("regions") or [])) if x]
    facts.append(f"마감 {kst_label(closes)}")
    lines = [
        f"📌 **공고 `{card['id']}`** — {OPEN_MARK if card.get('is_open') else ''}{card['title']}",
        " | ".join(facts),
        f"직무: {catalog.label_line(card['roles'])}",
        f"출처: <{card['source_url']}>",
    ]
    if card.get("link_note"):
        lines.append(f"링크: {card['link_note']}")
    if card.get("open_note"):
        lines.append(f"접수: {card['open_note']}")
    when = (f"{config.POSTINGS_REGISTER_SLOT} 등록됨 (그 밖의 시간에 누르면 다음 평일 09시, "
            f"한 번에 {config.POSTINGS_REGISTER_PER_RUN}건씩 오래된 카드부터). ")
    if opens and opens > datetime.now(timezone.utc):
        when += f"접수 시작 전이라 푸시는 {kst_label(opens)} 에 나감"
    else:
        when += "등록 직후 푸시가 나감"
    lines += [
        f"등록될 내용 (POST {API_PATH})",
        "```json",
        json.dumps(payload_of(card), ensure_ascii=False, indent=2),
        "```",
        f"{config.EMOJI_APPROVE} 누르면 {when}",
        f"{config.EMOJI_REJECT} 폐기 | {config.POSTINGS_STALE_DAYS}일 동안 안 누르면 자동 폐기 | 직무가 틀렸으면 이 메시지에 답글 `직무: 백엔드, 프론트엔드`",
    ]
    return "\n".join(lines)


def parse_card(content: str) -> dict | None:
    m = _CARD_RE.search(content or "")
    if not m:
        return None
    try:
        payload = json.loads(m.group("json"))
    except ValueError:
        return None
    if not isinstance(payload, dict) or not all(k in payload for k in ("company", "roles", "link", "opensAt", "closesAt")):
        return None
    title = m.group("title").strip()
    is_open = title.startswith(OPEN_MARK.strip())
    return {
        "id": m.group("id"),
        "title": title[len(OPEN_MARK):].strip() if title.startswith(OPEN_MARK) else title,
        "is_open": is_open,
        "source_url": m.group("source_url"),
        **{k: payload[k] for k in ("company", "roles", "link", "opensAt", "closesAt")},
    }


def _status(dc, message: dict) -> str:
    if dc.bot_reacted(message, config.EMOJI_PUBLISHED):
        return "registered"
    if dc.bot_reacted(message, config.EMOJI_REJECTED_ACK):
        return "discarded"
    if dc.bot_reacted(message, config.EMOJI_ERROR):
        return "error"
    if dc.human_reacted(message, config.EMOJI_REJECT):
        return "rejecting"
    if dc.human_reacted(message, config.EMOJI_APPROVE):
        return "approved"
    return "waiting"


def cards_from_discord(dc, messages: list[dict] | None = None) -> list[dict]:
    """채널의 카드 목록 (최신순). 각 카드에 status, message_id, notified_at 이 붙는다."""
    messages = dc.history() if messages is None else messages
    me = dc.me()["id"]
    out = []
    for m in messages:
        if m.get("author", {}).get("id") != me:
            continue
        card = parse_card(m.get("content", ""))
        if not card:
            continue
        card["message_id"] = m["id"]
        card["notified_at"] = m.get("timestamp")
        card["status"] = _status(dc, m)
        out.append(card)
    return out


def postings_discord():
    from .discord_api import Discord

    return Discord(channel_id=config.env("DISCORD_POSTINGS_CHANNEL_ID", required=True))


def _taken_links(cards: list[dict], registered: list[dict]) -> dict[str, dict]:
    """이미 차지된 link → {"company","closesAt"}. 백엔드 등록 목록 + 폐기되지 않은 카드."""
    taken: dict[str, dict] = {}
    for c in cards:
        if c["status"] in ("waiting", "approved", "registered", "error"):
            taken.setdefault(c["link"], {"company": c["company"], "closesAt": c["closesAt"], "source_url": c["source_url"]})
    for r in registered:
        if r.get("link"):
            taken.setdefault(r["link"], {"company": r.get("company", ""), "closesAt": r.get("closesAt")})
    return taken


def _nonopen_today(cards: list[dict], today: str) -> int:
    return sum(1 for c in cards if c["id"].startswith(today) and not c.get("is_open"))


def slot_quota(cards: list[dict], now: datetime) -> int:
    """이번 실행에서 올릴 수 있는 공채 아닌 공고 수."""
    now = now.astimezone(KST)
    left = max(0, config.POSTINGS_NONOPEN_PER_DAY - _nonopen_today(cards, now.strftime("%Y-%m-%d")))
    return min(left, config.POSTINGS_NONOPEN_MORNING) if now.hour < 13 else left


# ---------- 1. 후보 수집 ----------


def _candidate_view(c: dict, link: str, note: str, since: datetime) -> dict:
    return {
        "source_url": c["source_url"],
        "title": c["title"],
        "company": clean_company(c["company"]),
        "is_open": c["is_open"],
        "in_window": c["created"] >= since,
        "org_type": c["org_type"],
        "job_types": c["job_types"],
        "regions": c["regions"],
        "linkareer_categories": c["categories"],
        "duties": c["duties"],
        "created": kst_label(c["created"]),
        "opens": kst_label(c["opens"]),
        "closes": kst_label(c["closes"]),
        "scraps": c["scraps"],
        "views": c["views"],
        "text": c["text"],
        "link": link,
        "link_note": note,
        "opensAt": to_iso(c["opens"]),
        "closesAt": to_iso(c["closes"]),
    }


def build_candidates(raw: list[dict], cards: list[dict], registered: list[dict], now: datetime, since: datetime) -> tuple[list[dict], list[str]]:
    """수집한 공고에서 이미 다룬 것과 등록할 수 없는 것을 빼고 후보 목록을 만든다. (후보, 제외 사유)"""
    carded = {c["source_url"] for c in cards}
    taken = _taken_links(cards, registered)
    out, skipped = [], []
    for c in sorted(raw, key=lambda c: (not c["is_open"], -c["scraps"], -c["views"])):
        name = f"{c['company']} {c['title']}"
        if c["source_url"] in carded:
            continue  # 이미 카드로 올렸던 공고 (승인, 폐기와 무관하게 다시 올리지 않는다)
        if not c.get("closes") or c["closes"] <= now + timedelta(hours=6):
            skipped.append(f"{name}: 마감이 없거나 6시간 안")
            continue
        if c.get("status") and c["status"] != "OPEN":
            skipped.append(f"{name}: 모집 상태 {c['status']}")
            continue
        if not c.get("opens") or c["opens"] >= c["closes"]:
            c["opens"] = c["created"]
        if not c["company"] or len(clean_company(c["company"])) > MAX_COMPANY:
            skipped.append(f"{name}: 기관명 없음 또는 {MAX_COMPANY}자 초과")
            continue
        link, note = choose_link(c, taken)
        if link is None:
            skipped.append(f"{name}: {note}")
            continue
        c["opens"], open_note = daytime_open(c["opens"], now)
        view = _candidate_view(c, link, note, since)
        view["open_note"] = open_note
        out.append(view)
    return out, skipped


def collect_candidates(since_hours: float | None = None) -> None:
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=since_hours) if since_hours else window_start(now)
    dc = postings_discord()
    cards = cards_from_discord(dc)
    registered: list[dict] = []
    try:
        from .careerform_api import CareerForm

        registered = CareerForm().postings()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - 목록을 못 읽어도 후보는 올린다. 중복은 등록 때 409 로 다시 걸린다
        print(f"(경고) 백엔드 등록 목록 조회 실패, Discord 카드만으로 중복을 거름: {exc}")
    raw = collect(now, since)
    candidates, skipped = build_candidates(raw, cards, registered, now, since)
    quota = slot_quota(cards, now)
    config.POSTINGS_DIR.mkdir(parents=True, exist_ok=True)
    CANDIDATES_FILE.write_text(json.dumps({
        "collected_at": kst_label(now), "since": kst_label(since), "nonopen_quota": quota, "candidates": candidates,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    opens = [c for c in candidates if c["is_open"]]
    rest = [c for c in candidates if not c["is_open"]]
    print(f"구간 {kst_label(since)} ~ {kst_label(now)} | 수집 {len(raw)}건 → 후보 {len(candidates)}건 (공채 {len(opens)}, 그 밖 {len(rest)})")
    print(f"공채 아닌 공고는 이번 실행에서 {quota}건까지 고를 수 있음 → {CANDIDATES_FILE}")
    for c in opens:
        print(f"  [공채] {c['company']} | {c['title']} | {c['org_type']} | 마감 {c['closes']}")
    for s in skipped:
        print(f"  제외: {s}")


# ---------- 2~3. 고른 공고 → 카드 → Discord ----------


def build_cards(data: dict, picks: dict, catalog: Catalog, cards: list[dict], now: datetime) -> tuple[list[dict], list[str]]:
    """picks.json 과 candidates.json 을 합쳐 카드를 만든다. (카드, 문제 목록). 문제가 하나라도 있으면 보내지 않는다."""
    by_url = {c["source_url"]: c for c in data.get("candidates", [])}
    problems: list[str] = []
    today = now.astimezone(KST).strftime("%Y-%m-%d")
    used = [int(c["id"].rsplit("-p", 1)[1]) for c in cards if c["id"].startswith(today)]
    seq = max(used, default=0)
    carded = {c["source_url"] for c in cards}
    taken = {c["link"] for c in cards if c["status"] in ("waiting", "approved", "registered", "error")}
    picked_urls, out = set(), []
    for p in picks.get("picks") or []:
        url = p.get("source_url", "")
        c = by_url.get(url)
        if not c:
            problems.append(f"{url}: candidates.json 에 없는 공고")
            continue
        if url in picked_urls or url in carded:
            problems.append(f"{url}: 이미 고른(또는 이미 카드로 올린) 공고")
            continue
        picked_urls.add(url)
        base = clean(p.get("company") or c["company"])
        # 지원 대상: picks 의 level 이 먼저, 없으면 링커리어의 고용 형태(신입·인턴·경력)
        level = clean(p["level"]) if isinstance(p.get("level"), str) else "·".join(c.get("job_types") or [])
        if len(level) > MAX_LEVEL or re.search(r"[()（）]", level):
            problems.append(f"{base} ({url}): level 은 괄호 없이 {MAX_LEVEL}자까지 (예: 신입, 경력 2년차~)")
            level = ""
        company = company_with_level(base, level)
        roles = list(dict.fromkeys(str(r).strip() for r in (p.get("roles") or []) if str(r).strip()))
        name = f"{company} ({url})"
        if not base or len(company) > MAX_COMPANY:
            problems.append(f"{name}: company 는 지원 대상 표기까지 1~{MAX_COMPANY}자")
        if not roles:
            problems.append(f"{name}: roles 가 비어 있음")
        if catalog.unknown(roles):
            problems.append(f"{name}: 분류에 없는 직무 코드 {catalog.unknown(roles)}")
        link, link_note = c["link"], c["link_note"]
        if link in taken and link != url:
            link, link_note = url, "기업 지원 링크가 함께 올린 다른 공고와 같아 링커리어 주소로 대체"
        if link in taken:
            problems.append(f"{name}: link 가 다른 카드와 겹침 ({link})")
        taken.add(link)
        closes = parse_iso(c["closesAt"])
        if not closes or closes <= now:
            problems.append(f"{name}: 이미 마감")
        seq += 1
        out.append({
            "id": f"{today}-p{seq}", "title": c["title"], "is_open": c["is_open"], "source_url": url,
            "org_type": c["org_type"], "job_types": c["job_types"], "regions": c["regions"],
            "link_note": link_note, "open_note": c.get("open_note", ""),
            "company": company, "roles": roles, "link": link, "opensAt": c["opensAt"], "closesAt": c["closesAt"],
        })
    skipped = {s.get("source_url"): s.get("reason", "") for s in picks.get("skip") or []}
    for c in data.get("candidates", []):
        if c["is_open"] and c["source_url"] not in picked_urls:
            if not skipped.get(c["source_url"]):
                problems.append(f"공채 누락: {c['company']} {c['title']} ({c['source_url']}). picks 에 넣거나 skip 에 이유를 적을 것")
    nonopen = sum(1 for c in out if not c["is_open"])
    quota = min(int(data.get("nonopen_quota", 0)), slot_quota(cards, now))
    if nonopen > quota:
        problems.append(f"공채 아닌 공고 {nonopen}건 > 이번 실행 한도 {quota}건")
    return out, problems


def skipped_open_note(data: dict, picks: dict) -> str:
    """카드로 올리지 않은 공채와 이유 한 묶음. 없으면 빈 문자열."""
    reasons = {x.get("source_url"): x.get("reason", "") for x in picks.get("skip") or []}
    lines = [f"- {c['company']} | {c['title']} | {reasons[c['source_url']]} <{c['source_url']}>"
             for c in data.get("candidates", []) if c["is_open"] and reasons.get(c["source_url"])]
    if not lines:
        return ""
    return ("ℹ️ 카드로 올리지 않은 공채 " + f"{len(lines)}건\n" + "\n".join(lines))[:1900]


def _load(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"{path} 없음")
    return json.loads(path.read_text(encoding="utf-8"))


def _prepare() -> tuple:
    from .careerform_api import CareerForm

    dc = postings_discord()
    api = None
    try:
        api = CareerForm()
    except SystemExit as exc:
        print(f"(경고) {exc}")
    catalog = Catalog.load(api)
    cards = cards_from_discord(dc)
    built, problems = build_cards(_load(CANDIDATES_FILE), _load(PICKS_FILE), catalog, cards, datetime.now(timezone.utc))
    return dc, catalog, built, problems


def validate_picks(show: bool = False) -> bool:
    _, catalog, built, problems = _prepare()
    for card in built:
        print(f"✓ {card['id']} {OPEN_MARK if card['is_open'] else ''}{card['company']} | {catalog.label_line(card['roles'])} | {card['link']}")
        if show:
            print(format_card(card, catalog) + "\n")
    for p in problems:
        print(f"✗ {p}")
    if not built and not problems:
        print("고른 공고 없음")
    return not problems


def notify() -> None:
    dc, catalog, built, problems = _prepare()
    if problems:
        for p in problems:
            print(f"✗ {p}")
        raise SystemExit("문제가 있어 보내지 않음. picks.json 을 고친 뒤 다시 실행")
    for card in built:
        msg = dc.send(format_card(card, catalog))
        dc.react(msg["id"], config.EMOJI_APPROVE)
        dc.react(msg["id"], config.EMOJI_REJECT)
        print(f"Discord 전송: {card['id']} {card['company']} -> message {msg['id']}")
    note = skipped_open_note(_load(CANDIDATES_FILE), _load(PICKS_FILE))
    if note:
        dc.send(note)   # 공채는 전부 올리기로 했으므로, 뺀 것이 있으면 사람이 알 수 있게 남긴다
        print(note)
    if not built:
        print("보낼 공고 없음")


# ---------- 4. 승인된 카드 등록 ----------


def _corrections(messages: list[dict], me: str) -> dict[str, dict]:
    """카드 message_id → 그 카드에 사람이 단 가장 최근 `직무:` 답글 메시지. messages 는 최신순."""
    out: dict[str, dict] = {}
    for m in messages:
        ref = (m.get("message_reference") or {}).get("message_id")
        if not ref or m.get("author", {}).get("id") == me or m.get("author", {}).get("bot"):
            continue
        if _CORRECTION_RE.search(m.get("content") or ""):
            out.setdefault(ref, m)
    return out


def _bot_replied_to(messages: list[dict], me: str, message_id: str) -> bool:
    return any(m.get("author", {}).get("id") == me and (m.get("message_reference") or {}).get("message_id") == message_id
               for m in messages)


def _alert_once_per_day(dc, messages: list[dict], me: str, text: str, now: datetime) -> None:
    today = now.astimezone(KST).date()
    for m in messages:
        if m.get("author", {}).get("id") == me and (m.get("content") or "").startswith(ALERT_PREFIX):
            ts = parse_iso(m.get("timestamp"))
            if ts and ts.astimezone(KST).date() == today:
                return
    dc.send(f"{ALERT_PREFIX}: {text}")


def _age_days(card: dict, now: datetime) -> float:
    ts = parse_iso(card.get("notified_at"))
    return (now - ts).total_seconds() / 86400 if ts else 0.0


def _discard(dc, card: dict, reason: str) -> None:
    dc.react(card["message_id"], config.EMOJI_REJECTED_ACK)
    dc.reply(card["message_id"], f"폐기: {reason}")
    print(f"폐기: {card['id']} {card['company']} ({reason})")


def _register_one(api, card: dict, payload: dict) -> tuple[str, str]:
    """(결과, 설명). 결과는 registered | exists | closed | invalid | retry."""
    status, body = api.register(payload)
    note = ""
    if status == 409 and payload["link"] != card["source_url"]:
        # 같은 링크가 이미 있다. 같은 공고면 끝, 다른 공고면 공고마다 고유한 링커리어 주소로 한 번 더.
        existing = next((r for r in api.postings() if r.get("link") == payload["link"]), None)
        if existing is None or not same_posting(payload["company"], parse_iso(payload["closesAt"]), existing):
            other = (existing or {}).get("company", "알 수 없음")
            payload = {**payload, "link": card["source_url"]}
            status, body = api.register(payload)
            note = f" | 기업 지원 링크가 다른 공고({other})와 같아 링커리어 주소로 등록"
    if status == 201:
        return "registered", f"{body.get('id')} | 푸시 예약 {body.get('deliveries')}건{note}"
    if status == 409:
        return "exists", f"같은 공고가 이미 등록되어 있어 새로 등록하지 않음 (기존 id {body.get('postingId')})"
    if status == 400 and body.get("reason") == "CLOSED":
        return "closed", "마감이 지남"
    if status == 400:
        return "invalid", f"서버가 거절: {body.get('error')} {body.get('reason', '')}".strip()
    return "retry", f"HTTP {status} {str(body)[:150]}"


def register(force: bool = False) -> None:
    now = datetime.now(timezone.utc)
    if not force and not in_register_window(now):
        print(f"등록 시간대 아님 (평일 {config.POSTINGS_REGISTER_FROM_HOUR}~{config.POSTINGS_REGISTER_TO_HOUR}시 KST). 아무것도 하지 않음")
        return
    from .careerform_api import CareerForm

    dc = postings_discord()
    messages = dc.history()
    me = dc.me()["id"]
    cards = [c for c in cards_from_discord(dc, messages) if c["status"] in ("waiting", "approved", "rejecting")]
    if not cards:
        print("처리할 카드 없음")
        return
    api = CareerForm()
    catalog = Catalog.load(api)
    corrections = _corrections(messages, me)
    counts = {"registered": 0, "discarded": 0, "waiting": 0, "held": 0, "failed": 0, "deferred": 0}
    limit = max(1, config.POSTINGS_REGISTER_PER_RUN)
    sent = 0  # 이번 실행에서 새로 등록한(또는 DRY_RUN 으로 보여 준) 공고 수
    for card in sorted(cards, key=lambda c: c["message_id"]):  # 오래된 카드부터
        closes = parse_iso(card["closesAt"])
        if card["status"] == "rejecting":
            dc.react(card["message_id"], config.EMOJI_REJECTED_ACK)
            counts["discarded"] += 1
            print(f"폐기: {card['id']} {card['company']} (❌)")
            continue
        if not closes or closes <= now:
            _discard(dc, card, f"마감({kst_label(closes) if closes else '?'}) 지남")
            counts["discarded"] += 1
            continue
        if card["status"] == "waiting":
            if _age_days(card, now) > config.POSTINGS_STALE_DAYS:
                _discard(dc, card, f"{config.POSTINGS_STALE_DAYS}일 동안 승인이 없었음")
                counts["discarded"] += 1
            else:
                counts["waiting"] += 1
            continue
        # 승인된 카드. 실행당 상한을 채웠으면 건드리지 않고 다음 실행으로 넘긴다 (오래된 카드부터 나간다)
        if sent >= limit:
            counts["deferred"] += 1
            print(f"다음 실행으로 넘김: {card['id']} {card['company']} (실행당 {limit}건)")
            continue
        payload = payload_of(card)
        fix = corrections.get(card["message_id"])
        if fix:
            roles, error = parse_correction(fix.get("content", ""), catalog)
            if error:
                if not _bot_replied_to(messages, me, fix["id"]):
                    dc.reply(fix["id"], f"직무 정정을 읽지 못해 등록을 보류함: {error}\n쓸 수 있는 이름 → {catalog.help_text()}")
                counts["held"] += 1
                print(f"보류: {card['id']} 직무 정정 오류 ({error})")
                continue
            payload["roles"] = roles
        if catalog.unknown(payload["roles"]) or not payload["roles"]:
            dc.react(card["message_id"], config.EMOJI_ERROR)
            dc.reply(card["message_id"], f"등록 실패: 분류에 없는 직무 코드 {catalog.unknown(payload['roles'])}")
            counts["failed"] += 1
            continue
        label = catalog.label_line(payload["roles"])
        if config.dry_run():
            print(f"[DRY_RUN] 등록 생략: {card['id']} {json.dumps(payload, ensure_ascii=False)}")
            sent += 1
            continue
        try:
            result, detail = _register_one(api, card, payload)
        except Exception as exc:  # noqa: BLE001 - 네트워크 오류는 다음 실행에서 다시 시도한다
            result, detail = "retry", str(exc)[:200]
        if result == "registered":
            dc.react(card["message_id"], config.EMOJI_PUBLISHED)
            dc.reply(card["message_id"], f"{REGISTERED_PREFIX}{card['company']} | {label} | {detail}")
            counts["registered"] += 1
            sent += 1
        elif result == "exists":
            dc.react(card["message_id"], config.EMOJI_PUBLISHED)
            dc.reply(card["message_id"], detail)
        elif result == "closed":
            _discard(dc, card, detail)
            counts["discarded"] += 1
        elif result == "invalid":
            dc.react(card["message_id"], config.EMOJI_ERROR)
            dc.reply(card["message_id"], f"등록 실패: {detail}")
            counts["failed"] += 1
        else:
            counts["failed"] += 1
            _alert_once_per_day(dc, messages, me, f"{detail} (승인된 카드는 그대로 두고 다음 실행에서 다시 시도)", now)
            print(f"실패(다음 실행에서 재시도): {card['id']} {detail}")
            break  # 서버나 인증 문제면 나머지도 같은 결과다
        print(f"{result}: {card['id']} {card['company']} | {label} | {detail}")
    print(f"이번 실행: 등록 {counts['registered']}건, 폐기 {counts['discarded']}건, 승인 대기 {counts['waiting']}건, "
          f"보류 {counts['held']}건, 실패 {counts['failed']}건, 다음 실행으로 넘김 {counts['deferred']}건")


_STATUS_LABEL = {"waiting": "대기", "approved": "승인됨(등록 대기)", "rejecting": "폐기 요청", "discarded": "폐기",
                 "registered": "등록됨", "error": "오류"}


def print_recent() -> None:
    cards = cards_from_discord(postings_discord())
    if not cards:
        print("Discord 에 공고 카드 없음")
        return
    for c in cards:
        closes = parse_iso(c["closesAt"])
        print(f"[{_STATUS_LABEL.get(c['status'], c['status'])}] {c['id']} {OPEN_MARK if c['is_open'] else ''}{c['company']} | "
              f"{c['title']} | 마감 {kst_label(closes) if closes else '?'} | {c['link']}")
