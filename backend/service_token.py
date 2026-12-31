"""Client-credentials token for the portal's calls to the ERP (ADR 0003).

The portal is a confidential client (lsk-portal-bff) with a read-only service account. It fetches a
token once, reuses it until shortly before expiry, and never logs the secret or the token.
When no credentials are configured the portal sends no bearer token, which keeps the demo working
against the unauthenticated legacy simulators.
"""
import asyncio
import os
import time

import httpx


class ServiceToken:
    def __init__(self, token_url: str | None, client_id: str | None, client_secret: str | None):
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._expires_at = 0.0
        self._lock = asyncio.Lock()

    @classmethod
    def from_env(cls) -> "ServiceToken":
        return cls(
            os.getenv("BFF_TOKEN_URL"),
            os.getenv("BFF_CLIENT_ID"),
            os.getenv("BFF_CLIENT_SECRET"),
        )

    @property
    def configured(self) -> bool:
        return bool(self._token_url and self._client_id and self._client_secret)

    async def headers(self) -> dict[str, str]:
        if not self.configured:
            return {}
        if self._token is None or time.monotonic() >= self._expires_at - 30:
            async with self._lock:
                if self._token is None or time.monotonic() >= self._expires_at - 30:
                    await self._fetch()
        return {"Authorization": f"Bearer {self._token}"}

    async def _fetch(self) -> None:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
            )
        response.raise_for_status()
        body = response.json()
        self._token = body["access_token"]
        self._expires_at = time.monotonic() + float(body.get("expires_in", 60))
