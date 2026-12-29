"""Reads sales orders from the ERP through its /v2 API, using the WMS service identity.

The WMS never queries the ERP database. When the ERP is unavailable, releases fail with a clear
error rather than guessing order lines.
"""
from urllib.parse import quote

import httpx

from c2o_common.service_token import ServiceToken


class ErpUnavailable(Exception):
    """The ERP could not be reached or refused the WMS identity."""


class ErpClient:
    def __init__(self, base_url: str, token: ServiceToken):
        self._base_url = base_url.rstrip("/")
        self._token = token

    async def sales_order(self, order_id: str) -> dict | None:
        try:
            headers = await self._token.headers()
            async with httpx.AsyncClient(timeout=4.0) as client:
                response = await client.get(f"{self._base_url}/v2/sales-orders/{quote(order_id)}", headers=headers)
        except httpx.HTTPError as exc:
            raise ErpUnavailable("ERP did not respond") from exc
        except Exception as exc:  # token endpoint failure surfaces the same way
            raise ErpUnavailable("ERP identity could not be obtained") from exc
        if response.status_code == 404:
            return None
        if response.status_code in (401, 403):
            raise ErpUnavailable("ERP refused the WMS service identity")
        if response.status_code >= 500:
            raise ErpUnavailable("ERP returned an error")
        response.raise_for_status()
        return response.json()
