from bot.polish import check_text
from bot.sources.linkareer import parse_next_data
from datetime import datetime, timedelta, timezone
import json

GOOD_INFO = """📍한전 체험형 인턴 450명 뽑음, 마감 11/5(수) 11시
밤 12시 아니고 오전 11시임

1. 한국전력공사 2차 체험형 청년인턴
2. 6개월 근무, 월 215만원 수준
3. 학력 제한 없음
4. 근무지 전국 사업소
5. 수료하면 대졸공채 필기 가점

공백기 긴 사람이 이력서 한 줄 채우기 제일 좋은 자리임"""

GOOD_STORY = """<면접에서 "다른 데도 지원했죠?" 받았을 때>
여기만 지원했다고 한 사람은 떨어지고
세 곳 진행 중이라고 한 사람은 붙었다는 글 올라옴

면접관이 거짓말을 알아본 게 아니라
뻔한 답이 싫었던 거라는 댓글이 제일 많았음
어차피 면접관도 다 지원해 본 사람이라는 말도 있고

이 질문 받으면 뭐라고 답함?"""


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
    assert any("이모지" in x for x in check_text("오늘 마감임 🔥"))
    assert not any("이모지" in x for x in check_text("📍오늘 마감임"))
    assert any("이모지" in x for x in check_text("📍오늘 마감임\n📍하나 더"))
    assert any("문체" in x for x in check_text("오늘 마감입니다."))
    assert any("문체" in x or "해요" in x for x in check_text("오늘 마감이에요. 놓치기 쉽죠."))
    assert not any("문체" in x or "해요" in x for x in check_text("오늘 마감임. 놓치면 끝이다."))
    assert any("속어" in x for x in check_text("국룰임 ㅋㅋ 핵인정 ㄷㄷ"))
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
    assert [i.title for i in items] == ["[A사] 신입 채용", "[B사] 인턴"]
    assert "D-3" in items[0].snippet and "신입" in items[0].tags and "마감임박" in items[0].tags
    assert "신규" in items[1].tags and "마감임박" not in items[1].tags
    assert items[0].url.endswith("/activity/1")


def test_linkareer_open_recruit_gets_tag_and_bonus():
    now = datetime(2026, 11, 6, 8, 0, tzinfo=timezone(timedelta(hours=9)))
    def ms(days):
        return int((now + timedelta(days=days)).timestamp() * 1000)
    state = {
        "Activity:1": {"title": "[안랩] 2026 신입/경력 공개채용 (연구소)", "organizationName": "안랩",
                       "recruitCloseAt": ms(23), "jobTypes": ["NEW"], "scrapCount": 5},
        "Activity:2": {"title": "[B사] 마케팅 인턴 모집", "organizationName": "B사",
                       "recruitCloseAt": ms(23), "jobTypes": ["INTERN"], "scrapCount": 30},
    }
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(
        {"props": {"pageProps": {"__APOLLO_STATE__": state}}}) + "</script>"
    fresh = {i.title[:4]: i for i in parse_next_data(html, now=now)}
    assert "공채" in fresh["[안랩]"].tags and "공채" not in fresh["[B사]"].tags
    assert fresh["[안랩]"].score > fresh["[B사]"].score        # 스크랩이 적어도 신규 공채가 앞선다
    old = {i.title[:4]: i for i in parse_next_data(html, now=now, rank_offset=20)}
    assert "신규" not in old["[안랩]"].tags and "공채" in old["[안랩]"].tags
    assert 0 < old["[안랩]"].score - 5 < fresh["[안랩]"].score - 5  # 신규가 떨어지면 가산이 줄지만 남는다
