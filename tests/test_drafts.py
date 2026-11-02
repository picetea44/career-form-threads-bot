from bot import config
from bot.drafts import full_text, validate


def base(**kw):
    d = {
        "id": "2026-01-01-1",
        "topic": "t",
        "text": "자소서 열 개째 쓰는데 회사 이름만 바꾸고 있다면\n그건 네 잘못이 아니라 양식 문제야.\n같은 걸 열 번 치게 만드는 사이트가 이상한 거지.",
        "include_link": True,
    }
    d.update(kw)
    return d


def test_ok():
    assert validate(base(), []) == []


def test_link_appended():
    assert config.PRODUCT_URL in full_text(base())
    assert config.PRODUCT_URL not in full_text(base(include_link=False))


def test_too_long():
    assert any("자 >" in p for p in validate(base(text="가" * 450), []))


def test_url_in_body():
    assert any("URL" in p for p in validate(base(text=base()["text"] + " https://x.com"), []))


def test_duplicate_start():
    assert any("이미 발행" in p for p in validate(base(), [base()["text"]]))


def test_banned():
    assert any("금지" in p for p in validate(base(text=base()["text"] + " 씨발"), []))


def test_discord_roundtrip():
    from bot.drafts import format_for_discord, parse_discord_message

    d = base(source_url="https://example.com/a?b=1")
    back = parse_discord_message(format_for_discord(d))
    assert back["id"] == d["id"]
    assert back["topic"] == d["topic"]
    assert back["source_url"] == d["source_url"]
    assert back["text"] == d["text"]
    assert back["include_link"] is True


def test_discord_roundtrip_without_link():
    from bot.drafts import format_for_discord, parse_discord_message

    back = parse_discord_message(format_for_discord(base(include_link=False)))
    assert back["include_link"] is False
    assert back["text"] == base()["text"]


def test_parse_ignores_other_messages():
    from bot.drafts import parse_discord_message

    assert parse_discord_message("발행 완료 https://threads.com/x") is None
    assert parse_discord_message("") is None


class _FakeDiscord:
    """recent_from_discord 용 가짜 클라이언트. reactions 요약만으로 상태를 흉내낸다."""

    def __init__(self, messages):
        self._messages = messages

    def me(self):
        return {"id": "bot"}

    def my_messages(self, limit=100):
        return [m for m in self._messages if m["author"]["id"] == "bot"]

    @staticmethod
    def bot_reacted(message, emoji):
        return any(r["emoji"]["name"] == emoji and r.get("me") for r in message.get("reactions", []))

    def human_reacted(self, message, emoji):
        return any(r["emoji"]["name"] == emoji and r["count"] > 1 for r in message.get("reactions", []))


def _msg(mid, d, reactions):
    from bot.drafts import format_for_discord

    return {
        "id": mid,
        "author": {"id": "bot"},
        "content": format_for_discord(d),
        "reactions": [{"emoji": {"name": e}, "count": c, "me": me} for e, c, me in reactions],
    }


def test_recent_from_discord_status():
    from bot.drafts import recent_from_discord

    pre = [("✅", 1, True), ("❌", 1, True)]  # 봇이 미리 눌러둔 것
    msgs = [
        _msg("1", base(id="2026-01-01-1"), pre),
        _msg("2", base(id="2026-01-01-2"), [("✅", 2, True), ("❌", 1, True)]),
        _msg("3", base(id="2026-01-01-3"), [("✅", 1, True), ("❌", 2, True)]),
        _msg("4", base(id="2026-01-01-4"), pre + [("🚀", 1, True)]),
        _msg("5", base(id="2026-01-01-5"), pre + [("🗑️", 1, True)]),
        {"id": "6", "author": {"id": "human"}, "content": "잡담", "reactions": []},
        {"id": "7", "author": {"id": "bot"}, "content": "발행 완료 https://t/x", "reactions": []},
    ]
    got = {d["id"]: d["status"] for d in recent_from_discord(_FakeDiscord(msgs))}
    assert got == {
        "2026-01-01-1": "notified",
        "2026-01-01-2": "approved",
        "2026-01-01-3": "rejecting",
        "2026-01-01-4": "published",
        "2026-01-01-5": "rejected",
    }


def test_parse_old_store_link_line():
    """예전 메시지(크롬 웹스토어 링크)도 링크 줄로 인식해 본문에서 떼어낸다."""
    from bot.drafts import parse_discord_message

    old = (
        "📝 **초안 `2026-11-01-9`** — 주제\n출처: <https://x>\n```\n본문 첫 줄\n둘째 줄"
        "\n\n👉 CareerForm: https://chromewebstore.google.com/detail/career-form/abc?hl=ko&utm_source=threads\n```"
    )
    d = parse_discord_message(old)
    assert d["include_link"] is True
    assert d["text"] == "본문 첫 줄\n둘째 줄"
