from fastapi.testclient import TestClient

from app import create_app


def client(kind, tmp_path):
    return TestClient(create_app(kind, str(tmp_path / (kind + ".db"))))


def test_analytics_rules_are_labeled(tmp_path):
    with client("analytics", tmp_path) as c:
        r = c.post("/v1/predictions/delivery-delay", json={"order_id": "ORD-10245",
                            "carrier_exception": True, "dispatched": True, "days_overdue": 2})
        assert r.status_code == 200
        assert r.json()["model_type"] == "deterministic_not_trained"
        assert 0 <= r.json()["delay_probability"] <= 1


def test_edi_round_trip(tmp_path):
    with client("edi", tmp_path) as c:
        r = c.post("/v1/transactions", json={"document_type": "856", "partner": "TestCo",
                              "order_id": "ORD-10245", "payload": {"quantity": 500}})
        assert r.status_code == 201
        assert c.get("/v1/transactions/" + r.json()["id"]).status_code == 200
        assert c.post("/v1/transactions", json={"document_type": "999",
                            "partner": "TestCo", "order_id": "ORD-10245"}).status_code == 422


def test_health(tmp_path):
    for kind in ("analytics", "edi", "portal"):
        with client(kind, tmp_path) as c:
            assert c.get("/healthz").json()["app"] == kind
