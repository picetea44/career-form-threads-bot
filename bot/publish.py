"""Discord 에서 ✅ 받은 초안을 하나 골라 Threads 에 발행한다.

초안의 원본은 Discord 메시지다 (drafts.recent_from_discord). 로컬 data/ 는 기록용으로만 쓴다.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

from . import config
from .discord_api import Discord
from .drafts import full_text, recent_from_discord, save

log = logging.getLogger(__name__)


def _record_published(d: dict, info: dict) -> None:
    items = []
    if config.PUBLISHED_FILE.exists():
        items = json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))
    items.append(
        {
            "id": d["id"],
            "topic": d["topic"],
            "text": d["text"],
            "media_id": info.get("id"),
            "permalink": info.get("permalink"),
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    config.PUBLISHED_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.PUBLISHED_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def publish_approved(max_posts: int = 1) -> None:
    dc = Discord()
    drafts = recent_from_discord(dc)
    if not drafts:
        print("Discord 에 초안 없음")
        return

    rejected = [d for d in drafts if d["status"] == "rejecting"]
    approved = [d for d in drafts if d["status"] == "approved"]
    waiting = [d for d in drafts if d["status"] == "notified"]

    for d in rejected:
        dc.react(d["discord_message_id"], config.EMOJI_REJECTED_ACK)
        d["status"] = "rejected"
        save(d)
        print(f"폐기: {d['id']}")

    if not approved:
        print(f"승인된 초안 없음 (대기 {len(waiting)}개)")
        return

    approved.sort(key=lambda d: d["id"])  # 오래된 초안부터
    published = 0
    for d in approved[:max_posts]:
        mid = d["discord_message_id"]
        text = full_text(d)
        link = config.PRODUCT_URL if d.get("include_link", True) else None
        if config.dry_run():
            print(f"[DRY_RUN] 발행 생략: {d['id']} (이미지 {'있음' if d.get('image_url') else '없음'})\n{text}")
            continue
        try:
            if d.get("image_url"):
                info = Threads().publish_image(text, d["image_url"])
            else:
                info = Threads().publish_text(text, link=link)
        except Exception as exc:  # noqa: BLE001
            d["status"] = "error"
            d["error"] = str(exc)
            save(d)
            dc.react(mid, config.EMOJI_ERROR)
            dc.reply(mid, f"발행 실패: {exc}")
            print(f"실패: {d['id']}: {exc}")
            continue
        d["status"] = "published"
        d["threads_permalink"] = info.get("permalink")
        d["published_at"] = datetime.now(timezone.utc).isoformat()
        save(d)
        _record_published(d, info)
        dc.react(mid, config.EMOJI_PUBLISHED)
        dc.reply(mid, f"발행 완료 {info.get('permalink')}")
        print(f"발행: {d['id']} -> {info.get('permalink')}")
        published += 1
    print(f"이번 실행 발행 {published}건, 남은 승인 {max(0, len(approved) - published)}건, 대기 {len(waiting)}건")


def check_token() -> None:
    issued = config.env("THREADS_TOKEN_ISSUED_AT")
    if not issued:
        print("THREADS_TOKEN_ISSUED_AT 미설정: 만료 경고를 건너뜀")
        return
    age = (date.today() - date.fromisoformat(issued)).days
    msg = f"Threads 토큰 발급 후 {age}일 경과 (60일 만료)."
    print(msg)
    if age >= config.TOKEN_WARN_AFTER_DAYS:
        Discord().send(f"⚠️ {msg} `scripts/refresh_token.py` 로 갱신하고 환경 변수를 교체하세요.")


from .threads_api import Threads  # noqa: E402 - 순환 참조 방지용 지연 import
