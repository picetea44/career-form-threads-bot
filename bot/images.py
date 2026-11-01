"""초안에 붙일 이미지를 Pillow 로 렌더한다.

초안 JSON 의 `image` 필드가 스펙이다. 템플릿:
  {"template": "quote", "title": "훅 한 줄 (최대 60자)", "sub": "작은 보조 문장 (선택)"}
  {"template": "list",  "title": "제목", "items": ["항목1", "항목2", "항목3"]}
  {"template": "chat",  "lines": [{"side": "left", "text": "..."}, {"side": "right", "text": "..."}], "caption": "선택"}
  {"template": "screenshot", "file": "assets/screenshots/sidepanel.png", "title": "위에 얹을 한 줄 (선택)"}

결과는 1080x1350 (4:5) JPEG. Threads 가 받는 비율(4:5 ~ 1.91:1) 안이다.
chat 템플릿은 실제 메신저 캡처를 흉내내지 않는다. 하단에 '대화 재구성' 표기가 항상 들어간다.
"""
from __future__ import annotations

from pathlib import Path

from . import config

W, H = 1080, 1350
PAD = 84

NAVY = (17, 31, 74)
BLUE = (29, 78, 216)
LIGHT = (245, 247, 251)
WHITE = (255, 255, 255)
GRAY = (120, 128, 148)
BUBBLE_L = (235, 238, 245)
BUBBLE_R = (29, 78, 216)

FONT_BOLD = config.ROOT / "assets" / "fonts" / "Pretendard-Bold.otf"
FONT_REG = config.ROOT / "assets" / "fonts" / "Pretendard-Regular.otf"
TEMPLATES = ("quote", "list", "chat", "screenshot")
HANDLE = "@woowa8th"


def _font(bold: bool, size: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(FONT_BOLD if bold else FONT_REG), size)


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    """한국어는 띄어쓰기 단위로 먼저 접고, 한 단어가 너무 길면 글자 단위로 자른다. 명시적 줄바꿈은 유지."""
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = (cur + " " + w).strip()
            if draw.textlength(cand, font=font) <= max_width:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            while draw.textlength(w, font=font) > max_width:
                # 글자 단위 분할
                cut = len(w)
                while cut > 1 and draw.textlength(w[:cut], font=font) > max_width:
                    cut -= 1
                lines.append(w[:cut])
                w = w[cut:]
            cur = w
        lines.append(cur)
    return lines


def _fit_font(draw, text: str, max_width: int, max_height: int, start: int, floor: int, bold: bool = True):
    """박스 안에 들어갈 때까지 글자 크기를 줄인다."""
    size = start
    while size > floor:
        font = _font(bold, size)
        lines = _wrap(draw, text, font, max_width)
        line_h = int(size * 1.35)
        if len(lines) * line_h <= max_height:
            return font, lines, line_h
        size -= 4
    font = _font(bold, floor)
    return font, _wrap(draw, text, font, max_width), int(floor * 1.35)


def _footer(draw, color, bg_dark: bool) -> None:
    f = _font(True, 30)
    draw.text((PAD, H - PAD - 36), config.PRODUCT_NAME, font=f, fill=color)
    f2 = _font(False, 28)
    tw = draw.textlength(HANDLE, font=f2)
    draw.text((W - PAD - tw, H - PAD - 34), HANDLE, font=f2, fill=GRAY if not bg_dark else (170, 180, 205))


