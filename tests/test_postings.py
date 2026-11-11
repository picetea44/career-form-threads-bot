import json
from datetime import datetime, timedelta, timezone

import pytest

from bot import config, postings
from bot.postings import (
    KST, Catalog, build_candidates, build_cards, cards_from_discord, choose_link, collect, format_card,
    daytime_open, in_register_window, parse_card, parse_correction, parse_detail, parse_iso, same_posting, slot_quota, window_start,
)

CATALOG = Catalog(json.loads(postings.CATEGORIES_SNAPSHOT.read_text(encoding="utf-8")))
NOW = datetime(2026, 11, 11, 1, 7, tzinfo=timezone.utc)  # 11/11(수) 10:07 KST
SRC = "https://linkareer.com/activity/1"


def card(**kw):
    c = {"id": "2026-11-11-p1", "title": "삼성바이오로직스 신입사원 공개채용", "is_open": True, "source_url": SRC,
         "org_type": "대기업", "job_types": ["신입"], "regions": ["인천"], "link_note": "",
         "company": "삼성바이오로직스", "roles": ["RND.RND", "RND.QUALITY"], "link": "https://careers.example.com/jobs/1",
         "opensAt": "2026-11-10T00:00:00Z", "closesAt": "2026-11-24T08:00:00Z"}
    c.update(kw)
    return c


# ---------- 시간 ----------


def test_parse_iso_variants():
    assert parse_iso("2026-11-24T08:00:00Z") == datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    assert parse_iso("2026-11-24T14:59:59.999Z") == datetime(2026, 11, 24, 14, 59, 59, tzinfo=timezone.utc)
    assert parse_iso("2026-11-24T08:00Z") == datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    assert parse_iso("2026-11-11T10:00:00.123456+00:00") == datetime(2026, 11, 11, 10, tzinfo=timezone.utc)
    assert parse_iso("2026-11-24T17:00:00+09:00") == datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    assert parse_iso("내일") is None and parse_iso(None) is None


def test_window_start_covers_weekend_on_monday():
    wed_am = datetime(2026, 11, 11, 10, 7, tzinfo=KST)
    assert window_start(wed_am) == datetime(2026, 11, 10, 15, tzinfo=KST)   # 화 16시 실행 이후 (1시간 겹침)
    wed_pm = datetime(2026, 11, 11, 16, 7, tzinfo=KST)
    assert window_start(wed_pm) == datetime(2026, 11, 11, 9, tzinfo=KST)
    mon_am = datetime(2026, 11, 9, 10, 7, tzinfo=KST)
    assert window_start(mon_am) == datetime(2026, 11, 6, 15, tzinfo=KST)    # 금 16시 실행 이후 → 주말분 포함


def test_register_window_is_weekday_daytime():
    assert in_register_window(datetime(2026, 11, 11, 9, 7, tzinfo=KST))
    assert in_register_window(datetime(2026, 11, 11, 21, 7, tzinfo=KST))
    assert not in_register_window(datetime(2026, 11, 11, 22, 7, tzinfo=KST))
    assert not in_register_window(datetime(2026, 11, 11, 8, 59, tzinfo=KST))
    assert not in_register_window(datetime(2026, 11, 14, 12, 0, tzinfo=KST))  # 토요일


# ---------- 직무 ----------


def test_correction_labels_codes_and_groups():
    assert parse_correction("직무: 백엔드, 프론트엔드", CATALOG) == (["IT.BACKEND", "IT.FRONTEND"], None)
    assert parse_correction("직무：IT.QA , 품질", CATALOG) == (["IT.QA", "RND.QUALITY"], None)
    assert parse_correction("이건 아닌 듯\n직무: AI/ML, 인프라", CATALOG) == (["IT.AI_ML", "IT.INFRA"], None)
    roles, err = parse_correction("직무: 디자인", CATALOG)      # 대분류 → 그 아래 전부
    assert roles == ["DESIGN.UX_UI", "DESIGN.GRAPHIC"] and err is None
    roles, err = parse_correction("직무: 전체", CATALOG)
    assert set(roles) == set(CATALOG.codes) and CATALOG.label_line(roles) == "전체 직무"
    assert parse_correction("직무: 영업", CATALOG) == (["SALES.SALES"], None)  # 소분류 라벨이 대분류보다 먼저
    assert parse_correction("직무: 브랜드", CATALOG) == (["MARKETING.BRAND"], None)


