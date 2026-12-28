from fastapi.testclient import TestClient

from app import create_app


def client(kind, tmp_path):
    return TestClient(create_app(kind, str(tmp_path / (kind + ".db"))))


def test_erp_orders_and_invoices(tmp_path):
    with client("erp", tmp_path) as c:
        assert c.get("/v1/orders/ORD-10245").json()["quantity"] == 500
        assert c.get("/v1/invoices/order/ORD-10245").json()[0]["amount"] == 15000
        create = {"id": "ORD-777", "customer_id": "CUST-2005", "product": "Sugar",
                  "quantity": 25, "unit_price": 3.25}
        assert c.post("/v1/orders", json=create).status_code == 201
        assert c.post("/v1/orders", json=create).status_code == 409
        assert c.patch("/v1/orders/ORD-777/status", json={"status": "fulfilled"}).status_code == 200


def test_wms_cannot_dispatch_unpicked_goods(tmp_path):
    with client("wms", tmp_path) as c:
        assert c.post("/v1/warehouse/orders/ORD-10246/dispatch").status_code == 409
        assert c.post("/v1/warehouse/orders/ORD-10246/pick", json={"quantity": 120}).status_code == 200
        assert c.post("/v1/warehouse/orders/ORD-10246/dispatch").status_code == 200
        assert c.post("/v1/warehouse/orders/ORD-10246/dispatch").status_code == 409


def test_tms_update(tmp_path):
    with client("tms", tmp_path) as c:
        assert c.patch("/v1/shipments/order/ORD-10245", json={
            "status": "in_transit", "exception": None, "eta": "2026-12-30T12:00:00Z"
        }).status_code == 200
        assert c.get("/v1/shipments/order/ORD-10245").json()["status"] == "in_transit"


def test_crm_cases(tmp_path):
    with client("crm", tmp_path) as c:
        r = c.post("/v1/cases", json={"customer_id": "CUST-2005",
                                      "order_id": "ORD-10245",
                                      "subject": "Delivery follow-up", "priority": "high"})
        assert r.status_code == 201
        case_id = r.json()["id"]
        assert c.patch("/v1/cases/" + case_id, json={"status": "resolved"}).status_code == 200
        assert len(c.get("/v1/cases").json()) == 2


def test_knowledge_role_filters(tmp_path):
    with client("knowledge", tmp_path) as c:
        r = c.post("/v1/search", json={"query": "refund approval", "role": "customer_service"})
        assert r.status_code == 200
        ids = {x["document_id"] for x in r.json()["results"]}
        assert "POL-REFUNDS-002" not in ids
        r = c.post("/v1/search", json={"query": "refund approval", "role": "commercial_manager"})
        assert "POL-REFUNDS-002" in {x["document_id"] for x in r.json()["results"]}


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


def test_durable_state(tmp_path):
    db = tmp_path / "persistent.db"
    with TestClient(create_app("erp", str(db))) as c:
        c.patch("/v1/orders/ORD-10245/status", json={"status": "fulfilled"})
    with TestClient(create_app("erp", str(db))) as c:
        assert c.get("/v1/orders/ORD-10245").json()["status"] == "fulfilled"
        assert len(c.get("/v1/events").json()) == 1


def test_health(tmp_path):
    for kind in ("erp", "wms", "tms", "crm", "knowledge", "analytics", "edi", "portal"):
        with client(kind, tmp_path) as c:
            assert c.get("/healthz").json()["app"] == kind
