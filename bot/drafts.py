"""초안 파일(data/drafts/*.json) 형식, 검증, Discord 알림.

초안 형식:
{
  "id": "2026-10-31-1",
  "created_at": "...",
  "topic": "한 줄 주제",
  "source_url": "주제를 얻은 글 URL",
  "text": "Threads 본문 (링크 제외)",
  "include_link": true,
  "status": "pending | notified | approved | published | rejected | error",
  "discord_message_id": null,
  "threads_permalink": null
}
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import config

BANNED = ["자살", "씨발", "병신", "좆", "ㅅㅂ", "새끼"]  # 브랜드 계정에서 쓰지 않을 표현


def load_all() -> list[dict]:
    drafts = []
    for p in sorted(config.DRAFTS_DIR.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d["_path"] = str(p)
        drafts.append(d)
    return drafts


def save(d: dict) -> None:
    path = Path(d.get("_path") or config.DRAFTS_DIR / f"{d['id']}.json")
    clean = {k: v for k, v in d.items() if not k.startswith("_")}
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def full_text(d: dict) -> str:
    """실제 발행될 본문. 링크는 link_attachment 로 붙이므로 본문에는 짧은 안내만 넣는다."""
    text = d["text"].rstrip()
    if d.get("include_link", True):
        text += f"\n\n👉 {config.PRODUCT_NAME}: {config.PRODUCT_URL}"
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
    for w in BANNED:
        if w in text:
            problems.append(f"금지 표현: {w}")
    if text.count("#") > 3:
        problems.append("해시태그 3개 초과")
    norm = re.sub(r"\s+", "", text)[:60]
    if any(norm == re.sub(r"\s+", "", t)[:60] for t in published_texts):
        problems.append("이미 발행한 글과 시작이 같음")
    return problems


def _published_texts() -> list[str]:
    if config.PUBLISHED_FILE.exists():
        return [p["text"] for p in json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))]
    return []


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
            print(f"✓ {d['id']} ({len(full_text(d))}자) {d['topic']}")
    return ok


def format_for_discord(d: dict) -> str:
    body = full_text(d)
    return (
        f"📝 **초안 `{d['id']}`** — {d['topic']}\n"
        f"출처: <{d.get('source_url', '-')}>\n"
        f"```\n{body}\n```\n"
        f"{config.EMOJI_APPROVE} 승인 → 다음 발행 시간에 올라감  |  {config.EMOJI_REJECT} 폐기"
    )


def notify_pending() -> None:
    from .discord_api import Discord

    published = _published_texts()
    pending = [d for d in load_all() if d.get("status") in (None, "pending")]
    if not pending:
        print("알릴 초안 없음")
        return
    dc = Discord()
    for d in pending:
        problems = validate(d, published)
        if problems:
            print(f"건너뜀 {d['id']}: {problems}")
            continue
        if config.dry_run():
            print(f"[DRY_RUN] Discord 전송 생략: {d['id']}")
            continue
        msg = dc.send(format_for_discord(d))
        dc.react(msg["id"], config.EMOJI_APPROVE)
        dc.react(msg["id"], config.EMOJI_REJECT)
        d["status"] = "notified"
        d["discord_message_id"] = msg["id"]
        d["notified_at"] = datetime.now(timezone.utc).isoformat()
        save(d)
        print(f"Discord 전송: {d['id']} -> message {msg['id']}")


def print_status() -> None:
    counts: dict[str, int] = {}
    for d in load_all():
        counts[d.get("status") or "pending"] = counts.get(d.get("status") or "pending", 0) + 1
    print(counts or "초안 없음")
    if config.PUBLISHED_FILE.exists():
        items = json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))
        print(f"발행 {len(items)}건")
        for it in items[-5:]:
            print(f"  {it['published_at'][:10]} {it['permalink']}")
