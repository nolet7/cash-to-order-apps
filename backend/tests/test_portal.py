import json

import httpx
from fastapi.testclient import TestClient

import app as backend_app
from auth import COOKIE_NAME, DEMO_PASSWORD, authenticate
from app import create_app


def portal(tmp_path):
    return TestClient(create_app("portal", str(tmp_path / "portal.db")))


def login(client, email):
    return client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})


def stub_upstreams(monkeypatch, routes):
    """Replace upstream HTTP calls with canned responses; returns the requests seen."""
    seen = []

    def handler(request):
        seen.append(request)
        if request.method == "POST" and request.url.path == "/v1/search":
            body = json.loads(request.content)
            return httpx.Response(200, json={"role_seen": body["role"]})
        key = request.method + " " + request.url.path
        if key in routes:
            return httpx.Response(200, json=routes[key])
        return httpx.Response(404, json={"detail": "not stubbed: " + key})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    return seen


def test_authenticate_accepts_demo_password_only():
    assert authenticate("ops@demo.invalid", DEMO_PASSWORD)["role"] == "operations"
    assert authenticate("ops@demo.invalid", "wrong") is None
    assert authenticate("nobody@demo.invalid", DEMO_PASSWORD) is None


def test_api_requires_sign_in(tmp_path):
    with portal(tmp_path) as c:
        assert c.get("/api/auth/me").status_code == 401
        assert c.get("/api/overview/ORD-10245").status_code == 401
        assert c.post("/api/knowledge/search", json={"query": "refund"}).status_code == 401


def test_login_rejects_bad_password(tmp_path):
    with portal(tmp_path) as c:
        r = c.post("/api/auth/login", json={"email": "ops@demo.invalid", "password": "nope"})
        assert r.status_code == 401
        assert COOKIE_NAME not in c.cookies


def test_login_sets_http_only_session_cookie(tmp_path):
    with portal(tmp_path) as c:
        r = login(c, "csr@demo.invalid")
        assert r.status_code == 200
        assert r.json()["role"] == "customer_service"
        set_cookie = r.headers["set-cookie"].lower()
        assert "httponly" in set_cookie and "samesite=strict" in set_cookie
        assert c.get("/api/auth/me").json()["email"] == "csr@demo.invalid"


def test_policy_role_comes_from_session_not_body(tmp_path, monkeypatch):
    stub_upstreams(monkeypatch, {})
    with portal(tmp_path) as c:
        login(c, "csr@demo.invalid")
        r = c.post("/api/knowledge/search", json={"query": "refund", "role": "commercial_manager"})
        assert r.status_code == 200
        assert r.json() == {"role_seen": "customer_service"}


def test_fulfilment_actions_need_operations_roles(tmp_path, monkeypatch):
    stub_upstreams(monkeypatch, {"POST /v1/warehouse/orders/ORD-10245/dispatch": {"dispatched": True}})
    with portal(tmp_path) as c:
        login(c, "csr@demo.invalid")
        assert c.post("/api/warehouse/ORD-10245/dispatch").status_code == 403
        login(c, "ops@demo.invalid")
        assert c.post("/api/warehouse/ORD-10245/dispatch").json() == {"dispatched": True}


def test_logout_revokes_server_side_session(tmp_path, monkeypatch):
    stub_upstreams(monkeypatch, {})
    with portal(tmp_path) as c:
        login(c, "ops@demo.invalid")
        token = c.cookies.get(COOKIE_NAME)
        assert c.post("/api/auth/logout").status_code == 200
        assert c.get("/api/auth/me").status_code == 401
        c.cookies.set(COOKIE_NAME, token)  # replay the old token
        assert c.get("/api/auth/me").status_code == 401


def test_overview_aggregates_upstreams(tmp_path, monkeypatch):
    stub_upstreams(monkeypatch, {
        "GET /v1/orders/ORD-10245": {"id": "ORD-10245", "customer_id": "CUST-2005", "status": "confirmed"},
        "GET /v1/warehouse/orders/ORD-10245": {"id": "ORD-10245", "dispatched": False},
        "GET /v1/shipments/order/ORD-10245": {"id": "SHP-45001", "status": "delayed", "exception": "x"},
        "GET /v1/customers/CUST-2005": {"id": "CUST-2005", "name": "Gulf Coast Foods (Fictional)"},
        "GET /v1/cases": [],
        "GET /v1/transactions": [],
        "POST /v1/predictions/delivery-delay": {"delay_probability": 0.5, "model_type": "deterministic_not_trained"},
    })
    with portal(tmp_path) as c:
        login(c, "manager@demo.invalid")
        body = c.get("/api/overview/ORD-10245").json()
        assert body["erp"]["ok"] and body["crm"]["ok"] and body["analytics"]["ok"]
        assert body["tms"]["data"]["status"] == "delayed"


def test_overview_reports_unavailable_service(tmp_path, monkeypatch):
    stub_upstreams(monkeypatch, {})
    with portal(tmp_path) as c:
        login(c, "ops@demo.invalid")
        body = c.get("/api/overview/ORD-10245").json()
        assert body["erp"]["ok"] is False
        assert body["analytics"] is None


def test_portal_app_factory_rejects_unknown_kind():
    try:
        backend_app.create_app("unknown")
    except ValueError as exc:
        assert "Unknown APP_KIND" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_erp_calls_carry_cached_service_token(tmp_path, monkeypatch):
    monkeypatch.setenv("BFF_TOKEN_URL", "http://keycloak.test/realms/lsk-enterprise/protocol/openid-connect/token")
    monkeypatch.setenv("BFF_CLIENT_ID", "lsk-portal-bff")
    monkeypatch.setenv("BFF_CLIENT_SECRET", "test-secret-not-real")
    token_calls = []
    erp_auth = []

    def handler(request):
        if request.url.path.endswith("/token"):
            token_calls.append(request.content.decode())
            return httpx.Response(200, json={"access_token": "svc-token-abc", "expires_in": 300})
        if request.url.host == "erp":
            erp_auth.append(request.headers.get("authorization"))
            return httpx.Response(200, json={"id": "ORD-10245", "customer_id": "CUST-2005", "status": "confirmed"})
        return httpx.Response(404, json={"detail": "not stubbed"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    with portal(tmp_path) as c:
        login(c, "ops@demo.invalid")
        c.get("/api/overview/ORD-10245")
        c.get("/api/overview/ORD-10245")

    assert len(token_calls) == 1
    assert "client_credentials" in token_calls[0]
    assert erp_auth and all(value == "Bearer svc-token-abc" for value in erp_auth)


def test_no_service_token_is_sent_without_credentials(tmp_path, monkeypatch):
    for name in ("BFF_TOKEN_URL", "BFF_CLIENT_ID", "BFF_CLIENT_SECRET"):
        monkeypatch.delenv(name, raising=False)
    seen = stub_upstreams(monkeypatch, {"GET /v1/orders/ORD-10245": {"id": "ORD-10245"}})
    with portal(tmp_path) as c:
        login(c, "ops@demo.invalid")
        c.get("/api/overview/ORD-10245")
    assert all("authorization" not in request.headers for request in seen)
