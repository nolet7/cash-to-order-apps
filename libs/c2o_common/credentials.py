"""Scoped API credentials for machine clients.

A credential is a server-side record holding a tenant, a set of application roles, and a scope: "read" or "read_write".
The secret is shown once at creation and stored only as a scrypt hash. Presented as a bearer token in the form
``lsk_<credential id>.<secret>``, it resolves to a Principal with exactly the stored roles. A read-only credential is
refused on every non-safe HTTP method.
"""
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, String, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.local_auth import hash_password, verify_password
from c2o_common.persistence import Base
from c2o_common.security import SAFE_METHODS, TOKEN_PREFIX, Principal, require_roles

ALLOWED_ROLES = frozenset({
    "sales_representative", "commercial_manager", "finance_analyst", "finance_approver", "enterprise_administrator",
    "executive_viewer", "warehouse_operator", "warehouse_manager", "transportation_planner", "carrier_coordinator",
    "customer_service_representative", "knowledge_administrator", "data_engineer", "ml_engineer",
})


class ApiCredential(Base):
    __tablename__ = "api_credentials"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(120))
    secret_hash: Mapped[str] = mapped_column(String(300))
    roles: Mapped[list[str]] = mapped_column(ARRAY(String(64)))
    read_only: Mapped[bool] = mapped_column(Boolean, default=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CredentialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=120)
    roles: list[str] = Field(min_length=1, max_length=6)
    scope: str = Field(pattern="^(read|read_write)$")


def _public(row: ApiCredential) -> dict[str, Any]:
    return {"id": row.id, "name": row.name, "roles": list(row.roles), "scope": "read" if row.read_only else "read_write",
            "revoked": row.revoked, "created_by": row.created_by, "created_at": row.created_at, "last_used_at": row.last_used_at}


def parse_token(token: str) -> tuple[str, str] | None:
    if not token.startswith(TOKEN_PREFIX) or "." not in token:
        return None
    credential_id, _, secret = token[len(TOKEN_PREFIX):].partition(".")
    if not credential_id or not secret:
        return None
    return credential_id, secret


async def authenticate(session: AsyncSession, token: str) -> Principal | None:
    parsed = parse_token(token)
    if parsed is None:
        return None
    credential_id, secret = parsed
    row = await session.get(ApiCredential, credential_id)
    if row is None or row.revoked or not verify_password(secret, row.secret_hash):
        return None
    row.last_used_at = datetime.now(timezone.utc)
    return Principal(subject=f"credential:{row.id}", tenant_id=row.tenant_id, roles=frozenset(row.roles),
                     username=f"credential:{row.name}", read_only=row.read_only)


async def issue(session: AsyncSession, *, tenant_id: str, name: str, roles: list[str], scope: str, created_by: str) -> tuple[ApiCredential, str]:
    unknown = sorted(set(roles) - ALLOWED_ROLES)
    if unknown:
        raise HTTPException(422, {"code": "unknown_role", "message": f"Unknown roles: {', '.join(unknown)}"})
    credential_id = secrets.token_hex(8)
    secret = secrets.token_urlsafe(32)
    row = ApiCredential(id=credential_id, tenant_id=tenant_id, name=name, secret_hash=hash_password(secret), roles=sorted(set(roles)),
                        read_only=scope == "read", revoked=False, created_by=created_by)
    session.add(row)
    await session.flush()
    return row, f"{TOKEN_PREFIX}{credential_id}.{secret}"


def credentials_router(*, get_session, admin_roles: tuple[str, ...]) -> APIRouter:
    router = APIRouter(prefix="/v2/api-credentials", tags=["api-credentials"])
    admin = require_roles(*admin_roles)

    @router.get("", summary="List API credentials (secrets are never shown again)")
    async def list_credentials(session=Depends(get_session), principal: Principal = Depends(admin)) -> dict:
        rows = (await session.execute(select(ApiCredential).where(ApiCredential.tenant_id == principal.tenant_id)
                                      .order_by(ApiCredential.created_at))).scalars().all()
        return {"items": [_public(r) for r in rows]}

    @router.post("", status_code=201, summary="Create a scoped API credential. The token is returned once.")
    async def create_credential(payload: CredentialIn, session=Depends(get_session), principal: Principal = Depends(admin)) -> dict:
        row, token = await issue(session, tenant_id=principal.tenant_id, name=payload.name, roles=payload.roles, scope=payload.scope,
                                 created_by=principal.username or principal.subject)
        await session.commit()
        return {**_public(row), "token": token}

    @router.post("/{credential_id}/revoke", summary="Revoke an API credential immediately")
    async def revoke(credential_id: str, session=Depends(get_session), principal: Principal = Depends(admin)) -> dict:
        row = await session.get(ApiCredential, credential_id)
        if row is None or row.tenant_id != principal.tenant_id:
            raise HTTPException(404, {"code": "credential_not_found", "message": "Credential not found"})
        if row.revoked:
            raise HTTPException(409, {"code": "already_revoked", "message": "Credential is already revoked"})
        row.revoked = True
        await session.commit()
        return _public(row)

    return router
