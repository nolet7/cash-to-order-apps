"""JWT validation for bearer tokens issued by the enterprise realm (ADR 0003).

Tenant and roles come only from validated token claims, never from request parameters.
"""
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import HTTPException, Request

from c2o_common.observability import AUTH_FAILURES

logger = logging.getLogger(__name__)
KeyResolver = Callable[[str | None], Any]
TOKEN_PREFIX = "lsk_"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class TokenError(Exception):
    """Any reason a bearer token must not be trusted. The message is for logs only."""


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str]
    username: str | None = None
    read_only: bool = False

    def has_any_role(self, roles: Iterable[str]) -> bool:
        return not self.roles.isdisjoint(roles)


def static_key_resolver(keys: Mapping[str, Any]) -> KeyResolver:
    def resolve(kid: str | None) -> Any:
        if kid is None or kid not in keys:
            raise TokenError("unknown signing key")
        return keys[kid]

    return resolve


def jwks_resolver(jwks_url: str) -> KeyResolver:
    client = jwt.PyJWKClient(jwks_url, cache_keys=True, timeout=5)

    def resolve(kid: str | None) -> Any:
        try:
            return client.get_signing_key(kid).key
        except (jwt.PyJWKClientError, jwt.PyJWKSetError) as exc:
            raise TokenError("signing key unavailable") from exc

    return resolve


class JwtVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        key_resolver: KeyResolver,
        algorithms: tuple[str, ...] = ("RS256",),
        leeway_seconds: int = 0,
    ):
        self.issuer = issuer
        self.audience = audience
        self.key_resolver = key_resolver
        self.algorithms = algorithms
        self.leeway_seconds = leeway_seconds

    def verify(self, token: str) -> Principal:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenError("malformed token") from exc
        if header.get("alg") not in self.algorithms:
            raise TokenError("unsupported algorithm")
        key = self.key_resolver(header.get("kid"))
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=list(self.algorithms),
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway_seconds,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenError("token expired") from exc
        except jwt.InvalidTokenError as exc:
            raise TokenError(type(exc).__name__) from exc

        tenant = claims.get("tenant_id")
        if not isinstance(tenant, str) or not tenant:
            raise TokenError("missing tenant claim")
        realm_roles = (claims.get("realm_access") or {}).get("roles") or []
        return Principal(
            subject=str(claims["sub"]),
            tenant_id=tenant,
            roles=frozenset(str(role) for role in realm_roles),
            username=claims.get("preferred_username"),
        )


def require_roles(*roles: str) -> Callable[[Request], Awaitable[Principal]]:
    """FastAPI dependency: a valid bearer token (user JWT or scoped API credential) holding at least one of ``roles``.

    A read-only credential is refused on every method that changes state.
    """
    allowed = frozenset(roles)

    async def dependency(request: Request) -> Principal:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        challenge = {"WWW-Authenticate": "Bearer"}
        if scheme.lower() != "bearer" or not token:
            AUTH_FAILURES.labels("erp", "missing_token").inc()
            raise HTTPException(401, "Bearer token required", headers=challenge)
        if token.startswith(TOKEN_PREFIX):
            principal = await _credential_principal(request, token)
        else:
            verifier: JwtVerifier = request.app.state.verifier
            try:
                principal = verifier.verify(token)
            except TokenError as exc:
                logger.warning("token rejected", extra={"reason": str(exc)})
                AUTH_FAILURES.labels("erp", "invalid_token").inc()
                raise HTTPException(401, "Invalid token", headers=challenge) from exc
        if principal.read_only and request.method not in SAFE_METHODS:
            AUTH_FAILURES.labels("erp", "read_only_credential").inc()
            raise HTTPException(403, {"code": "read_only_credential", "message": "This credential is read-only"})
        if allowed and not principal.has_any_role(allowed):
            AUTH_FAILURES.labels("erp", "forbidden_role").inc()
            raise HTTPException(403, "Insufficient role")
        return principal

    return dependency


async def _credential_principal(request: Request, token: str) -> Principal:
    from c2o_common.credentials import authenticate

    async with request.app.state.session_factory() as session, session.begin():
        principal = await authenticate(session, token)
    if principal is None:
        AUTH_FAILURES.labels("erp", "invalid_token").inc()
        raise HTTPException(401, "Invalid token", headers={"WWW-Authenticate": "Bearer"})
    return principal
