"""Threads 장기 토큰 갱신. 로컬에서 실행하고 출력된 토큰을 클라우드 환경 변수에 다시 넣는다.

사용: THREADS_ACCESS_TOKEN=<현재 토큰> python scripts/refresh_token.py
"""
import os
import sys
from datetime import date

import requests

token = os.getenv("THREADS_ACCESS_TOKEN") or (sys.argv[1] if len(sys.argv) > 1 else "")
if not token:
    sys.exit("THREADS_ACCESS_TOKEN 을 환경 변수나 첫 인자로 주세요.")
r = requests.get(
    "https://graph.threads.net/refresh_access_token",
    params={"grant_type": "th_refresh_token", "access_token": token},
    timeout=30,
)
r.raise_for_status()
data = r.json()
print("새 토큰 (환경 변수 THREADS_ACCESS_TOKEN 에 넣으세요):")
print(data["access_token"])
print(f"\n만료까지 {data.get('expires_in', 0) // 86400}일. THREADS_TOKEN_ISSUED_AT={date.today().isoformat()} 로 함께 갱신하세요.")
