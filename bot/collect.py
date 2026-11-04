"""모든 소스에서 주제 후보를 모아 data/candidates/<date>.json 에 저장한다.

소스 하나가 실패해도 나머지는 계속 진행한다. 이미 본 URL(data/seen.json)은 제외한다.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone, timedelta

from . import config
from .sources import DAILY_SOURCES, SOURCES, UPDATE_SOURCES, Item

log = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))


def _load_seen() -> set[str]:
    if config.SEEN_FILE.exists():
        return set(json.loads(config.SEEN_FILE.read_text(encoding="utf-8")))
    return set()


def _save_seen(seen: set[str]) -> None:
    # 너무 커지지 않게 최근 3000개만 유지
    config.SEEN_FILE.write_text(json.dumps(sorted(seen)[-3000:], ensure_ascii=False, indent=0), encoding="utf-8")


def collect(only: list[str] | None = None, mode: str = "daily") -> dict:
    """mode: daily(아침 초안용 전체 수집) | update(발행 전 갱신: 공고·보도자료·급한 뉴스만)."""
    seen = _load_seen()
    names = only or (UPDATE_SOURCES if mode == "update" else DAILY_SOURCES)
    results: dict[str, list[Item]] = {}
    errors: dict[str, str] = {}
    got: set[str] = set()
    for name in names:
        fetch = SOURCES[name]
        try:
            items = [it for it in fetch() if it.url and it.url not in seen and it.url not in got]
            got.update(it.url for it in items)
            results[name] = items
            log.info("%s: %d개", name, len(items))
        except Exception as exc:  # noqa: BLE001 - 소스 하나 실패해도 계속
            errors[name] = f"{type(exc).__name__}: {exc}"
            log.warning("%s 실패: %s", name, errors[name])

    flat = [it.to_dict() for items in results.values() for it in items]
    for it in flat:
        seen.add(it["url"])
    _save_seen(seen)

    today = datetime.now(KST).strftime("%Y-%m-%d")
    out = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "date": today,
        "mode": mode,
        "errors": errors,
        "items": flat,
    }
    config.CANDIDATES_DIR.mkdir(parents=True, exist_ok=True)
    path = config.CANDIDATES_DIR / (f"{today}.json" if mode == "daily" else f"{today}-update.json")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    out["path"] = str(path)
    return out


def print_summary(out: dict) -> None:
    print(f"후보 {len(out['items'])}개 -> {out['path']}")
    if out["errors"]:
        print("실패한 소스:")
        for name, err in out["errors"].items():
            print(f"  - {name}: {err}")
    by_source: dict[str, int] = {}
    for it in out["items"]:
        by_source[it["source"]] = by_source.get(it["source"], 0) + 1
    for name, n in by_source.items():
        print(f"  {name}: {n}")
    print()
    for it in out["items"]:
        print(f"[{it['source']}] ({it['score']}) {it['title']}\n    {it['url']}")