def test_correction_errors_and_non_corrections():
    assert parse_correction("좋네", CATALOG) == (None, None)
    roles, err = parse_correction("직무: 백엔드, 우주비행", CATALOG)
    assert roles is None and "우주비행" in err


# ---------- 링크 ----------


def cand(**kw):
    c = {"source_url": SRC, "company": "(주)안랩", "apply_url": "https://ahnlab.recruiter.co.kr/career/2026",
         "closes": datetime(2026, 11, 24, 8, tzinfo=timezone.utc)}
    c.update(kw)
    return c


def test_choose_link_prefers_company_page():
    assert choose_link(cand(), {}) == ("https://ahnlab.recruiter.co.kr/career/2026", "")


def test_choose_link_falls_back_when_missing_or_unsafe():
    link, note = choose_link(cand(apply_url=""), {})
    assert link == SRC and "없어" in note
    link, note = choose_link(cand(apply_url="https://example.com/채용 공고"), {})
    assert link == SRC and "형식" in note


def test_choose_link_duplicate_other_posting_uses_linkareer():
    taken = {"https://ahnlab.recruiter.co.kr/career/2026": {"company": "안랩", "closesAt": "2026-06-30T14:59:59Z"}}
    link, note = choose_link(cand(), taken)   # 같은 회사의 지난 공고가 채용 홈 주소를 쥐고 있다
    assert link == SRC and "대체" in note


def test_choose_link_same_posting_is_skipped():
    taken = {"https://ahnlab.recruiter.co.kr/career/2026": {"company": "안랩", "closesAt": "2026-11-24T08:00:00Z"}}
    link, note = choose_link(cand(), taken)
    assert link is None and "이미" in note
    # 같은 링크라도 다른 출처의 카드가 쥐고 있으면 다른 공고(같은 채용의 다른 직무)다
    taken["https://ahnlab.recruiter.co.kr/career/2026"]["source_url"] = "https://linkareer.com/activity/2"
    assert choose_link(cand(), taken)[0] == SRC
    assert choose_link(cand(), {SRC: {"company": "안랩", "closesAt": "2026-11-24T08:00:00Z"}})[0] is None


def test_same_posting_needs_company_and_deadline():
    closes = datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    assert same_posting("(주)안랩", closes, {"company": "안랩", "closesAt": "2026-11-24T14:59:59.999Z"})
    assert not same_posting("안랩", closes, {"company": "안랩", "closesAt": "2026-12-24T08:00:00Z"})
    assert not same_posting("안랩", closes, {"company": "한화", "closesAt": "2026-11-24T08:00:00Z"})


# ---------- 카드 ----------


def test_card_roundtrip_keeps_payload_exact():
    text = format_card(card(link_note="기업 지원 페이지 주소가 없어 링커리어 주소로 등록"), CATALOG)
    assert "직무: 연구개발, 품질" in text and "매시 7분" in text and "등록 직후 푸시" in text and "POST /api/v1/notifications/admin/postings" in text
    assert len(text) < 2000
    back = parse_card(text)
    assert back["id"] == "2026-11-11-p1" and back["is_open"] and back["title"] == "삼성바이오로직스 신입사원 공개채용"
    assert postings.payload_of(back) == postings.payload_of(card())
    assert parse_card(format_card(card(is_open=False), CATALOG))["is_open"] is False
    assert parse_card("📝 **초안 `2026-11-11-1`** — 주제") is None


