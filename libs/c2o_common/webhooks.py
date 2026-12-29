"""Configurable outbound webhooks for one application's domain events.

Each application writes its events to its own outbox in the same transaction as the business change. A dispatcher
inside the application reads that outbox and POSTs each event to the webhook subscriptions that the operator has
created in this application. There are no subscriptions by default, so nothing leaves the application until an
operator configures a destination.

Every delivery is signed with HMAC-SHA256 over the exact request body (header X-LSK-Signature: sha256=<hex>),
retried a bounded number of times, and recorded in a delivery history. Destinations are never inferred and are
never other applications.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Boolean, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base, OutboxEvent

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
RETRY_DELAYS = (0.2, 0.6)
EVENT_TYPE = re.compile(r"^[a-z_]+\.[a-z_]+$")


class WebhookSubscription(Base):
    __tablename__ = "webhook_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(120))
    event_types: Mapped[list[str]] = mapped_column(ARRAY(String(80)))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    subscription_id: Mapped[str] = mapped_column(String(36), ForeignKey("webhook_subscriptions.id"), index=True)
    event_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(Integer)
    response_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def envelope(event: OutboxEvent, source: str) -> dict[str, Any]:
    return {
        "event_id": str(event.event_id),
        "event_type": event.event_type,
        "schema_version": event.schema_version,
        "occurred_at": event.occurred_at.isoformat(),
        "tenant_id": event.tenant_id,
        "correlation_id": event.correlation_id,
        "source": source,
        "payload": event.payload,
    }


async def _deliver(client: httpx.AsyncClient, subscription: WebhookSubscription, body: bytes, event_id: str,
                   event_type: str) -> tuple[str, int, int | None, str | None]:
    headers = {"Content-Type": "application/json", "X-LSK-Event-Id": event_id, "X-LSK-Event-Type": event_type,
               "X-LSK-Signature": sign(subscription.secret, body)}
    attempts, code, error = 0, None, None
    for attempt in range(MAX_ATTEMPTS):
        attempts += 1
        try:
            response = await client.post(subscription.url, content=body, headers=headers, timeout=4.0)
            code = response.status_code
            if 200 <= code < 300:
                return "delivered", attempts, code, None
            error = f"destination returned {code}"
        except httpx.HTTPError as exc:
            error = f"{type(exc).__name__}"
        if attempt < len(RETRY_DELAYS):
            await asyncio.sleep(RETRY_DELAYS[attempt])
    return "failed", attempts, code, error


async def dispatch_once(session_factory: async_sessionmaker[AsyncSession], source: str, client: httpx.AsyncClient, batch: int = 50) -> int:
    """Deliver up to `batch` unpublished events. Returns how many outbox events were processed."""
    async with session_factory() as session, session.begin():
        events = (await session.execute(
            select(OutboxEvent).where(OutboxEvent.published_at.is_(None)).order_by(OutboxEvent.id)
            .limit(batch).with_for_update(skip_locked=True))).scalars().all()
        if not events:
            return 0
        subscriptions = (await session.execute(select(WebhookSubscription).where(WebhookSubscription.active.is_(True)))).scalars().all()
        now = datetime.now(timezone.utc)
        for event in events:
            body = json.dumps(envelope(event, source), sort_keys=True, separators=(",", ":")).encode("utf-8")
            for subscription in subscriptions:
                if subscription.tenant_id != event.tenant_id or event.event_type not in subscription.event_types:
                    continue
                status, attempts, code, error = await _deliver(client, subscription, body, str(event.event_id), event.event_type)
                session.add(WebhookDelivery(tenant_id=event.tenant_id, subscription_id=subscription.id, event_id=str(event.event_id),
                                            event_type=event.event_type, status=status, attempts=attempts, response_code=code,
                                            last_error=error, created_at=now, delivered_at=now if status == "delivered" else None))
            event.published_at = now
            event.attempts += 1
        return len(events)


async def dispatch_loop(session_factory: async_sessionmaker[AsyncSession], source: str, stop: asyncio.Event, interval: float = 2.0) -> None:
    async with httpx.AsyncClient() as client:
        while not stop.is_set():
            try:
                processed = await dispatch_once(session_factory, source, client)
            except Exception:  # keep the dispatcher alive; the failure is logged without payload data
                logger.exception("webhook dispatch cycle failed")
                processed = 0
            if processed == 0:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                except asyncio.TimeoutError:
                    pass


class SubscriptionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=12, max_length=500)
    event_types: list[str] = Field(min_length=1, max_length=20)

    @field_validator("url")
    @classmethod
    def http_only(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("url must be an absolute http or https URL")
        return value

    @field_validator("event_types")
    @classmethod
    def valid_types(cls, values: list[str]) -> list[str]:
        for value in values:
            if not EVENT_TYPE.match(value):
                raise ValueError(f"invalid event type {value!r}")
        return sorted(set(values))


def webhook_router(*, get_session, admin_roles: tuple[str, ...], actor_of, correlation_of=None) -> APIRouter:
    """Routes under /v2/webhooks. The signing secret is returned once, at creation."""
    from c2o_common.security import Principal, require_roles

    router = APIRouter(prefix="/v2/webhooks", tags=["webhooks"])

    @router.post("", status_code=201, summary="Create an outbound webhook subscription (secret is shown once)")
    async def create(payload: SubscriptionIn, session=Depends(get_session),
                     principal: Principal = Depends(require_roles(*admin_roles))) -> dict:
        row = WebhookSubscription(id=str(uuid.uuid4()), tenant_id=principal.tenant_id, url=payload.url,
                                  secret=secrets.token_urlsafe(32), event_types=payload.event_types, active=True,
                                  created_by=actor_of(principal))
        session.add(row)
        await session.commit()
        return {"id": row.id, "url": row.url, "event_types": row.event_types, "active": row.active, "secret": row.secret}

    @router.get("", summary="List subscriptions (secrets are never shown again)")
    async def list_subscriptions(session=Depends(get_session), principal: Principal = Depends(require_roles(*admin_roles))) -> dict:
        rows = (await session.execute(select(WebhookSubscription).where(WebhookSubscription.tenant_id == principal.tenant_id)
                                      .order_by(WebhookSubscription.created_at))).scalars().all()
        return {"items": [{"id": r.id, "url": r.url, "event_types": r.event_types, "active": r.active} for r in rows]}

    @router.post("/{subscription_id}/disable")
    async def disable(subscription_id: str, session=Depends(get_session), principal: Principal = Depends(require_roles(*admin_roles))) -> dict:
        row = (await session.execute(select(WebhookSubscription).where(WebhookSubscription.id == subscription_id,
                                                                        WebhookSubscription.tenant_id == principal.tenant_id))).scalar_one_or_none()
        if row is None:
            raise HTTPException(404, {"code": "subscription_not_found", "message": "Subscription not found"})
        row.active = False
        await session.commit()
        return {"id": row.id, "active": False}

    @router.get("/deliveries", summary="Delivery history, newest first")
    async def deliveries(session=Depends(get_session), principal: Principal = Depends(require_roles(*admin_roles)),
                         status: str | None = Query(default=None, pattern="^(delivered|failed)$"),
                         page: int = Query(default=1, ge=1, le=10_000), page_size: int = Query(default=25, ge=1, le=100)) -> dict:
        conditions = [WebhookDelivery.tenant_id == principal.tenant_id]
        if status:
            conditions.append(WebhookDelivery.status == status)
        total = await session.scalar(select(func.count()).select_from(WebhookDelivery).where(*conditions))
        rows = (await session.execute(select(WebhookDelivery).where(*conditions).order_by(WebhookDelivery.id.desc())
                                      .offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return {"items": [{"id": r.id, "subscription_id": r.subscription_id, "event_id": r.event_id, "event_type": r.event_type,
                           "status": r.status, "attempts": r.attempts, "response_code": r.response_code, "last_error": r.last_error,
                           "created_at": r.created_at, "delivered_at": r.delivered_at} for r in rows],
                "total": int(total or 0), "page": page, "page_size": page_size}

    return router
