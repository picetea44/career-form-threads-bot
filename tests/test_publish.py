from datetime import datetime, timedelta

from bot import config
from bot.drafts import KST, format_for_discord, parse_discord_message, stale_reason, validate
from bot.publish import BODY_LINK_MARK, PUBLISHED_PREFIX, body_links_today, published_count, sweep_stale

NOW = datetime(2026, 11, 4, 12, 0, tzinfo=KST)
TEXT = "📍한전 체험형 인턴 450명 뽑음, 마감 11/5(수) 11시\n밤 12시 아니고 오전 11시임\n\n1. 한국전력공사 2차 체험형 청년인턴\n2. 학력 제한 없음\n\n공백기 긴 사람이 이력서 한 줄 채우기 제일 좋은 자리임"


def draft(**kw):
    d = {"id": "2026-11-04-1", "topic": "t", "kind": "info", "deadline": "2026-11-05 11:00",
         "source_url": "https://example.com/a", "text": TEXT, "include_link": False}
    d.update(kw)
    return d


def test_deadline_roundtrip():
    back = parse_discord_message(format_for_discord(draft()))
    assert back["kind"] == "info" and back["deadline"] == "2026-11-05 11:00"
    back = parse_discord_message(format_for_discord(draft(kind="story", deadline=None)))
    assert back["kind"] == "story" and back["deadline"] is None


def test_old_message_without_meta_still_parses():
    old = "📝 **초안 `2026-11-01-3`** — 주제\n출처: <https://x.y/z>\n```\n본문\n```\n✅ 승인"
    back = parse_discord_message(old)
    assert back and back["kind"] is None and back["deadline"] is None and back["text"] == "본문"


def test_stale_reason():
    assert stale_reason(draft(), NOW) is None
    assert "지남" in stale_reason(draft(), NOW + timedelta(days=1))
    assert "3일" in stale_reason(draft(deadline=None), NOW + timedelta(days=4))
    assert stale_reason(draft(kind="story", deadline=None), NOW + timedelta(days=30)) is None
    assert "3일" in stale_reason(draft(kind=None, deadline=None), NOW + timedelta(days=4))  # 옛 형식 메시지


def test_validate_deadline_and_relative_dates():
    future = (datetime.now(KST) + timedelta(days=3)).strftime("%Y-%m-%d %H:%M")
    assert validate(draft(deadline=future), []) == []
    assert any("deadline" in p for p in validate(draft(deadline=None), []))
    assert any("이미 지남" in p for p in validate(draft(deadline="2020-01-01 00:00"), []))
    assert any("형식" in p for p in validate(draft(deadline="11/5 11시"), []))
    assert any("상대 날짜" in p for p in validate(draft(deadline=future, text=TEXT.replace("11/5(수) 11시", "D-3")), []))


class _FakeDiscord:
    def __init__(self, messages):
        self.messages_ = messages
        self.reacted, self.replies = [], []

    def me(self):
        return {"id": "bot"}

    def my_messages(self, limit=100):
        return [m for m in self.messages_ if m["author"]["id"] == "bot"]

    def react(self, mid, emoji):
        self.reacted.append((mid, emoji))

    def reply(self, mid, content):
        self.replies.append((mid, content))


def test_body_links_today():
    def msg(ts, content):
        return {"id": "x", "author": {"id": "bot"}, "content": content, "timestamp": ts}
    dc = _FakeDiscord([
        msg("2026-11-04T01:00:00Z", f"{PUBLISHED_PREFIX}https://t/1 {BODY_LINK_MARK}"),   # KST 10:00 오늘
        msg("2026-11-04T03:00:00Z", f"{PUBLISHED_PREFIX}https://t/2 (링크: 없음)"),
        msg("2026-11-03T01:00:00Z", f"{PUBLISHED_PREFIX}https://t/3 {BODY_LINK_MARK}"),   # 어제
        msg("2026-11-04T02:00:00Z", "📝 **초안 `2026-11-04-9`** — x"),
    ])
    assert body_links_today(dc, today=NOW.date()) == 1


def test_sweep_stale_discards_expired(monkeypatch):
    monkeypatch.setattr("bot.publish.source_gone", lambda url: False)
    monkeypatch.setattr("bot.publish.save", lambda d: None)
    dc = _FakeDiscord([])
    drafts = [
        dict(draft(id="2026-11-04-1"), status="approved", discord_message_id="m1"),
        dict(draft(id="2026-11-01-2", deadline="2026-11-02 23:59"), status="notified", discord_message_id="m2"),
        dict(draft(id="2026-10-20-3", deadline=None), status="approved", discord_message_id="m3"),
        dict(draft(id="2026-10-20-4", kind="story", deadline=None), status="notified", discord_message_id="m4"),
        dict(draft(id="2026-10-01-5", deadline="2026-10-02 00:00"), status="published", discord_message_id="m5"),
    ]
    kept = sweep_stale(dc, drafts, now=NOW)
    assert [d["id"] for d in kept] == ["2026-11-04-1", "2026-10-20-4", "2026-10-01-5"]
    assert {m for m, _ in dc.reacted} == {"m2", "m3"}
    assert all(e == config.EMOJI_REJECTED_ACK for _, e in dc.reacted)


def test_reply_text_rotates_and_overrides(monkeypatch):
    monkeypatch.delenv("THREADS_REPLY_TEXT", raising=False)
    texts = config.reply_texts()
    assert len(texts) == 5
    assert texts[0] == "매번 반복되는 이력서 기입 한방에 해결하고 싶다면?!\n👉 " + config.PRODUCT_URL
    assert config.reply_text(5) == texts[0] and config.reply_text(6) == texts[1]

    monkeypatch.setenv("THREADS_REPLY_TEXT", "하나\\n{url}|||둘 {url}")
    assert config.reply_texts() == ["하나\n" + config.PRODUCT_URL, "둘 " + config.PRODUCT_URL]


def test_published_count_and_body_link_mark_matches_reply_variant():
    def msg(ts, content):
        return {"id": "x", "author": {"id": "bot"}, "content": content, "timestamp": ts}
    dc = _FakeDiscord([
        msg("2026-11-04T01:00:00Z", f"{PUBLISHED_PREFIX}https://t/1 (링크: 본문+답글 1/5)"),
        msg("2026-11-04T03:00:00Z", f"{PUBLISHED_PREFIX}https://t/2 (링크: 답글 2/5)"),
        msg("2026-11-04T02:00:00Z", "📝 **초안 `2026-11-04-9`** — x"),
    ])
    assert published_count(dc) == 2
    assert body_links_today(dc, today=NOW.date()) == 1
