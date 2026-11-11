"""Discord REST API 최소 래퍼. 봇 토큰으로 메시지 전송·조회·리액션을 다룬다."""
from __future__ import annotations

import logging
from urllib.parse import quote

import requests

from . import config

log = logging.getLogger(__name__)
API = "https://discord.com/api/v10"


class Discord:
    def __init__(self, token: str | None = None, channel_id: str | None = None):
        self.token = token or config.env("DISCORD_BOT_TOKEN", required=True)
        self.channel_id = channel_id or config.env("DISCORD_CHANNEL_ID", required=True)
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bot {self.token}", "User-Agent": "career-form-threads-bot/1.0"})
        self._me: dict | None = None

    def _req(self, method: str, path: str, **kw) -> dict | list | None:
        r = self.s.request(method, f"{API}{path}", timeout=20, **kw)
        if r.status_code == 429:
            retry = float(r.json().get("retry_after", 1))
            log.warning("Discord rate limit, %.1fs 대기", retry)
            import time

            time.sleep(retry)
            r = self.s.request(method, f"{API}{path}", timeout=20, **kw)
        if not r.ok:
            raise RuntimeError(f"Discord {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.text else None

    def me(self) -> dict:
        if self._me is None:
            self._me = self._req("GET", "/users/@me")
        return self._me

    def send(self, content: str) -> dict:
        return self._req("POST", f"/channels/{self.channel_id}/messages", json={"content": content})

    def send_file(self, content: str, path, filename: str | None = None) -> dict:
        """이미지 등 파일 1개를 첨부해 보낸다. 응답의 attachments[0].url 이 공개(서명된) URL 이다."""
        import json
        from pathlib import Path

        path = Path(path)
        with path.open("rb") as fh:
            files = {"files[0]": (filename or path.name, fh)}
            data = {"payload_json": json.dumps({"content": content, "attachments": [{"id": 0, "filename": filename or path.name}]})}
            return self._req("POST", f"/channels/{self.channel_id}/messages", data=data, files=files)

    def reply(self, message_id: str, content: str) -> dict:
        return self._req(
            "POST",
            f"/channels/{self.channel_id}/messages",
            json={"content": content, "message_reference": {"message_id": message_id}},
        )

    def messages(self, limit: int = 100, before: str | None = None) -> list[dict]:
        params = {"limit": limit}
        if before:
            params["before"] = before
        return self._req("GET", f"/channels/{self.channel_id}/messages", params=params)

    def history(self, max_messages: int = 400) -> list[dict]:
        """채널의 최근 메시지를 max_messages 개까지 (최신순). 한 번에 100개씩 이어서 읽는다."""
        out: list[dict] = []
        before = None
        while len(out) < max_messages:
            page = self.messages(min(100, max_messages - len(out)), before=before)
            if not page:
                break
            out += page
            before = page[-1]["id"]
            if len(page) < 100:
                break
        return out

    def react(self, message_id: str, emoji: str) -> None:
        self._req("PUT", f"/channels/{self.channel_id}/messages/{message_id}/reactions/{quote(emoji)}/@me")

    def reactors(self, message_id: str, emoji: str) -> list[dict]:
        return self._req("GET", f"/channels/{self.channel_id}/messages/{message_id}/reactions/{quote(emoji)}", params={"limit": 100})

    def my_messages(self, limit: int = 100) -> list[dict]:
        """이 봇이 보낸 메시지만 (최신순)."""
        me = self.me()["id"]
        return [m for m in self.messages(limit) if m.get("author", {}).get("id") == me]

    @staticmethod
    def bot_reacted(message: dict, emoji: str) -> bool:
        """이 봇이 emoji 를 눌렀는지 (reactions 요약의 me 플래그)."""
        return any(r["emoji"]["name"] == emoji and r.get("me") for r in message.get("reactions", []))

    def human_reacted(self, message: dict, emoji: str) -> bool:
        """봇이 아닌 사람이 emoji 를 눌렀는지. 메시지의 reactions 요약으로 먼저 거른다."""
        summary = {r["emoji"]["name"]: r["count"] for r in message.get("reactions", [])}
        if summary.get(emoji, 0) == 0:
            return False
        return any(not u.get("bot") for u in self.reactors(message["id"], emoji))
