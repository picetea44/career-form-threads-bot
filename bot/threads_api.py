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

    def _publish_container(self, params: dict, tries: int) -> dict:
        container = self._req("POST", f"/{self.user_id}/threads", **params)
        cid = container["id"]
        for _ in range(tries):
            status = self._req("GET", f"/{cid}", fields="status,error_message")
            if status.get("status") == "FINISHED":
                break
            if status.get("status") == "ERROR":
                raise RuntimeError(f"컨테이너 오류: {status.get('error_message')}")
            time.sleep(3)
        published = self._req("POST", f"/{self.user_id}/threads_publish", creation_id=cid)
        return self._req("GET", f"/{published['id']}", fields="id,permalink")

    def publish_text(self, text: str, link: str | None = None) -> dict:
        """텍스트 글. link 는 link_attachment 로 미리보기 카드가 붙는다. 반환: {"id", "permalink"}"""
        params = {"media_type": "TEXT", "text": text}
        if link:
            params["link_attachment"] = link
        return self._publish_container(params, tries=10)

    def publish_image(self, text: str, image_url: str) -> dict:
        """이미지 1장 + 텍스트. image_url 은 Threads 서버가 받아갈 수 있는 공개 URL (JPEG/PNG, 8MB 이하).
        이미지 글에는 link_attachment 를 못 쓰므로 링크는 text 안에 있어야 한다."""
        params = {"media_type": "IMAGE", "image_url": image_url, "text": text}
        return self._publish_container(params, tries=30)

    def publish_reply(self, text: str, reply_to_id: str) -> dict:
        """내 글에 다는 텍스트 답글. 앱 권한 threads_manage_replies 가 필요하다."""
        params = {"media_type": "TEXT", "text": text, "reply_to_id": reply_to_id}
        return self._publish_container(params, tries=10)

    def refresh_token(self) -> dict:
        """장기 토큰 갱신 (발급 24시간 후 ~ 만료 전에만 가능). 새 토큰을 반환한다."""
        r = requests.get(
            "https://graph.threads.com/refresh_access_token",
            params={"grant_type": "th_refresh_token", "access_token": self.token},
            timeout=30,
        )
        r.raise_for_status()
        return r.json()
