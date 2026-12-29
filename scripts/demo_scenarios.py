"""Create the demonstration scenario records through each application's own API, as the role that owns each step.

Run once against a running stack, after the seed. Each step is independent: a refused step is reported and the next
one still runs. The identifiers created are written to docs/handover/SCENARIO_RUN.json.

    python scripts/demo_scenarios.py

Scenario 15 (missing shipment information) and the deliberate conflict in scenario 16 are not created here; see
docs/handover/SCENARIOS.md for why.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "handover" / "SCENARIO_RUN.json"
PASSWORD = "dev-only-password"
BASE = {"erp": "http://localhost:8101", "wms": "http://localhost:8102", "tms": "http://localhost:8103",
        "crm": "http://localhost:8104", "edi": "http://localhost:8107"}
results: list[dict] = []


def login(app: str, username: str) -> str:
    body = call(app, "POST", "/v2/auth/login", {"username": username, "password": PASSWORD}, None)
    return body["access_token"]


def call(app: str, method: str, path: str, body=None, token=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request_headers = {"Content-Type": "application/json", **(headers or {})}
    if token:
        request_headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(BASE[app] + path, data=data, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{method} {path} -> {error.code} {error.read().decode()[:200]}") from error


def step(number: int, title: str, action):
    try:
        outcome = action()
        results.append({"scenario": number, "title": title, "status": "created", "result": outcome})
        print(f"[{number}] created: {title}")
    except Exception as error:  # report and continue, so one refusal does not hide the rest
        results.append({"scenario": number, "title": title, "status": "refused", "error": str(error)})
        print(f"[{number}] refused: {title}: {error}")


def scenario_partial_fulfilment_and_backorder():
    sales = login("erp", "sam.sales")
    orders = call("erp", "GET", "/v2/sales-orders?status=confirmed&page_size=50", None, sales)["items"]
    order = next(o for o in orders if o["id"] != "ORD-10245")
    detail = call("erp", "GET", f"/v2/sales-orders/{order['id']}", None, sales)
    line = detail["lines"][0]
    shipped = line["quantity"] // 2
    result = call("erp", "POST", f"/v2/sales-orders/{order['id']}/fulfilment",
                  {"lines": [{"line_no": line["line_no"], "shipped_quantity": shipped}]}, sales)
    backorders = call("erp", "GET", "/v2/backorders", None, sales)["items"]
    listed = any(b["order_id"] == order["id"] for b in backorders)
    return {"order_id": order["id"], "status": result["status"], "shipped_quantity": shipped,
            "ordered_quantity": line["quantity"], "listed_as_backorder": listed}


def scenario_shortage():
    manager = login("wms", "morgan.warehouse")
    rows = call("wms", "GET", "/v2/inventory?warehouse_id=WH-TX-02&page_size=100", None, manager)["items"]
    row = next(r for r in rows if r["available"] >= 400)
    delta = -(row["available"] - 150)
    call("wms", "POST", f"/v2/inventory/WH-TX-02/{row['sku']}/adjust",
         {"delta": delta, "reason": "Demonstration shortage: stock reduced below its reorder point (scenario 3)"}, manager)
    dashboard = call("wms", "GET", "/v2/dashboard", None, manager)
    shortage = any(s["sku"] == row["sku"] and s["warehouse_id"] == "WH-TX-02" for s in dashboard["stock_shortages"])
    return {"warehouse_id": "WH-TX-02", "sku": row["sku"], "delta": delta, "listed_as_shortage": shortage}


def scenario_damaged_shipment():
    coordinator = login("tms", "casey.carrier")
    shipments = call("tms", "GET", "/v2/shipments?page_size=100", None, coordinator)["items"]
    open_states = ("scheduled", "in_transit", "delayed")
    shipment = next(s for s in shipments if s["status"] in open_states and s["id"] != "SHP-45001")
    call("tms", "POST", f"/v2/shipments/{shipment['id']}/exceptions",
         {"exception_type": "damaged_shipment", "detail": "Demonstration: corner of a pallet crushed on arrival (scenario 6)"},
         coordinator)
    history = call("tms", "GET", f"/v2/shipments/{shipment['id']}/exceptions", None, coordinator)["items"]
    return {"shipment_id": shipment["id"], "exception_type": "damaged_shipment", "open_exceptions": len(history)}


def scenario_incorrect_invoice_credit():
    approver = login("erp", "ava.approver")
    invoices = call("erp", "GET", "/v2/invoices?status=open&page_size=50", None, approver)["items"]
    invoice = next(i for i in invoices if float(i["amount"]) > 100)
    note = call("erp", "POST", f"/v2/invoices/{invoice['id']}/credit-notes",
                {"amount": "25.00", "reason": "Demonstration: unit price corrected on an incorrect invoice (scenario 7)"},
                approver, {"Idempotency-Key": f"demo-scenario-7-{uuid.uuid4().hex[:10]}"})
    return {"invoice_id": invoice["id"], "credit_note": note.get("id") if isinstance(note, dict) else None, "amount": "25.00"}


def scenario_duplicate_edi_purchase_order():
    edi = login("edi", "dana.data")
    original = call("edi", "GET", "/v2/transactions/EDI-850-1001", None, edi)
    raw = original.get("raw")
    if not raw:
        raise RuntimeError("the original 850 has no raw interchange to resend")
    response = call("edi", "POST", "/v2/inbound", {"raw": raw}, edi)
    return {"resent": "EDI-850-1001", "response": response if isinstance(response, dict) else str(response)[:200]}


def scenario_rejected_compensation():
    service = login("crm", "chris.service")
    manager = login("crm", "mia.manager")
    request = call("crm", "POST", "/v2/cases/CASE-7101/compensation-requests",
                   {"amount": "75.00", "reason": "Demonstration: short delivery on line 2 (scenario 11)",
                    "policy_reference": "CMP-DEMO-11"}, service,
                   {"Idempotency-Key": f"demo-scenario-11-{uuid.uuid4().hex[:10]}"})
    decided = call("crm", "POST", f"/v2/compensation-requests/{request['id']}/reject",
                   {"note": "Outside the contract window (scenario 11 demonstration)"}, manager)
    return {"request_id": request["id"], "status": decided.get("status")}


def scenario_returned_goods():
    operator = login("wms", "wendy.warehouse")
    created = call("wms", "POST", "/v2/returns",
                   {"warehouse_id": "WH-FL-01", "sku": "SUGAR-IND-50", "lot_number": "LEGACY", "quantity": 5,
                    "disposition": "restock", "fulfilment_order_id": "ORD-10245"}, operator)
    return {"return_id": created["id"], "disposition": created["disposition"], "quantity": created["quantity"]}


STEPS = [
    (3, "inventory shortage below the reorder point", scenario_shortage),
    (4, "partial fulfilment and a backorder", scenario_partial_fulfilment_and_backorder),
    (6, "damaged shipment exception", scenario_damaged_shipment),
    (7, "incorrect invoice corrected by a credit note", scenario_incorrect_invoice_credit),
    (9, "duplicate EDI purchase order resent", scenario_duplicate_edi_purchase_order),
    (11, "compensation request rejected", scenario_rejected_compensation),
    (14, "returned goods received", scenario_returned_goods),
]


def main(only: set[int] | None = None) -> None:
    """Run every step, or only the scenario numbers given. Earlier results for other numbers are kept in the file."""
    previous = []
    if OUT.exists():
        previous = [r for r in json.loads(OUT.read_text(encoding="utf-8"))["results"]
                    if only is not None and r["scenario"] not in only]
    for number, title, action in STEPS:
        if only is None or number in only:
            step(number, title, action)
    summary = {"run_on": date.today().isoformat(), "results": previous + results}
    OUT.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    import sys

    main({int(arg) for arg in sys.argv[1:]} or None)
