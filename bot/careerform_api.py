"""CareerForm 백엔드의 공고 알림 API 최소 래퍼.

관리 API(`/api/v1/notifications/admin/**`)는 품질 관리 공용 비밀번호로 보호된다 (`Authorization: Basic quality:<비밀번호>`).
주소와 비밀번호는 환경 변수 CAREERFORM_API_BASE, CAREERFORM_ADMIN_PASSWORD 로만 받고 어디에도 출력하지 않는다.
Origin 헤더를 붙이면 서버가 다른 출처로 보고 403 을 주므로 붙이지 않는다.
"""
from __future__ import annotations

from urllib.parse import urlparse

import requests

from . import config

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class CareerForm:
    def __init__(self, base: str | None = None, password: str | None = None):
        self.base = (base or config.env("CAREERFORM_API_BASE", required=True)).rstrip("/")
        u = urlparse(self.base)
        if u.scheme != "https" and u.hostname not in LOCAL_HOSTS:
            raise SystemExit("CAREERFORM_API_BASE 는 https 여야 합니다 (비밀번호가 평문으로 나가지 않게).")
        self._password = password if password is not None else config.env("CAREERFORM_ADMIN_PASSWORD")
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": "career-form-threads-bot/1.0", "Accept": "application/json"})

    def _auth(self) -> tuple[str, str]:
        if not self._password:
            raise SystemExit("환경 변수 CAREERFORM_ADMIN_PASSWORD 가 비어 있습니다.")
        return ("quality", self._password)

    def categories(self) -> dict:
        """직무 분류 (인증 없음). {"version", "categories":[{"code","label","roles":[{"code","label"}]}]}"""
        r = self.s.get(f"{self.base}/api/v1/notifications/job-categories", timeout=20)
        r.raise_for_status()
        return r.json()

    def postings(self) -> list[dict]:
        """등록된 공고 전체 (최근 등록 순)."""
        r = self.s.get(f"{self.base}/api/v1/notifications/admin/postings", auth=self._auth(), timeout=30)
        if not r.ok:
            raise RuntimeError(f"공고 목록 조회 실패: HTTP {r.status_code} {r.text[:200]}")
        return r.json().get("postings", [])

    def register(self, payload: dict) -> tuple[int, dict]:
        """공고 등록. (HTTP 상태, 응답 본문) 을 돌려준다. 201 등록, 409 같은 링크가 이미 있음, 400 입력 오류."""
        r = self.s.post(f"{self.base}/api/v1/notifications/admin/postings", json=payload, auth=self._auth(), timeout=30)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text[:200]}
        return r.status_code, body if isinstance(body, dict) else {"raw": body}
