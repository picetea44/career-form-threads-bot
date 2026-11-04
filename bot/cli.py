"""python -m bot <command>"""
from __future__ import annotations

import argparse
import logging
import sys

from . import config


def main(argv: list[str] | None = None) -> None:
    config.load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="bot")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="주제 후보 수집")
    c.add_argument("--only", nargs="*", help="특정 소스만")
    c.add_argument("--mode", choices=["daily", "update"], default="daily",
                   help="daily: 아침 초안용 전체 수집, update: 발행 전 갱신(공고·보도자료·급한 뉴스만)")

    sub.add_parser("validate", help="data/drafts 의 초안 검증")
    sub.add_parser("notify", help="검증된 초안을 Discord 에 올림")
    sub.add_parser("publish", help="Discord 에서 승인된 초안을 Threads 에 발행")
    sub.add_parser("check-token", help="Threads 토큰 만료 경고")
    pl = sub.add_parser("polish", help="초안 본문의 문장 규칙 검사 결과를 자세히 출력")
    pl.add_argument("id")
    r = sub.add_parser("render", help="초안의 image 스펙을 data/images/<id>.jpg 로 렌더")
    r.add_argument("id")
    sub.add_parser("recent", help="Discord 에 올라간 최근 초안과 상태 (중복 주제 확인용)")
    sub.add_parser("status", help="초안·발행 현황")

    args = p.parse_args(argv)
    if args.cmd == "collect":
        from .collect import collect, print_summary

        print_summary(collect(args.only, mode=args.mode))
    elif args.cmd == "validate":
        from .drafts import validate_all

        ok = validate_all()
        sys.exit(0 if ok else 1)
    elif args.cmd == "notify":
        from .drafts import notify_pending

        notify_pending()
    elif args.cmd == "publish":
        from .publish import publish_approved

        publish_approved()
    elif args.cmd == "check-token":
        from .publish import check_token

        check_token()
    elif args.cmd == "polish":
        from .drafts import load_all
        from .polish import report

        for d in load_all():
            if d["id"] == args.id:
                print(report(d["text"]))
                break
        else:
            raise SystemExit(f"{args.id}: data/drafts 에 없음")
    elif args.cmd == "render":
        from .drafts import render_draft

        print(render_draft(args.id))
    elif args.cmd == "recent":
        from .drafts import print_recent

        print_recent()
    elif args.cmd == "status":
        from .drafts import print_status

        print_status()
