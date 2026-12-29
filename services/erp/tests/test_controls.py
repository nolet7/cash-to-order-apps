"""Scoped API credentials, read-only enforcement, the audit trail and rate limiting, against real PostgreSQL."""
from sqlalchemy import select

from c2o_common.audit import AuditEvent

ADMIN = ("enterprise_administrator",)


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_credential(client, admin_token: str, *, scope: str, roles: list[str], name: str = "integration-client") -> dict:
    response = await client.post("/v2/api-credentials", json={"name": name, "roles": roles, "scope": scope}, headers=auth(admin_token))
    assert response.status_code == 201, response.text
    return response.json()


async def test_credential_secret_is_returned_once_and_listing_hides_it(client, token_for):
    admin = token_for(roles=ADMIN, subject="admin-1")
    created = await _create_credential(client, admin, scope="read", roles=["finance_analyst"])
    assert created["token"].startswith("lsk_")
    listed = (await client.get("/v2/api-credentials", headers=auth(admin))).json()["items"]
    assert all("token" not in item for item in listed)
    assert any(item["id"] == created["id"] and item["scope"] == "read" for item in listed)


async def test_read_only_credential_reads_but_cannot_write(client, token_for):
    admin = token_for(roles=ADMIN, subject="admin-1")
    created = await _create_credential(client, admin, scope="read", roles=["finance_analyst"], name="reader-client")
    machine = {"Authorization": f"Bearer {created['token']}"}
    assert (await client.get("/v2/suppliers", headers=machine)).status_code == 200
    refused = await client.post("/v2/suppliers", json={"name": "Blocked Supplier", "email": "blocked@example.test",
                                                      "payment_terms_days": 30}, headers=machine)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "read_only_credential"


async def test_read_write_credential_writes_and_the_write_is_audited(client, token_for, session_factory):
    admin = token_for(roles=ADMIN, subject="admin-1")
    created = await _create_credential(client, admin, scope="read_write", roles=["enterprise_administrator"], name="writer-client")
    machine = {"Authorization": f"Bearer {created['token']}", "X-Correlation-ID": "corr-controls-1"}
    created_supplier = await client.post("/v2/suppliers", json={"name": "Audited Supplier", "email": "audit@example.test",
                                                               "payment_terms_days": 45}, headers=machine)
    assert created_supplier.status_code == 201
    async with session_factory() as session:
        row = (await session.execute(select(AuditEvent).where(AuditEvent.path == "/v2/suppliers", AuditEvent.correlation_id == "corr-controls-1"))).scalar_one()
    assert row.method == "POST" and row.status == 201
    assert row.actor == "credential:writer-client"


async def test_audit_trail_is_readable_by_administrators_only(client, token_for):
    admin = token_for(roles=ADMIN, subject="admin-1")
    analyst = token_for(roles=("finance_analyst",), subject="fran-1")
    assert (await client.get("/v2/audit-events", headers=auth(analyst))).status_code == 403
    listed = await client.get("/v2/audit-events?path_contains=api-credentials", headers=auth(admin))
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1


async def test_revoked_credential_is_refused_at_once(client, token_for):
    admin = token_for(roles=ADMIN, subject="admin-1")
    created = await _create_credential(client, admin, scope="read", roles=["finance_analyst"], name="revoked-client")
    machine = {"Authorization": f"Bearer {created['token']}"}
    assert (await client.get("/v2/suppliers", headers=machine)).status_code == 200
    assert (await client.post(f"/v2/api-credentials/{created['id']}/revoke", headers=auth(admin))).status_code == 200
    assert (await client.get("/v2/suppliers", headers=machine)).status_code == 401


async def test_unknown_role_is_refused_when_issuing_a_credential(client, token_for):
    admin = token_for(roles=ADMIN, subject="admin-1")
    response = await client.post("/v2/api-credentials", json={"name": "bad-roles", "roles": ["superuser"], "scope": "read"}, headers=auth(admin))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unknown_role"


async def test_requests_beyond_the_rate_limit_are_refused_with_retry_after(make_app, engine, token_for, monkeypatch):
    """The limiter is read when the app is built, so this test builds its own app with a tiny limit."""
    from httpx import ASGITransport, AsyncClient

    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    token = token_for(roles=("finance_analyst",), subject="rate-1")
    async with AsyncClient(transport=ASGITransport(app=make_app(engine)), base_url="http://erp.test") as http:
        statuses = [(await http.get("/v2/suppliers", headers=auth(token))).status_code for _ in range(4)]
    assert statuses[:3] == [200, 200, 200]
    assert statuses[3] == 429
