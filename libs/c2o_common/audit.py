"""Application audit trail and per-caller rate limiting.

Every successful state-changing request (POST, PUT, PATCH, DELETE) is recorded with the authenticated actor, method,
path, status code and correlation ID. Request bodies are not stored, so audit rows never hold secrets or personal data
beyond the identifiers already in the path. Failed or unauthenticated requests write no row; they are logged by the
authentication layer instead.

Rate limiting is a fixed one-minute window per caller (the bearer token, or the client address when there is none).
It is in-process, so it bounds one instance. A shared limiter belongs to the platform layer, outside this repository.
"""
import os
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import BigInteger, DateTime, Integer, String, func, select
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base
from c2o_common.security import SAFE_METHODS, TOKEN_PREFIX, JwtVerifier, Principal, TokenError, require_roles

MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_RATE_LIMIT = 1200


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    actor: Mapped[str] = mapped_column(String(160))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(300))
    status: Mapped[int] = mapped_column(Integer)
    correlation_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


async def _principal(request: Request) -> Principal | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    if token.startswith(TOKEN_PREFIX):
        from c2o_common.credentials import authenticate

        async with request.app.state.session_factory() as session, session.begin():
            return await authenticate(session, token)
    try:
        return request.app.state.verifier.verify(token)
    except TokenError:
        return None


def install_request_controls(app: FastAPI, *, rate_limit_per_minute: int | None = None) -> None:
    limit = rate_limit_per_minute or int(os.environ.get("RATE_LIMIT_PER_MINUTE", DEFAULT_RATE_LIMIT))
    windows: dict[str, tuple[float, int]] = {}

    @app.middleware("http")
    async def controls(request: Request, call_next):
        if request.url.path in ("/healthz", "/readyz", "/metrics"):
            return await call_next(request)
        caller = request.headers.get("authorization") or (request.client.host if request.client else "unknown")
        now = time.monotonic()
        started, count = windows.get(caller, (now, 0))
        if now - started >= 60:
            started, count = now, 0
        count += 1
        windows[caller] = (started, count)
        if count > limit:
            return JSONResponse(
                status_code=429,
                content={"detail": {"code": "rate_limited", "message": "Too many requests. Try again in a minute."}},
                headers={"Retry-After": str(max(1, int(60 - (now - started))))},
            )
        response = await call_next(request)
        if request.method in MUTATING and 200 <= response.status_code < 300:
            await _record(request, response.status_code)
        return response


async def _record(request: Request, status: int) -> None:
    principal = await _principal(request)
    if principal is None:
        return
    async with request.app.state.session_factory() as session, session.begin():
        session.add(AuditEvent(
            tenant_id=principal.tenant_id, actor=(principal.username or principal.subject)[:160], method=request.method,
            path=request.url.path[:300], status=status, correlation_id=request.headers.get("x-correlation-id"),
            created_at=datetime.now().astimezone(),
        ))


def audit_router(*, get_session, roles: tuple[str, ...]) -> APIRouter:
    router = APIRouter(prefix="/v2/audit-events", tags=["audit"])

    @router.get("", summary="Audit trail of successful state changes in this application")
    async def list_events(
        session=Depends(get_session),
        principal: Principal = Depends(require_roles(*roles)),
        actor: str | None = Query(default=None, max_length=160),
        path_contains: str | None = Query(default=None, max_length=120),
        page: int = Query(default=1, ge=1, le=10_000),
        page_size: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        conditions = [AuditEvent.tenant_id == principal.tenant_id]
        if actor:
            conditions.append(AuditEvent.actor == actor)
        if path_contains:
            conditions.append(AuditEvent.path.contains(path_contains))
        total = await session.scalar(select(func.count()).select_from(AuditEvent).where(*conditions))
        rows = (await session.execute(select(AuditEvent).where(*conditions).order_by(AuditEvent.id.desc())
                                      .offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return {
            "items": [{"id": r.id, "actor": r.actor, "method": r.method, "path": r.path, "status": r.status,
                       "correlation_id": r.correlation_id, "created_at": r.created_at} for r in rows],
            "total": int(total or 0), "page": page, "page_size": page_size,
        }

    return router
