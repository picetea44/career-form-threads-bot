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
