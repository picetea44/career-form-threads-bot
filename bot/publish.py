"""Discord 에서 ✅ 받은 초안을 하나 골라 Threads 에 발행한다.

초안의 원본은 Discord 메시지다 (drafts.recent_from_discord). 로컬 data/ 는 기록용으로만 쓴다.

발행 전에 세 가지를 확인한다. 사람은 ✅/❌ 만 누르므로 오래된 글을 걸러내는 일은 여기서 한다.
1. 마감이 지난 초안, 작성 후 STALE_DAYS 가 지난 정보형 초안은 🗑️ 로 폐기한다 (대기 중인 것도 같이).
2. 출처 URL 이 사라졌으면(404/410) 폐기한다.
3. 본문 링크는 하루 BODY_LINK_PER_DAY 건까지만. 링크 답글은 모든 글에 단다 (THREADS_REPLY_LINK, 기본 켜짐).
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

import requests

from . import config
from .discord_api import Discord
from .drafts import KST, full_text, recent_from_discord, save, stale_reason

log = logging.getLogger(__name__)
PUBLISHED_PREFIX = "발행 완료 "
BODY_LINK_MARK = "(링크: 본문"  # "(링크: 본문)" 과 "(링크: 본문+답글 ...)" 둘 다 잡는다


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


def source_gone(url: str | None) -> bool:
    """출처가 내려갔는지. 네트워크 오류나 차단(403 등)은 '모름'으로 보고 False."""
    if not url or not url.startswith("http"):
        return False
    try:
        r = requests.get(url, timeout=15, allow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0 (Macintosh) career-form-threads-bot"})
    except requests.RequestException:
        return False
    return r.status_code in (404, 410)


def body_links_today(dc: Discord, today: date | None = None) -> int:
    """오늘(KST) 본문에 링크를 넣어 발행한 수. 발행 답글의 표식으로 센다."""
    today = today or datetime.now(KST).date()
    n = 0
    for m in dc.my_messages(100):
        content = m.get("content") or ""
        if not content.startswith(PUBLISHED_PREFIX) or BODY_LINK_MARK not in content:
            continue
        ts = m.get("timestamp")
        if ts and datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(KST).date() == today:
            n += 1
    return n


def published_count(dc: Discord) -> int:
    """최근 발행 완료 답글 수. 링크 답글 문구를 돌려 쓰는 기준이다."""
    return sum(1 for m in dc.my_messages(100) if (m.get("content") or "").startswith(PUBLISHED_PREFIX))


def _discard(dc: Discord, d: dict, reason: str) -> None:
    dc.react(d["discord_message_id"], config.EMOJI_REJECTED_ACK)
    dc.reply(d["discord_message_id"], f"폐기: {reason}")
    d["status"] = "rejected"
    d["reject_reason"] = reason
    save(d)
    print(f"폐기: {d['id']} ({reason})")


def sweep_stale(dc: Discord, drafts: list[dict], now: datetime | None = None) -> list[dict]:
    """대기·승인 초안 중 더 이상 올리면 안 되는 것을 폐기하고, 남은 목록을 돌려준다."""
    now = now or datetime.now(KST)
    kept = []
    for d in drafts:
        if d["status"] not in ("notified", "approved"):
            kept.append(d)
            continue
        reason = stale_reason(d, now)
        if not reason and d["status"] == "approved" and source_gone(d.get("source_url")):
            reason = "출처 페이지가 사라짐 (404)"
        if reason:
            _discard(dc, d, reason)
        else:
            kept.append(d)
    return kept


def publish_approved(max_posts: int = 1) -> None:
    dc = Discord()
    drafts = recent_from_discord(dc)
    if not drafts:
        print("Discord 에 초안 없음")
        return

    for d in [d for d in drafts if d["status"] == "rejecting"]:
        dc.react(d["discord_message_id"], config.EMOJI_REJECTED_ACK)
        d["status"] = "rejected"
        save(d)
        print(f"폐기: {d['id']}")

    drafts = sweep_stale(dc, drafts)
    approved = sorted((d for d in drafts if d["status"] == "approved"), key=lambda d: d["id"])  # 오래된 초안부터
    waiting = [d for d in drafts if d["status"] == "notified"]

    if not approved:
        print(f"승인된 초안 없음 (대기 {len(waiting)}개)")
        return

    reply_index = published_count(dc)
    links_today = body_links_today(dc)
    published = 0
    for d in approved[:max_posts]:
        mid = d["discord_message_id"]
        body_link = bool(d.get("include_link", True)) and links_today < config.BODY_LINK_PER_DAY
        text = full_text(d, link=body_link)
        link_how = ("본문+" if body_link else "") + ("답글" if config.reply_link() else "없음")
        if config.dry_run():
            print(f"[DRY_RUN] 발행 생략: {d['id']} (이미지 {'있음' if d.get('image_url') else '없음'}, 링크 {link_how})\n{text}")
            continue
        try:
            if d.get("image_url"):
                info = Threads().publish_image(text, d["image_url"])
            else:
                info = Threads().publish_text(text, link=config.PRODUCT_URL if body_link else None)
        except Exception as exc:  # noqa: BLE001
            d["status"] = "error"
            d["error"] = str(exc)
            save(d)
            dc.react(mid, config.EMOJI_ERROR)
            dc.reply(mid, f"발행 실패: {exc}")
            print(f"실패: {d['id']}: {exc}")
            continue
        if body_link:
            links_today += 1
        if config.reply_link():
            # 모든 글에 링크 답글을 단다 (본문에 링크가 있어도). 문구는 발행 순서대로 돌려 쓴다. 앱 권한 threads_manage_replies 필요.
            n_texts = len(config.reply_texts())
            try:
                Threads().publish_reply(config.reply_text(reply_index), info["id"])
                link_how = ("본문+" if body_link else "") + f"답글 {reply_index % n_texts + 1}/{n_texts}"
            except Exception as exc:  # noqa: BLE001 - 답글 실패는 발행 실패가 아니다
                link_how = ("본문, " if body_link else "") + f"답글 실패: {str(exc)[:120]}"
            reply_index += 1
        d["status"] = "published"
        d["threads_permalink"] = info.get("permalink")
        d["published_at"] = datetime.now(timezone.utc).isoformat()
        save(d)
        _record_published(d, info)
        dc.react(mid, config.EMOJI_PUBLISHED)
        dc.reply(mid, f"{PUBLISHED_PREFIX}{info.get('permalink')} (링크: {link_how})")
        print(f"발행: {d['id']} -> {info.get('permalink')} (링크: {link_how})")
        published += 1
    print(f"이번 실행 발행 {published}건, 남은 승인 {max(0, len(approved) - published)}건, 대기 {len(waiting)}건, 오늘 본문 링크 {links_today}건")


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
