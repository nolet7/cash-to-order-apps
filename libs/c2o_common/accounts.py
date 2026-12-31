"""Application users, login and the current-user endpoint. Every application has its own users table.

Login issues a short-lived access token with the application's role names. The default demo accounts are
development-only and are seeded with a password from DEMO_PASSWORD (or a documented default for local runs).
"""
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, String, UniqueConstraint, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.local_auth import hash_password, issue_token, verify_password
from c2o_common.persistence import Base
from c2o_common.security import Principal, require_roles


class AppUser(Base):
    __tablename__ = "app_users"
    __table_args__ = (UniqueConstraint("username", name="uq_app_users_username"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str] = mapped_column(String(120))
    display_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(300))
    roles: Mapped[list[str]] = mapped_column(ARRAY(String(60)))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=200)


def public_user(user: AppUser) -> dict[str, Any]:
    return {"username": user.username, "display_name": user.display_name, "email": user.email,
            "tenant_id": user.tenant_id, "roles": sorted(user.roles)}


async def seed_accounts(session: AsyncSession, tenant_id: str, accounts: list[tuple[str, str, list[str]]], password: str) -> int:
    """accounts: (username, display name, roles). Existing usernames are left alone, so reseeding is harmless."""
    existing = set((await session.execute(select(AppUser.username))).scalars().all())
    added = 0
    for username, display_name, roles in accounts:
        if username in existing:
            continue
        session.add(AppUser(id=str(uuid.uuid4()), tenant_id=tenant_id, username=username, display_name=display_name,
                            email=f"{username}@example.com", password_hash=hash_password(password), roles=sorted(roles), active=True))
        added += 1
    await session.flush()
    return added


def auth_router(*, get_session, signing_key_of, issuer: str, audience: str, ttl_seconds: int = 900) -> APIRouter:
    router = APIRouter(prefix="/v2/auth", tags=["auth"])

    @router.post("/login", summary="Exchange username and password for an access token")
    async def login(payload: LoginIn, request: Request, session=Depends(get_session)) -> dict:
        user = (await session.execute(select(AppUser).where(AppUser.username == payload.username))).scalar_one_or_none()
        # Verify even for unknown users so response time does not reveal which usernames exist.
        valid = verify_password(payload.password, user.password_hash if user else "scrypt$16384$8$1$00$00")
        if user is None or not user.active or not valid:
            raise HTTPException(401, {"code": "invalid_credentials", "message": "Invalid username or password"},
                                headers={"WWW-Authenticate": "Bearer"})
        token = issue_token(signing_key_of(request), issuer=issuer, audience=audience, subject=user.id, username=user.username,
                            tenant_id=user.tenant_id, roles=list(user.roles), ttl_seconds=ttl_seconds)
        return {"access_token": token, "token_type": "Bearer", "expires_in": ttl_seconds, "user": public_user(user)}

    @router.get("/me", summary="The signed-in user and their roles")
    async def me(session=Depends(get_session), principal: Principal = Depends(require_roles())) -> dict:
        user = (await session.execute(select(AppUser).where(AppUser.id == principal.subject))).scalar_one_or_none()
        if user is None or not user.active:
            raise HTTPException(401, "Account is not active")
        return public_user(user)

    return router
