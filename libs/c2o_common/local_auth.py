"""Per-application accounts and access tokens. There is no shared identity provider.

Passwords use scrypt from the standard library. Each application signs its own short-lived RS256 access tokens
with a key it generates on first start and keeps in its data directory. The token claims have the same shape the
JWT verifier in security.py reads (iss, aud, sub, tenant_id, realm_access.roles, preferred_username), so the rest
of the application does not care where a token came from.

Development only: the signing key sits on the application's data volume with the rest of the database files.
Production deployments inject the key from a secret store instead.
"""
import hashlib
import hmac
import os
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p), dklen=32)
    return hmac.compare_digest(candidate, bytes.fromhex(digest_hex))


class SigningKey:
    def __init__(self, private_pem: bytes):
        self.private = serialization.load_pem_private_key(private_pem, password=None)
        self.public_pem = self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.kid = hashlib.sha256(self.public_pem).hexdigest()[:16]
        self.public = self.private.public_key()


def load_or_create_signing_key(path: Path) -> SigningKey:
    if path.exists():
        return SigningKey(path.read_bytes())
    pem = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pem)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return SigningKey(pem)


def issue_token(key: SigningKey, *, issuer: str, audience: str, subject: str, username: str, tenant_id: str,
                roles: list[str], ttl_seconds: int) -> str:
    now = int(time.time())
    claims = {
        "iss": issuer, "aud": audience, "sub": subject, "preferred_username": username, "tenant_id": tenant_id,
        "realm_access": {"roles": sorted(set(roles))}, "iat": now, "exp": now + ttl_seconds,
    }
    return jwt.encode(claims, key.private, algorithm="RS256", headers={"kid": key.kid})
