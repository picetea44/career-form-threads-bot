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
    po = sub.add_parser("postings", help="채용 공고 등록 자동화 (링커리어 → Discord 승인 → 백엔드 등록)")
    posub = po.add_subparsers(dest="pcmd", required=True)
    pc = posub.add_parser("collect", help="새 공고 후보 수집 → data/postings/candidates.json")
    pc.add_argument("--since-hours", type=float, help="직전 실행 대신 최근 N시간을 본다")
    pv = posub.add_parser("validate", help="data/postings/picks.json 검증")
    pv.add_argument("--show", action="store_true", help="Discord 에 올라갈 카드 본문도 출력")
    posub.add_parser("notify", help="고른 공고를 Discord 승인 카드로 전송")
    pr = posub.add_parser("register", help="Discord 에서 승인된 카드를 백엔드에 등록")
    pr.add_argument("--force", action="store_true", help="등록 시간대(평일 낮) 밖에서도 실행")
    posub.add_parser("recent", help="Discord 의 공고 카드와 상태")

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
    elif args.cmd == "postings":
        from . import postings

        if args.pcmd == "collect":
            postings.collect_candidates(args.since_hours)
        elif args.pcmd == "validate":
            sys.exit(0 if postings.validate_picks(args.show) else 1)
        elif args.pcmd == "notify":
            postings.notify()
        elif args.pcmd == "register":
            postings.register(args.force)
        elif args.pcmd == "recent":
            postings.print_recent()