def _rounded(draw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def render_quote(spec: dict):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    # 왼쪽 세로 포인트 바
    d.rectangle((PAD, PAD, PAD + 14, PAD + 120), fill=BLUE)
    title = spec.get("title", "").strip()
    sub = (spec.get("sub") or "").strip()
    box_h = H - PAD * 2 - 260 - (140 if sub else 0)
    font, lines, lh = _fit_font(d, title, W - PAD * 2, box_h, 88, 48)
    y = PAD + 180
    for ln in lines:
        d.text((PAD, y), ln, font=font, fill=WHITE)
        y += lh
    if sub:
        f = _font(False, 38)
        y += 40
        for ln in _wrap(d, sub, f, W - PAD * 2):
            d.text((PAD, y), ln, font=f, fill=(190, 200, 225))
            y += 54
    _footer(d, WHITE, True)
    return im


def render_list(spec: dict):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, H), LIGHT)
    d = ImageDraw.Draw(im)
    title = spec.get("title", "").strip()
    items = [str(x).strip() for x in spec.get("items", []) if str(x).strip()][:5]
    font, lines, lh = _fit_font(d, title, W - PAD * 2, 300, 72, 44)
    y = PAD + 20
    for ln in lines:
        d.text((PAD, y), ln, font=font, fill=NAVY)
        y += lh
    y += 50
    d.rectangle((PAD, y, PAD + 120, y + 8), fill=BLUE)
    y += 60
    avail = H - y - PAD - 90
    per = min(avail // max(1, len(items)), 190)
    # 항목 묶음을 남는 공간의 위쪽 1/3 지점에 둔다 (아래가 텅 비지 않게)
    y += max(0, (avail - per * len(items)) // 3)
    nf = _font(True, 40)
    for i, it in enumerate(items, 1):
        f, ls, ilh = _fit_font(d, it, W - PAD * 2 - 90, per - 30, 44, 30, bold=False)
        d.text((PAD, y), f"{i}", font=nf, fill=BLUE)
        yy = y
        for ln in ls:
            d.text((PAD + 90, yy), ln, font=f, fill=NAVY)
            yy += ilh
        y += per
    _footer(d, NAVY, False)
    return im


def render_chat(spec: dict):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, H), LIGHT)
    d = ImageDraw.Draw(im)
    lines = spec.get("lines", [])[:8]
    f = _font(False, 44)
    lh = 62
    max_w = int(W * 0.72)
    bubbles = []
    for ln in lines:
        text = str(ln.get("text", "")).strip()
        right = ln.get("side") == "right"
        wrapped = _wrap(d, text, f, max_w - 60)
        tw = max(d.textlength(x, font=f) for x in wrapped) if wrapped else 0
        bubbles.append((right, wrapped, int(tw) + 60, len(wrapped) * lh + 40))
    total = sum(b[3] for b in bubbles) + 28 * (len(bubbles) - 1)
    top, bottom = PAD, H - PAD - 200
    y = max(top, top + (bottom - top - total) // 2)
    for right, wrapped, bw, bh in bubbles:
        x0 = W - PAD - bw if right else PAD
        _rounded(d, (x0, y, x0 + bw, y + bh), 30, BUBBLE_R if right else BUBBLE_L)
        yy = y + 20
        for x in wrapped:
            d.text((x0 + 30, yy), x, font=f, fill=WHITE if right else NAVY)
            yy += lh
        y += bh + 28
        if y > bottom:
            break
    cap = (spec.get("caption") or "").strip()
    cf = _font(False, 28)
    note = "대화 재구성 · 실제 캡처 아님"
    d.text((PAD, H - PAD - 110), note, font=cf, fill=GRAY)
    if cap:
        d.text((PAD, H - PAD - 150), cap, font=_font(True, 32), fill=NAVY)
    _footer(d, NAVY, False)
    return im


def render_screenshot(spec: dict):
    from PIL import Image, ImageDraw

    src_path = config.ROOT / spec.get("file", "")
    if not src_path.exists():
        raise FileNotFoundError(f"스크린샷 파일 없음: {spec.get('file')}")
    im = Image.new("RGB", (W, H), LIGHT)
    d = ImageDraw.Draw(im)
    title = (spec.get("title") or "").strip()
    y = PAD
    if title:
        font, lines, lh = _fit_font(d, title, W - PAD * 2, 260, 64, 40)
        for ln in lines:
            d.text((PAD, y), ln, font=font, fill=NAVY)
            y += lh
        y += 40
    src = Image.open(src_path).convert("RGB")
    avail_h = H - y - PAD - 100
    scale = min((W - PAD * 2) / src.width, avail_h / src.height)
    src = src.resize((int(src.width * scale), int(src.height * scale)))
    y += max(0, (avail_h - src.height) // 2)
    # 그림자 + 라운드 프레임 느낌
    x0 = (W - src.width) // 2
    _rounded(d, (x0 - 6, y - 6, x0 + src.width + 6, y + src.height + 6), 24, (205, 212, 230))
    im.paste(src, (x0, y))
    _footer(d, NAVY, False)
    return im


RENDERERS = {
    "quote": render_quote,
    "list": render_list,
    "chat": render_chat,
    "screenshot": render_screenshot,
}


def validate_spec(spec: dict | None) -> list[str]:
    if spec is None:
        return []
    if not isinstance(spec, dict):
        return ["image 는 객체여야 함"]
    t = spec.get("template")
    if t not in TEMPLATES:
        return [f"image.template 은 {TEMPLATES} 중 하나여야 함"]
    p = []
    if t == "quote":
        if not spec.get("title"):
            p.append("image.title 비어 있음")
        elif len(spec["title"]) > 70:
            p.append("image.title 70자 초과")
    elif t == "list":
        if not spec.get("title"):
            p.append("image.title 비어 있음")
        items = spec.get("items") or []
        if not 2 <= len(items) <= 5:
            p.append("image.items 는 2~5개")
    elif t == "chat":
        lines = spec.get("lines") or []
        if not 2 <= len(lines) <= 8:
            p.append("image.lines 는 2~8개")
        if any(ln.get("side") not in ("left", "right") or not ln.get("text") for ln in lines):
            p.append("image.lines 각 항목은 side(left|right)와 text 필요")
    elif t == "screenshot":
        f = spec.get("file", "")
        if not f or not (config.ROOT / f).exists():
            p.append(f"image.file 없음: {f}")
    if not FONT_BOLD.exists():
        p.append("assets/fonts/Pretendard-Bold.otf 없음")
    return p


def render(spec: dict, out: Path) -> Path:
    problems = validate_spec(spec)
    if problems:
        raise ValueError("; ".join(problems))
    im = RENDERERS[spec["template"]](spec)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90, optimize=True)
    return out


def image_path_for(draft_id: str) -> Path:
    return config.DATA_DIR / "images" / f"{draft_id}.jpg"
