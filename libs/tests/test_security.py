"""JWT validation rules. Uses a locally generated RSA key and a static key set, so no Keycloak is needed."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

from c2o_common.security import JwtVerifier, TokenError, static_key_resolver

ISSUER = "https://sso.example.test/realms/lsk-enterprise"
AUDIENCE = "lsk-erp"
KID = "test-kid"


def _key_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private, private.public_key()


PRIVATE, PUBLIC = _key_pair()
OTHER_PRIVATE, _ = _key_pair()


def _claims(**overrides):
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "user-123",
        "preferred_username": "sam.sales",
        "exp": now + 300,
        "iat": now,
        "tenant_id": "lsk-us",
        "realm_access": {"roles": ["sales_representative"]},
    }
    claims.update(overrides)
    return {key: value for key, value in claims.items() if value is not None}


def _sign(claims, private_key=PRIVATE, kid=KID):
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def verifier():
    return JwtVerifier(issuer=ISSUER, audience=AUDIENCE, key_resolver=static_key_resolver({KID: PUBLIC}))


def test_valid_token_yields_principal_from_claims(verifier):
    principal = verifier.verify(_sign(_claims()))
    assert principal.subject == "user-123"
    assert principal.tenant_id == "lsk-us"
    assert principal.roles == frozenset({"sales_representative"})
    assert principal.username == "sam.sales"


@pytest.mark.parametrize(
    "token_factory, reason",
    [
        (lambda: _sign(_claims(), private_key=OTHER_PRIVATE), "InvalidSignatureError"),
        (lambda: _sign(_claims(iss="https://evil.example.test/realms/x")), "InvalidIssuerError"),
        (lambda: _sign(_claims(aud="some-other-service")), "InvalidAudienceError"),
        (lambda: _sign(_claims(exp=int(time.time()) - 60)), "token expired"),
        (lambda: _sign(_claims(tenant_id=None)), "missing tenant claim"),
        (lambda: _sign(_claims(), kid="rotated-away"), "unknown signing key"),
        (lambda: jwt.encode(_claims(), None, algorithm="none"), "unsupported algorithm"),
        (lambda: "not-a-jwt", "malformed token"),
    ],
)
def test_invalid_tokens_are_rejected(verifier, token_factory, reason):
    with pytest.raises(TokenError) as raised:
        verifier.verify(token_factory())
    assert reason in str(raised.value)


def test_missing_subject_is_rejected(verifier):
    with pytest.raises(TokenError):
        verifier.verify(_sign(_claims(sub=None)))


def test_roles_are_never_taken_from_unvalidated_input(verifier):
    # A token whose roles claim is not under realm_access grants no roles.
    principal = verifier.verify(_sign(_claims(realm_access=None, roles=["commercial_manager"])))
    assert principal.roles == frozenset()
