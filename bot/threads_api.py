"""Threads Graph API 최소 래퍼. 텍스트 글 + 링크 첨부 발행."""
from __future__ import annotations

import logging
import time

import requests

from . import config

log = logging.getLogger(__name__)
API = "https://graph.threads.com/v1.0"


class Threads:
    def __init__(self, token: str | None = None, user_id: str | None = None):
        self.token = token or config.env("THREADS_ACCESS_TOKEN", required=True)
        self.user_id = user_id or config.env("THREADS_USER_ID", required=True)

    def _req(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        r = requests.request(method, f"{API}{path}", params=params, timeout=30)
        if not r.ok:
            raise RuntimeError(f"Threads {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def me(self) -> dict:
        return self._req("GET", "/me", fields="id,username")

    def publishing_limit(self) -> dict:
        return self._req("GET", f"/{self.user_id}/threads_publishing_limit", fields="quota_usage,config")

    def publish_text(self, text: str, link: str | None = None) -> dict:
        """컨테이너 생성 -> 발행. 반환: {"id": media_id, "permalink": ...}"""
        params = {"media_type": "TEXT", "text": text}
        if link:
            params["link_attachment"] = link
        container = self._req("POST", f"/{self.user_id}/threads", **params)
        cid = container["id"]
        # 텍스트는 보통 즉시 준비되지만, 공식 권장대로 잠시 대기 후 상태 확인
        for _ in range(10):
            status = self._req("GET", f"/{cid}", fields="status,error_message")
            if status.get("status") == "FINISHED":
                break
            if status.get("status") == "ERROR":
                raise RuntimeError(f"컨테이너 오류: {status.get('error_message')}")
            time.sleep(3)
        published = self._req("POST", f"/{self.user_id}/threads_publish", creation_id=cid)
        media_id = published["id"]
        info = self._req("GET", f"/{media_id}", fields="id,permalink")
        return info

    def refresh_token(self) -> dict:
        """장기 토큰 갱신 (발급 24시간 후 ~ 만료 전에만 가능). 새 토큰을 반환한다."""
        r = requests.get(
            "https://graph.threads.com/refresh_access_token",
            params={"grant_type": "th_refresh_token", "access_token": self.token},
            timeout=30,
        )
        r.raise_for_status()
        return r.json()
