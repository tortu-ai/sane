"""Ghost Admin API adapter (fake fulfiller, restored from bbda598^).

Signs a short-lived HS256 JWT from the ``<id>:<secret_hex>`` admin key and
talks to the Admin API over whatever ``httpx.AsyncClient`` it is handed —
tests swap in an ``httpx.MockTransport``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import ClassVar

import httpx
import jwt

from sane_core.connections.models import ConnectionType
from tests.fakes.blog.adapters.base import (
    PlatformAdapter,
    PlatformStats,
    PublishResult,
    SaneContent,
)

GHOST_AUDIENCE = "/admin/"


def _build_ghost_jwt(admin_api_key: str) -> str:
    key_id, key_secret = admin_api_key.split(":", 1)
    now = datetime.now(UTC)
    payload = {
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
        "aud": GHOST_AUDIENCE,
    }
    return jwt.encode(
        payload, bytes.fromhex(key_secret), algorithm="HS256", headers={"kid": key_id}
    )


class GhostAdapter(PlatformAdapter):
    connection_type: ClassVar[ConnectionType] = ConnectionType.PLATFORM_GHOST
    capabilities: ClassVar[list[str]] = ["publish", "stats"]

    def _client(self) -> httpx.AsyncClient:
        return self._http_client or httpx.AsyncClient(timeout=15.0)

    def _headers(self) -> dict[str, str]:
        token = _build_ghost_jwt(self.credentials["admin_api_key"])
        return {"Authorization": f"Ghost {token}", "Accept-Version": "v5"}

    def _url(self, path: str) -> str:
        return f"{self.credentials['admin_api_url'].rstrip('/')}{path}"

    async def publish(self, payload: SaneContent) -> PublishResult:
        owned = self._http_client is None
        client = self._client()
        try:
            body = {
                "posts": [
                    {
                        "title": payload.title,
                        "slug": payload.slug,
                        "html": payload.body_html or payload.body_markdown,
                        "custom_excerpt": payload.summary,
                        "tags": [{"name": t} for t in payload.tags],
                        "status": "published",
                    }
                ]
            }
            try:
                response = await client.post(
                    self._url("/posts/"), json=body, headers=self._headers()
                )
            except httpx.HTTPError as exc:
                return PublishResult(ok=False, detail=f"Ghost network error: {type(exc).__name__}")
            if response.status_code >= 400:
                return PublishResult(
                    ok=False,
                    detail=f"Ghost returned HTTP {response.status_code}: {response.text[:200]}",
                )
            try:
                posts = response.json().get("posts", [])
            except ValueError:
                return PublishResult(ok=False, detail="Ghost response was not valid JSON.")
            if not posts:
                return PublishResult(ok=False, detail="Ghost response missing posts array.")
            post = posts[0]
            return PublishResult(
                ok=True,
                external_id=post.get("id"),
                external_url=post.get("url"),
                detail="Published to Ghost.",
            )
        finally:
            if owned:
                await client.aclose()

    async def get_stats(self) -> PlatformStats:
        owned = self._http_client is None
        client = self._client()
        source = self.connection_type.value
        try:
            try:
                response = await client.get(self._url("/members/?limit=0"), headers=self._headers())
            except httpx.HTTPError as exc:
                return PlatformStats(
                    source=source, detail=f"Ghost network error: {type(exc).__name__}"
                )
            if response.status_code >= 400:
                return PlatformStats(
                    source=source, detail=f"Ghost returned HTTP {response.status_code}"
                )
            try:
                data = response.json()
            except ValueError:
                return PlatformStats(
                    source=source, detail="Ghost stats response was not valid JSON."
                )
            subscribers = data.get("meta", {}).get("pagination", {}).get("total")
            return PlatformStats(
                source=source, subscribers=subscribers, detail="Ghost member count."
            )
        finally:
            if owned:
                await client.aclose()
