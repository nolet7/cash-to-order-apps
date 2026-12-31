"""Demo authentication for the operations portal.

Fictional accounts, scrypt password hashes from the standard library, and an
in-memory session table. This is a teaching lab, not production identity: there
is no SSO, MFA or account management, and sessions are lost when the portal
restarts. The domain simulators behind the portal are not authenticated.
"""
import hashlib
import hmac
import os
import secrets
import time

ROLES = ("customer_service", "commercial_manager", "operations")
COOKIE_NAME = "c2o_session"
SESSION_TTL = 8 * 3600
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "demo-password")

DEMO_USERS = [
    {"email": "csr@demo.invalid", "name": "Casey Service (demo)", "role": "customer_service"},
    {"email": "manager@demo.invalid", "name": "Morgan Manager (demo)", "role": "commercial_manager"},
    {"email": "ops@demo.invalid", "name": "Ollie Operations (demo)", "role": "operations"},
]


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


_DUMMY_SALT = secrets.token_bytes(16)
_USERS: dict[str, dict] = {}
for _user in DEMO_USERS:
    _salt = secrets.token_bytes(16)
    _USERS[_user["email"]] = {**_user, "salt": _salt, "hash": hash_password(DEMO_PASSWORD, _salt)}


def public_user(user: dict) -> dict:
    return {"email": user["email"], "name": user["name"], "role": user["role"]}


def authenticate(email: str, password: str) -> dict | None:
    user = _USERS.get(email.strip().lower())
    # Hash even for unknown accounts so response timing does not reveal which emails exist.
    candidate = hash_password(password, user["salt"] if user else _DUMMY_SALT)
    if user is None or not hmac.compare_digest(candidate, user["hash"]):
        return None
    return public_user(user)


class Sessions:
    def __init__(self, ttl: int = SESSION_TTL):
        self.ttl = ttl
        self._items: dict[str, tuple[dict, float]] = {}

    def create(self, user: dict) -> str:
        token = secrets.token_urlsafe(32)
        self._items[token] = (user, time.time() + self.ttl)
        return token

    def get(self, token: str | None) -> dict | None:
        if not token or token not in self._items:
            return None
        user, expires_at = self._items[token]
        if expires_at < time.time():
            self._items.pop(token, None)
            return None
        return user

    def delete(self, token: str | None) -> None:
        if token:
            self._items.pop(token, None)
