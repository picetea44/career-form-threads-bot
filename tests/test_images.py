from bot.images import TEMPLATES, render, validate_spec


def test_validate_spec():
    assert validate_spec(None) == []
    assert validate_spec({"template": "nope"})
    assert validate_spec({"template": "quote"})  # title 없음
    assert validate_spec({"template": "quote", "title": "x" * 71})
    assert validate_spec({"template": "list", "title": "t", "items": ["a"]})
    assert validate_spec({"template": "chat", "lines": [{"side": "up", "text": "a"}, {"side": "left", "text": "b"}]})
    assert validate_spec({"template": "screenshot", "file": "assets/screenshots/없음.png"})
    assert validate_spec({"template": "screenshot", "file": "assets/screenshots/sidepanel.png"}) == []


def test_render_all_templates(tmp_path):
    specs = {
        "quote": {"template": "quote", "title": "자소서 23개, 서류 통과 2개", "sub": "뽑는 쪽은 그 문단 안 읽는다"},
        "list": {"template": "list", "title": "1년 차에 안 것", "items": ["하나", "둘", "셋"]},
        "chat": {"template": "chat", "lines": [{"side": "left", "text": "요즘 애들은 끈기가 없어"}, {"side": "right", "text": "네..."}]},
        "screenshot": {"template": "screenshot", "file": "assets/screenshots/popup.png", "title": "제목"},
    }
    assert set(specs) == set(TEMPLATES)
    for name, spec in specs.items():
        out = render(spec, tmp_path / f"{name}.jpg")
        assert out.exists() and out.stat().st_size > 10_000
        from PIL import Image

        assert Image.open(out).size == (1080, 1350)
