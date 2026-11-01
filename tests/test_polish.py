from bot.polish import check_text
from bot.sources.linkareer import parse_next_data
from datetime import datetime, timedelta, timezone
import json

GOOD_INFO = """이번 주에 접수가 끝나는 신입 공채를 모아 봤어요.

IBK투자증권 신입은 12월 4일까지예요.
한국투자증권 신입은 접속 장애 때문에 11월 20일 오전 10시로 연장됐어요.

증권사 공채는 마감 직전에 접속이 몰려서 서버가 느려진 일이 올해만 두 번 있었어요.
지원서는 마감 전날까지 넣어 두는 게 안전해요."""

GOOD_STORY = """면접에서 "다른 회사도 지원했죠?"에 거짓말한 지원자가 떨어졌다는 글이 올라왔어요.

"여기만 지원했다"고 답한 사람은 탈락했고,
"세 곳 진행 중"이라고 답한 사람은 합격했다는 내용이에요.

댓글은 두 갈래로 나뉘었어요.
뻔한 답을 싫어한 거라는 쪽,
면접관도 다 지원해 본 사람이라는 쪽.

이 질문을 받으면 뭐라고 답하는 편이세요?"""


def test_good_examples_pass():
    assert check_text(GOOD_INFO) == []
    assert check_text(GOOD_STORY) == []


def test_middle_dot_fails():
    assert any("가운뎃점" in p for p in check_text("인적사항·학력·경력을 다시 쓴다."))


def test_ai_patterns_fail():
    p = check_text("지원서 작성에 있어서 효율적인 방법을 활용하는 것이 중요하다.")
    assert any(x.startswith("H ") for x in p)
    assert any(x.startswith("E ") for x in p)
    assert any("일반화" in x for x in check_text("요즘 취준생이라면 누구나 한 번쯤 겪는 일이다."))
    assert any("1인칭" in x for x in check_text("나도 자소서 23개를 냈다."))
    assert any("이모지" in x for x in check_text("오늘 마감이다 🔥"))
    assert any("문체" in x for x in check_text("오늘 마감입니다."))
    assert any("문체" in x for x in check_text("오늘 마감이다."))
    assert not any("문체" in x for x in check_text("오늘 마감이에요. 놓치기 쉽죠."))
    assert any("설교" in x for x in check_text("다들 힘내세요."))
    assert any("긴 문장" in x for x in check_text("가" * 51 + "."))


def test_linkareer_parse():
    now = datetime(2026, 11, 1, 12, 0, tzinfo=timezone(timedelta(hours=9)))
    def ms(days):
        return int((now + timedelta(days=days)).timestamp() * 1000)
    state = {
        "Activity:1": {"title": "[A사] 신입 채용", "organizationName": "A사", "recruitCloseAt": ms(3), "jobTypes": ["NEW"]},
        "Activity:2": {"title": "[B사] 인턴", "organizationName": "B사", "recruitCloseAt": ms(30), "jobTypes": ["INTERN"]},
        "Activity:3": {"title": "[C사] 지난 공고", "organizationName": "C사", "recruitCloseAt": ms(-1), "jobTypes": ["NEW"]},
        "Other:9": {"title": "x"},
    }
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(
        {"props": {"pageProps": {"__APOLLO_STATE__": state}}}) + "</script>"
    items = parse_next_data(html, now=now)
    assert [i.title for i in items] == ["[A사] 신입 채용"]
    assert "D-3" in items[0].snippet and "신입" in items[0].tags
    assert items[0].url.endswith("/activity/1")
