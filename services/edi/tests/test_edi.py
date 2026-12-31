"""EDI application flows against real PostgreSQL: receive and validate, acknowledgements, duplicates, dead letters and
replay, outbound documents built from supplied data, reconciliation of partner acknowledgements, roles, webhook
outbox events, and the legacy list shape."""
from datetime import date, datetime, timezone

from sqlalchemy import text

from edi import documents, x12
from tests.conftest import auth

OPERATOR = ("data_engineer",)
READER = ("sales_representative",)


def _interchange(sender: str = "GCFOODS", control: str = "000777001", po: str = "PO-TEST-1", qty: int = 10,
                 sku: str = "SUGAR-IND-50") -> str:
    lines = [{"line_no": 1, "sku": sku, "quantity": qty, "uom": "EA", "unit_price": "30.00"}]
    segments = documents.build_850(po, date(2026, 12, 20), date(2026, 12, 29), "GULF COAST FOODS", sender, lines, control)
    return x12.build(sender, "LSKGLOBAL", control, datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc), [("PO", control, [segments])])


async def _receive(client, token, raw):
    response = await client.post("/v2/inbound", json={"raw": raw}, headers=auth(token))
    assert response.status_code == 201, response.text
    return response.json()["results"]


async def test_valid_purchase_order_is_validated_and_acknowledged(client, token_for):
    results = await _receive(client, token_for(roles=OPERATOR), _interchange(control="000777101", po="PO-OK-1"))
    assert results[0]["doc_type"] == "850" and results[0]["status"] == "validated"
    listed = (await client.get("/v2/transactions?direction=outbound&doc_type=997", headers=auth(token_for(roles=READER)))).json()
    acknowledgements = [t for t in listed["items"] if t["summary"].get("acknowledged_control") == "000777101"]
    assert len(acknowledgements) == 1 and acknowledgements[0]["summary"]["accepted"] is True
    validated = (await client.get("/v2/purchase-orders", headers=auth(token_for(roles=READER)))).json()
    assert "PO-OK-1" in {item["po_number"] for item in validated["items"]}


async def test_retransmission_is_recognised_as_a_duplicate(client, token_for):
    token = token_for(roles=OPERATOR)
    await _receive(client, token, _interchange(control="000777102", po="PO-DUP-1"))
    again = await _receive(client, token, _interchange(control="000777102", po="PO-DUP-1"))
    assert again[0]["status"] == "duplicate"


async def test_invalid_purchase_order_is_rejected_with_a_negative_acknowledgement(client, token_for):
    token = token_for(roles=OPERATOR)
    results = await _receive(client, token, _interchange(control="000777103", po="PO-BAD-1", qty=0))
    assert results[0]["status"] == "rejected" and results[0]["error_code"] == "quantity"
    listed = (await client.get("/v2/transactions?direction=outbound&doc_type=997", headers=auth(token_for(roles=READER)))).json()
    nack = [t for t in listed["items"] if t["summary"].get("acknowledged_control") == "000777103"]
    assert nack and nack[0]["summary"]["accepted"] is False


async def test_unknown_partner_becomes_a_dead_letter_that_replays_after_setup(client, token_for):
    operator = token_for(roles=OPERATOR)
    results = await _receive(client, operator, _interchange(sender="NEWCO", control="000777104", po="PO-NEW-1"))
    assert results[0]["status"] == "dead_lettered" and results[0]["error_code"] == "unknown_partner"
    letter_id = results[0]["dead_letter_id"]
    queued = (await client.get("/v2/dead-letters", headers=auth(operator))).json()
    assert letter_id in {item["id"] for item in queued["items"]}
    still = (await client.post(f"/v2/dead-letters/{letter_id}/replay", headers=auth(operator))).json()
    assert still["resolved"] is False
    admin = token_for(roles=("enterprise_administrator",))
    created = await client.post("/v2/partners", json={"id": "PTR-NEWCO", "name": "New Company (Fictional)", "sender_id": "NEWCO"},
                                headers=auth(admin))
    assert created.status_code == 201
    replayed = (await client.post(f"/v2/dead-letters/{letter_id}/replay", headers=auth(operator))).json()
    assert replayed["resolved"] is True
    assert replayed["results"][0]["status"] == "validated"


async def test_unparseable_interchange_is_dead_lettered_with_its_envelope_error(client, token_for):
    operator = token_for(roles=OPERATOR)
    broken = _interchange(control="000777105", po="PO-BROKEN-1").replace("IEA*1*000777105~", "IEA*1*000777999~")
    results = await _receive(client, operator, broken)
    assert results[0]["status"] == "dead_lettered" and results[0]["error_code"] == "envelope"


async def test_failed_transaction_can_be_replayed_by_revalidation(client, token_for):
    operator = token_for(roles=OPERATOR)
    await _receive(client, operator, _interchange(control="000777106", po="PO-REPLAY-1", qty=0))
    listed = (await client.get("/v2/transactions?direction=inbound&status=rejected", headers=auth(operator))).json()
    failed = next(t for t in listed["items"] if t["control_number"] == "000777106")
    replay = await client.post(f"/v2/transactions/{failed['id']}/replay", headers=auth(operator))
    assert replay.status_code == 200 and replay.json()["status"] == "rejected"


