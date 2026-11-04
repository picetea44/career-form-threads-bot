"""초안 파일(data/drafts/*.json) 형식, 검증, Discord 알림, Discord 메시지 파싱.

초안 형식:
{
  "id": "2026-10-31-1",
  "created_at": "...",
  "topic": "한 줄 주제",
  "source_url": "주제를 얻은 글 URL",
  "text": "Threads 본문 (링크 제외)",
  "kind": "info | story",
  "deadline": "2026-11-08 23:59",   # 글이 기대는 가장 이른 마감 (KST). 지나면 발행하지 않는다. 없으면 생략
  "include_link": true,              # 제품과 직접 닿는 글만 true. 본문 링크는 하루 BODY_LINK_PER_DAY 건까지
  "status": "pending | notified | approved | published | rejected | error",
  "discord_message_id": null,
  "threads_permalink": null
}

상태의 원본은 Discord 다. 클라우드 루틴은 main 에 push 할 수 없으므로 data/ 파일은 실행 중 임시 저장소일 뿐이고,
어떤 초안이 대기·승인·발행·폐기 상태인지는 Discord 메시지와 리액션(✅ ❌ 🚀 🗑️ ⚠️)으로 판단한다.
그래서 Discord 메시지 본문은 `parse_discord_message` 로 다시 초안으로 복원할 수 있는 형식을 지킨다.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config

BANNED = ["자살", "씨발", "병신", "좆", "ㅅㅂ", "새끼"]  # 브랜드 계정에서 쓰지 않을 표현

_LINK_LINE = f"\n\n👉 {config.PRODUCT_NAME}: {config.PRODUCT_URL}"
_LINK_TAIL_RE = re.compile(r"\n\n👉 " + re.escape(config.PRODUCT_NAME) + r": https?://\S+$")
_MSG_RE = re.compile(
    r"📝 \*\*초안 `(?P<id>[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]+)`\*\* — (?P<topic>[^\n]*)\n"
    r"출처: <(?P<source_url>[^>\n]*)>\n"
    r"(?:종류: (?P<kind>info|story)(?: \| 마감: (?P<deadline>[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}))?\n)?"
    r"```\n(?P<body>.*?)\n```",
    re.DOTALL,
)
KST = timezone(timedelta(hours=9))
DEADLINE_FMT = "%Y-%m-%d %H:%M"
_RELATIVE_DATE_RE = re.compile(r"D-\d|D-day|오늘 마감|내일 마감|이번 주|다음 주|이번 달|다음 달|모레")


def parse_deadline(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), DEADLINE_FMT).replace(tzinfo=KST)
    except ValueError:
        return None


def draft_date(d: dict) -> date | None:
    try:
        return date.fromisoformat(d["id"][:10])
    except (KeyError, ValueError):
        return None


def stale_reason(d: dict, now: datetime | None = None) -> str | None:
    """발행하면 안 되는 이유. 마감이 지났거나, 정보형인데 작성 후 STALE_DAYS 가 지났으면 폐기 대상."""
    now = now or datetime.now(KST)
    dl = parse_deadline(d.get("deadline"))
    if dl and dl < now:
        return f"마감({d['deadline']}) 지남"
    made = draft_date(d)
    # kind 가 없는 옛 형식 메시지도 정보형으로 본다 (각색형만 날짜 제한이 없다)
    if d.get("kind") in ("info", None) and made and (now.date() - made).days > config.STALE_DAYS:
        return f"정보형 초안 작성 후 {config.STALE_DAYS}일 지남"
    return None


def load_all() -> list[dict]:
    drafts = []
    for p in sorted(config.DRAFTS_DIR.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d["_path"] = str(p)
        drafts.append(d)
    return drafts


def save(d: dict) -> None:
    path = Path(d.get("_path") or config.DRAFTS_DIR / f"{d['id']}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in d.items() if not k.startswith("_")}
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def full_text(d: dict, link: bool | None = None) -> str:
    """실제 발행될 본문. link 를 주면 그 값대로, 아니면 초안의 include_link 대로 하단 링크 줄을 붙인다."""
    text = d["text"].rstrip()
    if (d.get("include_link", True) if link is None else link):
        text += _LINK_LINE
    return text


def validate(d: dict, published_texts: list[str]) -> list[str]:
    problems = []
    for key in ("id", "topic", "text"):
        if not d.get(key):
            problems.append(f"{key} 비어 있음")
    text = d.get("text", "")
    if len(full_text(d)) > config.THREADS_MAX_CHARS:
        problems.append(f"링크 포함 {len(full_text(d))}자 > {config.THREADS_MAX_CHARS}자")
    if len(text) < 40:
        problems.append("본문이 너무 짧음 (40자 미만)")
    if "http" in text:
        problems.append("본문에 URL 직접 포함 금지 (include_link 로 처리)")
    if "```" in text:
        problems.append("본문에 ``` 포함 금지 (Discord 메시지 형식이 깨짐)")
    for w in BANNED:
        if w in text:
            problems.append(f"금지 표현: {w}")
    if text.count("#") > 3:
        problems.append("해시태그 3개 초과")
    rel = _RELATIVE_DATE_RE.findall(text)
    if rel:
        problems.append(f"상대 날짜 금지, 절대 날짜로 ({', '.join(dict.fromkeys(rel))}). 발행은 승인 뒤 며칠 지나서일 수 있음")
    if d.get("deadline"):
        dl = parse_deadline(d["deadline"])
        if not dl:
            problems.append("deadline 형식은 YYYY-MM-DD HH:MM (KST)")
        elif dl < datetime.now(KST):
            problems.append(f"deadline {d['deadline']} 이미 지남")
    elif d.get("kind") == "info" and "마감" in text:
        problems.append("마감을 다루는 정보형 초안은 deadline(가장 이른 마감, YYYY-MM-DD HH:MM)을 넣어야 함")
    norm = re.sub(r"\s+", "", text)[:60]
    if any(norm == re.sub(r"\s+", "", t)[:60] for t in published_texts):
        problems.append("이미 발행한 글과 시작이 같음")
    from .images import validate_spec
    from .polish import check_text

    problems += check_text(text)
    if d.get("kind") not in (None, "info", "story"):
        problems.append("kind 는 info 또는 story")
    problems += validate_spec(d.get("image"))
    # 이미지 글자도 같은 문장 규칙
    img = d.get("image") or {}
    img_text = " ".join(str(x) for x in [img.get("title", ""), img.get("sub", ""), *(img.get("items") or []),
                                         *(ln.get("text", "") for ln in (img.get("lines") or []))])
    for pr in check_text(img_text):
        if pr.startswith(("가운뎃점", "이모지", "H ", "A ", "E ", "J ")):
            problems.append(f"이미지 {pr}")
    return problems


# ---------- Discord 메시지 <-> 초안 ----------


def format_for_discord(d: dict) -> str:
    body = full_text(d)
    meta = f"종류: {d.get('kind') or 'info'}"
    if d.get("deadline"):
        meta += f" | 마감: {d['deadline']}"
    return (
        f"📝 **초안 `{d['id']}`** — {d['topic']}\n"
        f"출처: <{d.get('source_url') or '-'}>\n"
        f"{meta}\n"
        f"```\n{body}\n```\n"
        f"{config.EMOJI_APPROVE} 승인 → 다음 발행 시간에 올라감  |  {config.EMOJI_REJECT} 폐기"
    )


def parse_discord_message(content: str) -> dict | None:
    """format_for_discord 가 만든 메시지를 초안 dict 로 복원한다. 형식이 아니면 None."""
    m = _MSG_RE.search(content or "")
    if not m:
        return None
    body = m.group("body")
    # 링크 줄은 URL 이 바뀌어도(스토어 → 랜딩 페이지) 인식해야 한다. 발행 때는 현재 PRODUCT_URL 로 다시 붙인다.
    lm = _LINK_TAIL_RE.search(body)
    include_link = lm is not None
    text = body[: lm.start()] if lm else body
    return {
        "id": m.group("id"),
        "topic": m.group("topic").strip(),
        "source_url": m.group("source_url"),
        "kind": m.group("kind"),
        "deadline": m.group("deadline"),
        "text": text,
        "include_link": include_link,
    }


def _status_from_reactions(dc, message: dict) -> str:
    if dc.bot_reacted(message, config.EMOJI_PUBLISHED):
        return "published"
    if dc.bot_reacted(message, config.EMOJI_REJECTED_ACK):
        return "rejected"
    if dc.bot_reacted(message, config.EMOJI_ERROR):
        return "error"
    if dc.human_reacted(message, config.EMOJI_REJECT):
        return "rejecting"
    if dc.human_reacted(message, config.EMOJI_APPROVE):
        return "approved"
    return "notified"


def recent_from_discord(dc=None, limit: int = 100) -> list[dict]:
    """Discord 채널의 최근 초안 메시지를 초안 dict 목록으로 (최신순). 각 항목에 status, discord_message_id, _message 포함."""
    if dc is None:
        from .discord_api import Discord

        dc = Discord()
    out = []
    for m in dc.my_messages(limit):
        d = parse_discord_message(m.get("content", ""))
        if not d:
            continue
        d["discord_message_id"] = m["id"]
        d["notified_at"] = m.get("timestamp")
        atts = m.get("attachments") or []
        d["image_url"] = atts[0].get("url") if atts else None
        d["status"] = _status_from_reactions(dc, m)
        d["_message"] = m
        out.append(d)
    return out


def _discord_available() -> bool:
    return bool(config.env("DISCORD_BOT_TOKEN") and config.env("DISCORD_CHANNEL_ID"))


def _published_texts() -> list[str]:
    texts: list[str] = []
    if config.PUBLISHED_FILE.exists():
        texts += [p["text"] for p in json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))]
    if _discord_available():
        try:
            texts += [d["text"] for d in recent_from_discord() if d["status"] == "published"]
        except Exception as exc:  # noqa: BLE001 - 검증은 Discord 장애와 무관하게 돌아가야 한다
            print(f"(경고) Discord 발행 이력 조회 실패, 로컬 기록만 사용: {exc}")
    return texts


def validate_all() -> bool:
    ok = True
    published = _published_texts()
    for d in load_all():
        if d.get("status") not in (None, "pending"):
            continue
        problems = validate(d, published)
        if problems:
            ok = False
            print(f"✗ {d['id']}: " + "; ".join(problems))
        else:
            img = d.get("image", {}).get("template") if d.get("image") else "이미지 없음"
            print(f"✓ {d['id']} ({len(full_text(d))}자, {img}) {d['topic']}")
    return ok


def notify_pending() -> None:
    """검증된 pending 초안을 Discord 로 보낸다. DRY_RUN 은 Threads 발행에만 적용되므로 여기서는 무시한다."""
    from .discord_api import Discord

    pending = [d for d in load_all() if d.get("status") in (None, "pending")]
    if not pending:
        print("알릴 초안 없음")
        return
    dc = Discord()
    published = _published_texts()
    already = {d["id"] for d in recent_from_discord(dc)}
    for d in pending:
        problems = validate(d, published)
        if problems:
            print(f"건너뜀 {d['id']}: {problems}")
            continue
        if d["id"] in already:
            print(f"건너뜀 {d['id']}: 이미 Discord 에 있음")
            continue
        content = format_for_discord(d)
        if d.get("image"):
            from .images import image_path_for, render

            img = render(d["image"], image_path_for(d["id"]))
            msg = dc.send_file(content, img)
        else:
            msg = dc.send(content)
        dc.react(msg["id"], config.EMOJI_APPROVE)
        dc.react(msg["id"], config.EMOJI_REJECT)
        d["status"] = "notified"
        d["discord_message_id"] = msg["id"]
        d["notified_at"] = datetime.now(timezone.utc).isoformat()
        save(d)
        print(f"Discord 전송: {d['id']} -> message {msg['id']}")


_STATUS_LABEL = {
    "notified": "대기",
    "approved": "승인됨(발행 대기)",
    "rejecting": "폐기 요청",
    "rejected": "폐기",
    "published": "발행됨",
    "error": "오류",
}


def print_recent(limit: int = 100) -> None:
    """Discord 에 올라간 최근 초안과 상태. 초안 루틴이 주제 중복을 피할 때 본다."""
    if not _discord_available():
        print("DISCORD_BOT_TOKEN / DISCORD_CHANNEL_ID 미설정: 최근 초안을 조회할 수 없음")
        return
    items = recent_from_discord(limit=limit)
    if not items:
        print("Discord 에 초안 없음")
        return
    for d in items:
        first = d["text"].strip().splitlines()[0] if d["text"].strip() else ""
        img = "🖼" if d.get("image_url") else "  "
        dl = f" 마감 {d['deadline']}" if d.get("deadline") else ""
        print(f"[{_STATUS_LABEL.get(d['status'], d['status'])}] {img} {d['id']} ({d.get('kind') or '?'}{dl}) {d['topic']} | {first}")


def render_draft(draft_id: str):
    """data/drafts/<id>.json 의 image 스펙을 렌더해 경로를 돌려준다."""
    from .images import image_path_for, render

    for d in load_all():
        if d["id"] == draft_id:
            if not d.get("image"):
                raise SystemExit(f"{draft_id}: image 스펙 없음")
            return render(d["image"], image_path_for(draft_id))
    raise SystemExit(f"{draft_id}: data/drafts 에 없음")


def print_status() -> None:
    counts: dict[str, int] = {}
    for d in load_all():
        counts[d.get("status") or "pending"] = counts.get(d.get("status") or "pending", 0) + 1
    print("로컬 초안:", counts or "없음")
    if config.PUBLISHED_FILE.exists():
        items = json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))
        print(f"로컬 발행 기록 {len(items)}건")
        for it in items[-5:]:
            print(f"  {it['published_at'][:10]} {it['permalink']}")
    if _discord_available():
        print("Discord:")
        print_recent()