def test_card_notes_future_open_date():
    future = datetime.now(timezone.utc) + timedelta(days=2)
    closes = (future + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = format_card(card(opensAt=future.strftime("%Y-%m-%dT%H:%M:%SZ"), closesAt=closes, open_note="접수 시작 옮김"), CATALOG)
    assert "접수 시작 전이라 푸시는" in text and "접수: 접수 시작 옮김" in text and "등록 직후 푸시" not in text


def test_daytime_open_moves_night_start_to_morning():
    midnight = datetime(2027, 1, 5, 0, 0, tzinfo=KST)
    moved, note = daytime_open(midnight, NOW)
    assert moved == datetime(2027, 1, 5, 9, 0, tzinfo=KST) and "옮김" in note
    late = datetime(2027, 1, 5, 23, 0, tzinfo=KST)
    assert daytime_open(late, NOW)[0] == datetime(2027, 1, 6, 9, 0, tzinfo=KST)
    noon = datetime(2027, 1, 5, 12, 0, tzinfo=KST)
    assert daytime_open(noon, NOW) == (noon, "")
    past = NOW - timedelta(days=1)                      # 이미 접수 중이면 그대로
    assert daytime_open(past, NOW) == (past, "")


# ---------- 가짜 Discord / 백엔드 ----------


class FakeDiscord:
    def __init__(self):
        self.msgs = []          # 최신순
        self.sent, self.reacted, self.replies = [], [], []
        self._n = 1000

    def me(self):
        return {"id": "bot"}

    def add(self, content, author="bot", ref=None, human=(), bot=(), ts=None):
        self._n += 1
        m = {"id": str(self._n), "content": content, "author": {"id": author, "bot": author == "bot"},
             "timestamp": (ts or NOW).isoformat(), "_human": set(human), "_bot": set(bot)}
        if ref:
            m["message_reference"] = {"message_id": ref}
        self.msgs.insert(0, m)
        return m

    def history(self, max_messages=400):
        return self.msgs

    def bot_reacted(self, m, emoji):
        return emoji in m["_bot"]

    def human_reacted(self, m, emoji):
        return emoji in m["_human"]

    def react(self, mid, emoji):
        self.reacted.append((mid, emoji))
        next(m for m in self.msgs if m["id"] == mid)["_bot"].add(emoji)

    def reply(self, mid, content):
        self.replies.append((mid, content))
        return self.add(content, ref=mid)

    def send(self, content):
        self.sent.append(content)
        return self.add(content)


class FakeApi:
    def __init__(self, rows=(), status=201):
        self.rows, self.status, self.calls = list(rows), status, []

    def categories(self):
        return json.loads(postings.CATEGORIES_SNAPSHOT.read_text(encoding="utf-8"))

    def postings(self):
        return self.rows

    def register(self, payload):
        self.calls.append(payload)
        if self.status != 201:
            return self.status, {"error": "X"}
        if any(r["link"] == payload["link"] for r in self.rows):
            return 409, {"error": "DUPLICATE_LINK", "postingId": "old"}
        self.rows.append({"id": "new", **payload})
        return 201, {"id": "a" * 32, "scheduledAt": payload["opensAt"], "deliveries": 12}


@pytest.fixture
def env(monkeypatch):
    dc, api = FakeDiscord(), FakeApi()
    monkeypatch.setattr(postings, "postings_discord", lambda: dc)
    monkeypatch.setattr("bot.careerform_api.CareerForm", lambda *a, **k: api)
    monkeypatch.setattr(postings, "in_register_window", lambda now: True)
    monkeypatch.setenv("DRY_RUN", "false")
    return dc, api


def live(**kw):
    """지금 기준으로 접수 중인 카드."""
    n = datetime.now(timezone.utc)
    return card(opensAt=(n - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                closesAt=(n + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"), **kw)


def now_ts(days_ago=0.0):
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


def test_register_approved_card(env):
    dc, api = env
    m = dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    assert api.calls == [postings.payload_of(live())]
    assert (m["id"], config.EMOJI_PUBLISHED) in dc.reacted
    assert dc.replies[-1][1].startswith("등록 완료 삼성바이오로직스 | 연구개발, 품질") and "푸시 예약 12건" in dc.replies[-1][1]
    api.calls.clear()
    postings.register()          # 두 번째 실행은 🚀 를 보고 다시 등록하지 않는다
    assert api.calls == []


def test_register_caps_per_run_and_carries_over(env):
    dc, api = env
    companies = ["가나", "다라", "마바", "사아", "자차"]
    msgs = [dc.add(format_card(live(id=f"2026-11-11-p{i}", company=name, link=f"https://example.com/{i}",
                                    source_url=f"https://linkareer.com/activity/{i}"), CATALOG), human={"✅"}, ts=now_ts())
            for i, name in enumerate(companies, 1)]
    done = lambda: [m["id"] in {mid for mid, e in dc.reacted if e == config.EMOJI_PUBLISHED} for m in msgs]
    postings.register()
    assert [c["company"] for c in api.calls] == companies[:2]          # 오래된 카드부터 2건
    assert done() == [True, True, False, False, False]                 # 나머지는 승인 상태 그대로
    postings.register()
    assert [c["company"] for c in api.calls] == companies[:4]
    postings.register()
    assert [c["company"] for c in api.calls] == companies and all(done())
    postings.register()
    assert len(api.calls) == 5                                          # 더 등록할 것이 없다


def test_register_ignores_unapproved_and_discards_rejected(env):
    dc, api = env
    waiting = dc.add(format_card(live(), CATALOG), ts=now_ts())
    rejected = dc.add(format_card(live(id="2026-11-11-p2", link="https://b.example.com/2"), CATALOG), human={"❌"}, ts=now_ts())
    postings.register()
    assert api.calls == []
    assert (rejected["id"], config.EMOJI_REJECTED_ACK) in dc.reacted
    assert not any(mid == waiting["id"] for mid, _ in dc.reacted)


def test_register_applies_role_correction_reply(env):
    dc, api = env
    m = dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    dc.add("직무: 생산", author="human", ref=m["id"])
    dc.add("직무: 백엔드, 데이터", author="human", ref=m["id"])     # 가장 최근 답글이 이긴다
    postings.register()
    assert api.calls[0]["roles"] == ["IT.BACKEND", "IT.DATA"]
    assert "백엔드, 데이터" in dc.replies[-1][1]


def test_register_holds_on_bad_correction_and_answers_once(env):
    dc, api = env
    m = dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    fix = dc.add("직무: 우주비행", author="human", ref=m["id"])
    postings.register()
    postings.register()
    assert api.calls == []
    assert [mid for mid, _ in dc.replies] == [fix["id"]]            # 같은 답글에 안내는 한 번만
    assert not any(mid == m["id"] for mid, _ in dc.reacted)


def test_register_discards_stale_waiting_and_closed(env):
    dc, api = env
    old = dc.add(format_card(live(), CATALOG), ts=now_ts(3.5))
    closed = dc.add(format_card(card(id="2026-11-11-p2", link="https://b.example.com/2",
                                     closesAt="2026-01-01T00:00:00Z", opensAt="2025-12-01T00:00:00Z"), CATALOG),
                    human={"✅"}, ts=now_ts())
    postings.register()
    assert api.calls == []
    assert (old["id"], config.EMOJI_REJECTED_ACK) in dc.reacted and (closed["id"], config.EMOJI_REJECTED_ACK) in dc.reacted
    assert any("3일" in text for _, text in dc.replies) and any("마감" in text for _, text in dc.replies)


def test_register_keeps_old_card_if_approved(env):
    dc, api = env
    dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts(4))   # 연휴에 눌러 둔 승인은 버리지 않는다
    postings.register()
    assert len(api.calls) == 1


def test_register_future_open_registers_now_and_server_schedules_push(env):
    dc, api = env
    n = datetime.now(timezone.utc)
    dc.add(format_card(card(opensAt=(n + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            closesAt=(n + timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%SZ")), CATALOG),
           human={"✅"}, ts=now_ts())
    postings.register()
    assert len(api.calls) == 1


def test_register_duplicate_link_of_other_posting_retries_with_linkareer(env):
    dc, api = env
    c = live()
    api.rows.append({"id": "old", "company": "다른회사", "link": c["link"], "closesAt": "2026-06-30T00:00:00Z"})
    m = dc.add(format_card(c, CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    assert [p["link"] for p in api.calls] == [c["link"], SRC]
    assert (m["id"], config.EMOJI_PUBLISHED) in dc.reacted and "링커리어 주소로 등록" in dc.replies[-1][1]


def test_register_duplicate_of_same_posting_does_not_register_twice(env):
    dc, api = env
    c = live()
    api.rows.append({"id": "old", "company": c["company"], "link": c["link"], "closesAt": c["closesAt"]})
    m = dc.add(format_card(c, CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    assert len(api.calls) == 1
    assert (m["id"], config.EMOJI_PUBLISHED) in dc.reacted and "새로 등록하지 않음" in dc.replies[-1][1]


def test_register_server_error_keeps_card_and_alerts_once(env):
    dc, api = env
    api.status = 401
    m = dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    dc.add(format_card(live(id="2026-11-11-p2", link="https://b.example.com/2"), CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    postings.register()
    assert len(api.calls) == 2                                  # 실행마다 첫 카드에서 멈춘다
    assert not any(mid == m["id"] for mid, _ in dc.reacted)     # 카드는 승인 상태로 남는다
    assert len([s for s in dc.sent if s.startswith(postings.ALERT_PREFIX)]) == 1


def test_register_outside_window_does_nothing(env, monkeypatch):
    dc, api = env
    monkeypatch.setattr(postings, "in_register_window", lambda now: False)
    dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    assert api.calls == [] and dc.reacted == []


def test_dry_run_does_not_register(env, monkeypatch):
    dc, api = env
    monkeypatch.setenv("DRY_RUN", "true")
    dc.add(format_card(live(), CATALOG), human={"✅"}, ts=now_ts())
    postings.register()
    assert api.calls == [] and dc.reacted == []


# ---------- 후보와 고르기 ----------


def raw(aid, company, title, is_open=False, created=None, apply="", closes_days=14, **kw):
    created = created or NOW - timedelta(hours=3)
    d = {"aid": aid, "source_url": f"https://linkareer.com/activity/{aid}", "title": title, "company": company,
         "org_type": "대기업", "job_types": ["신입"], "regions": ["서울"], "categories": [], "duties": [],
         "apply_url": apply, "created": created, "opens": created, "closes": NOW + timedelta(days=closes_days),
         "status": "OPEN", "text": "", "is_open": is_open, "scraps": 0, "views": 0}
    d.update(kw)
    return d


def test_build_candidates_filters_and_orders():
    since = NOW - timedelta(hours=19)
    carded = [{**card(), "status": "discarded", "source_url": "https://linkareer.com/activity/9"}]
    registered = [{"company": "한화", "link": "https://hanwha.example.com/apply", "closesAt": (NOW + timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")}]
    rows = [
        raw("1", "토스", "서버 개발자", scraps=5),
        raw("2", "삼성전자", "신입사원 공개채용", is_open=True, created=NOW - timedelta(days=2)),
        raw("9", "카카오", "이미 폐기한 공고"),
        raw("3", "한화", "신입 공채", is_open=True, apply="https://hanwha.example.com/apply"),   # 이미 등록된 같은 공고
        raw("4", "곧마감", "내일 새벽 마감", closes_days=0.1),
    ]
    out, skipped = build_candidates(rows, carded, registered, NOW, since)
    assert [c["company"] for c in out] == ["삼성전자", "토스"]      # 공채 먼저
    assert out[0]["in_window"] is False and out[1]["in_window"] is True
    assert out[1]["link"] == "https://linkareer.com/activity/1" and "없어" in out[1]["link_note"]
    assert any("한화" in s and "이미" in s for s in skipped) and any("곧마감" in s for s in skipped)


def data_for(*rows, quota=3):
    out, _ = build_candidates(list(rows), [], [], NOW, NOW - timedelta(hours=19))
    return {"nonopen_quota": quota, "candidates": out}


def test_build_cards_requires_every_open_recruit():
    data = data_for(raw("1", "토스", "서버 개발자"), raw("2", "삼성전자", "신입사원 공개채용", is_open=True))
    picks = {"picks": [{"source_url": "https://linkareer.com/activity/1", "roles": ["IT.BACKEND"]}]}
    built, problems = build_cards(data, picks, CATALOG, [], NOW)
    assert any("공채 누락" in p for p in problems)
    picks["skip"] = [{"source_url": "https://linkareer.com/activity/2", "reason": "채용이 아니라 설명회 공지"}]
    built, problems = build_cards(data, picks, CATALOG, [], NOW)
    assert problems == [] and [c["id"] for c in built] == ["2026-11-11-p1"]


def test_skipped_open_recruits_are_reported():
    data = data_for(raw("1", "토스", "서버 개발자"), raw("2", "삼성서울병원", "방사선사 신입사원 채용", is_open=True))
    picks = {"picks": [], "skip": [{"source_url": "https://linkareer.com/activity/2", "reason": "분류에 맞는 직무 없음"},
                                   {"source_url": "https://linkareer.com/activity/1", "reason": "이름 모르는 곳"}]}
    note = postings.skipped_open_note(data, picks)
    assert "1건" in note and "삼성서울병원" in note and "분류에 맞는 직무 없음" in note and "토스" not in note
    assert postings.skipped_open_note(data, {"picks": []}) == ""


def test_build_cards_validates_roles_quota_and_numbering():
    rows = [raw(str(i), f"회사{i}", "채용") for i in range(1, 5)]
    data = data_for(*rows, quota=3)
    picks = {"picks": [{"source_url": r["source_url"], "roles": ["IT.BACKEND"]} for r in rows]}
    _, problems = build_cards(data, picks, CATALOG, [], NOW)
    assert any("한도 3건" in p for p in problems)
    picks = {"picks": [{"source_url": rows[0]["source_url"], "roles": ["IT.NOPE"]},
                       {"source_url": rows[1]["source_url"], "roles": []},
                       {"source_url": "https://linkareer.com/activity/404", "roles": ["IT.QA"]}]}
    _, problems = build_cards(data, picks, CATALOG, [], NOW)
    assert any("IT.NOPE" in p for p in problems) and any("비어" in p for p in problems) and any("없는 공고" in p for p in problems)
    existing = [{**card(id="2026-11-11-p4"), "status": "waiting", "source_url": "https://linkareer.com/activity/77"}]
    built, problems = build_cards(data, {"picks": [{"source_url": rows[0]["source_url"], "roles": ["IT.QA"], "company": "회사일"}]},
                                  CATALOG, existing, NOW)
    assert problems == [] and built[0]["id"] == "2026-11-11-p5" and built[0]["company"] == "회사일 (신입)"


def test_build_cards_appends_level_to_company():
    url = "https://linkareer.com/activity/1"
    data = data_for(raw("1", "(주)에이피알", "백엔드 개발자", job_types=["신입", "경력"]))

    def company(**pick):
        built, problems = build_cards(data, {"picks": [{"source_url": url, "roles": ["IT.BACKEND"], **pick}]}, CATALOG, [], NOW)
        return (built[0]["company"] if built else None), problems

    assert company(company="에이피알", level="경력 2년차~") == ("에이피알 (경력 2년차~)", [])
    assert company(company="에이피알") == ("에이피알 (신입·경력)", [])       # level 이 없으면 링커리어 고용 형태
    assert company(company="에이피알", level="") == ("에이피알", [])          # 빈 문자열이면 붙이지 않는다
    _, problems = company(company="에이피알", level="경력 (2년차)")
    assert any("level" in p for p in problems)
    _, problems = company(company="가" * 78, level="신입")
    assert any("company" in p for p in problems)
    # 표기가 붙어도 같은 회사로 본다 (중복 판정)
    assert same_posting("에이피알", NOW, {"company": "에이피알 (경력 2년차~)", "closesAt": postings.to_iso(NOW)})


def test_build_cards_same_batch_duplicate_link_uses_linkareer():
    shared = "https://careers.example.com/home"
    data = data_for(raw("1", "회사A", "마케터", apply=shared), raw("2", "회사A", "디자이너", apply=shared))
    picks = {"picks": [{"source_url": "https://linkareer.com/activity/1", "roles": ["MARKETING.CONTENT"]},
                       {"source_url": "https://linkareer.com/activity/2", "roles": ["DESIGN.UX_UI"]}]}
    built, problems = build_cards(data, picks, CATALOG, [], NOW)
    assert problems == [] and [c["link"] for c in built] == [shared, "https://linkareer.com/activity/2"]
    assert "대체" in built[1]["link_note"]


def test_slot_quota_morning_and_daily_cap():
    morning = datetime(2026, 11, 11, 10, 7, tzinfo=KST)
    evening = datetime(2026, 11, 11, 16, 7, tzinfo=KST)
    sent = [{**card(id=f"2026-11-11-p{i}", is_open=False)} for i in range(1, 4)]
    assert slot_quota([], morning) == 3 and slot_quota([], evening) == 5
    assert slot_quota(sent, evening) == 2
    assert slot_quota(sent + [card(id="2026-11-11-p9", is_open=True)], evening) == 2   # 공채는 한도에 안 든다


def test_cards_from_discord_reads_status():
    dc = FakeDiscord()
    dc.add(format_card(card(), CATALOG), human={"✅"})
    dc.add(format_card(card(id="2026-11-11-p2"), CATALOG), bot={"🚀"}, human={"✅"})
    dc.add("그냥 잡담", author="human")
    assert [(c["id"], c["status"]) for c in cards_from_discord(dc)] == [("2026-11-11-p2", "registered"), ("2026-11-11-p1", "approved")]


# ---------- 링커리어 ----------


def _page(aid, **activity):
    state = {f"Activity:{aid}": {"id": aid, "title": "[대상]신입/경력사원 채용", "organizationName": "대상", **activity},
             "Category:1": {"name": "생산/공정관리"}, "Category:2": {"name": "전체"},
             "ActivityText:9": {"text": "<div><p>모집 부문: <b>생산관리</b></p><script>x()</script></div>"},
             "Duty:5": {"title": "기술관리"}}
    # Next.js 는 데이터 안의 </ 를 이스케이프해서 내보낸다
    body = json.dumps({"props": {"pageProps": {"__APOLLO_STATE__": state}}}).replace("</", "<\\/")
    return '<script id="__NEXT_DATA__" type="application/json">' + body + "</script>"


def test_parse_detail_extracts_registration_fields():
    d = parse_detail(_page("7", applyDetail="https://career.daesang.com/ko/job", createdAt=1794323176000,
                           recruitStartAt=1794236400000, recruitCloseAt=1795359599999, jobTypes=["NEW", "EXPERIENCED"],
                           organizationType="중견기업", status="OPEN", categories=[{"__ref": "Category:1"}, {"__ref": "Category:2"}],
                           detailText={"__ref": "ActivityText:9"}, regions=[{"name": "경기"}]), "7")
    assert d["apply_url"] == "https://career.daesang.com/ko/job" and d["company"] == "대상"
    assert d["job_types"] == ["신입", "경력"] and d["categories"] == ["생산/공정관리"] and d["duties"] == ["기술관리"]
    assert d["text"] == "모집 부문: 생산관리" and d["closes"] > d["opens"]
    assert parse_detail(_page("8", applyDetail="recruit@example.com"), "8")["apply_url"] == ""   # 이메일 접수
    assert parse_detail("<html></html>", "8") is None


def test_collect_stops_reading_everything_after_window():
    since = NOW - timedelta(hours=19)
    ages = {"a1": 2, "a2": 5, "b1": 30, "b2": 40, "b3": 45, "c1": 100, "c2": 110}   # 등록 후 지난 시간
    pages = {1: [("a1", {"title": "개발자 채용"}), ("a2", {"title": "신입사원 공개채용"})],
             2: [("b1", {"title": "마케터 채용"}), ("b2", {"title": "대졸 신입 공채"}), ("b3", {"title": "디자이너"})],
             3: [("c1", {"title": "오래된 공고"}), ("c2", {"title": "오래된 공채"})]}
    asked = []

    def detail_fn(aid):
        asked.append(aid)
        return raw(aid, aid, "t", created=NOW - timedelta(hours=ages[aid]))

    found = collect(NOW, since, list_fn=lambda job, page: pages.get(page, []) if job == "NEW" else [], detail_fn=detail_fn)
    assert sorted(d["aid"] for d in found) == ["a1", "a2", "b2"]     # 구간 안 전부 + 3일 안의 공채
    assert "b3" in asked          # 2쪽까지는 구간 안인지 몰라 전부 읽는다
    assert asked.count("a1") == 1 and "c2" in asked and len(asked) == 7