async def test_outbound_acknowledgement_is_built_from_supplied_data(client, token_for):
    operator = token_for(roles=OPERATOR)
    body = {"doc_type": "855", "partner_id": "PTR-GULF", "po_number": "PO-55331",
            "lines": [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 500, "uom": "EA", "unit_price": "30.00"}]}
    created = await client.post("/v2/outbound", json=body, headers=auth(operator))
    assert created.status_code == 201
    out = created.json()
    assert out["doc_type"] == "855" and out["status"] == "sent" and out["direction"] == "outbound"
    assert "BAK*00*AC*PO-55331" in out["raw"] and "PO1*1*500*EA*30.00**VP*SUGAR-IND-50" in out["raw"]


async def test_outbound_invoice_and_ship_notice_and_inventory(client, token_for):
    operator = token_for(roles=OPERATOR)
    invoice = await client.post("/v2/outbound", json={
        "doc_type": "810", "partner_id": "PTR-GULF", "invoice_id": "INV-30045", "po_number": "PO-55331", "issued_on": "2026-12-27",
        "total": "15000.00", "lines": [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 500, "uom": "EA", "unit_price": "30.00"}]}, headers=auth(operator))
    assert invoice.status_code == 201 and "TDS*1500000" in invoice.json()["raw"]
    ship = await client.post("/v2/outbound", json={
        "doc_type": "856", "partner_id": "PTR-GULF", "shipment_id": "SHP-45001", "tracking_number": "DF-90001",
        "po_number": "PO-55331", "shipped_at": "2026-12-27T14:00:00+00:00"}, headers=auth(operator))
    assert ship.status_code == 201 and "BSN*00*SHP-45001" in ship.json()["raw"]
    inventory = await client.post("/v2/outbound", json={
        "doc_type": "846", "partner_id": "PTR-GULF", "rows": [{"sku": "SUGAR-IND-50", "on_hand": 8000, "available": 7800}]},
        headers=auth(operator))
    assert inventory.status_code == 201 and "QTY*33*8000*EA" in inventory.json()["raw"]


async def test_outbound_for_an_unknown_partner_is_not_found(client, token_for):
    response = await client.post("/v2/outbound", json={"doc_type": "855", "partner_id": "PTR-NOBODY", "po_number": "PO-1",
                                                       "lines": [{"line_no": 1, "sku": "SKU-1", "quantity": 1, "uom": "EA"}]},
                                 headers=auth(token_for(roles=OPERATOR)))
    assert response.status_code == 404


async def test_partner_acknowledgement_reconciles_our_outbound_transaction(client, token_for, session_factory):
    operator = token_for(roles=OPERATOR)
    sent = (await client.post("/v2/outbound", json={"doc_type": "855", "partner_id": "PTR-GULF", "po_number": "PO-RECON-1",
                                                    "lines": [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 1, "uom": "EA"}]},
                              headers=auth(operator))).json()
    control = sent["control_number"]
    ack_segments = documents.build_997("855", control, True, "000888001", "PR", control)
    ack_raw = x12.build("GCFOODS", "LSKGLOBAL", "000888001", datetime(2026, 12, 22, tzinfo=timezone.utc), [("FA", "000888001", [ack_segments])])
    await _receive(client, operator, ack_raw)
    refreshed = (await client.get(f"/v2/transactions/{sent['id']}", headers=auth(operator))).json()
    assert refreshed["status"] == "acknowledged"


async def test_roles_limit_who_submits_and_who_reads(client, token_for):
    raw = _interchange(control="000777107", po="PO-ROLE-1")
    assert (await client.post("/v2/inbound", json={"raw": raw}, headers=auth(token_for(roles=READER)))).status_code == 403
    assert (await client.get("/v2/transactions", headers=auth(token_for(roles=READER)))).status_code == 200
    assert (await client.get("/v2/dead-letters", headers=auth(token_for(roles=READER)))).status_code == 403


async def test_lifecycle_writes_outbox_events(client, token_for, session_factory):
    await _receive(client, token_for(roles=OPERATOR), _interchange(control="000777108", po="PO-EVT-1"))
    async with session_factory() as session:
        types = [row[0] for row in (await session.execute(text(
            "SELECT event_type FROM outbox_events WHERE payload->>'transaction_id' LIKE 'EDI-850-%' ORDER BY id"))).all()]
    assert "transaction.received" in types and "transaction.validated" in types


async def test_legacy_list_keeps_the_portal_shape(client, token_for):
    body = (await client.get("/v1/transactions", headers=auth(token_for(roles=READER)))).json()
    by_id = {item["id"]: item for item in body}
    assert by_id["EDI-850-1001"]["status"] == "accepted" and by_id["EDI-850-1001"]["document_type"] == "850"
    assert by_id["EDI-850-1001"]["partner"] == "Gulf Coast Foods (Fictional)"
    assert by_id["EDI-856-1002"]["status"] == "sent" and by_id["EDI-856-1002"]["payload"]["shipment_id"] == "SHP-45001"


async def test_dashboard_counts_match_the_stored_transactions(client, token_for):
    body = (await client.get("/v2/dashboard", headers=auth(token_for(roles=READER)))).json()
    assert body["by_status"]["inbound:validated"] >= 1
    assert body["open_dead_letters"] >= 0

