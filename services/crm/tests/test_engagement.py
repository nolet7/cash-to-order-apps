"""Opportunities, case attachments, segment summary and contacts, against real PostgreSQL through the API."""
import base64
import hashlib
from datetime import date, timedelta

CSR = ("customer_service_representative",)
MANAGER = ("commercial_manager",)


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _case(client, token) -> str:
    response = await client.post("/v2/cases", json={"customer_id": "CUST-2005", "order_id": "ORD-10246",
                                                    "subject": "Short shipment on second line", "priority": "high"}, headers=auth(token))
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_opportunity_moves_through_open_stages_and_ends_at_won(client, token_for):
    manager = token_for(roles=MANAGER, subject="mia-opp")
    created = await client.post("/v2/opportunities", json={"customer_id": "CUST-2005", "name": "Annual sugar supply agreement",
                                                          "amount": "125000.00", "expected_close": (date.today() + timedelta(days=90)).isoformat()},
                                headers=auth(manager))
    assert created.status_code == 201, created.text
    opp = created.json()
    assert opp["stage"] == "prospecting" and opp["probability"] == 10 and opp["is_open"] is True

    moved = await client.post(f"/v2/opportunities/{opp['id']}/stage", json={"stage": "proposal"}, headers=auth(manager))
    assert moved.json()["probability"] == 50
    same = await client.post(f"/v2/opportunities/{opp['id']}/stage", json={"stage": "proposal"}, headers=auth(manager))
    assert same.status_code == 409
    won = await client.post(f"/v2/opportunities/{opp['id']}/stage", json={"stage": "won"}, headers=auth(manager))
    assert won.json()["probability"] == 100 and won.json()["is_open"] is False
    final = await client.post(f"/v2/opportunities/{opp['id']}/stage", json={"stage": "lost"}, headers=auth(manager))
    assert final.status_code == 409 and final.json()["detail"]["code"] == "invalid_transition"


async def test_opportunity_validation_and_role_rules(client, token_for):
    manager = token_for(roles=MANAGER, subject="mia-opp2")
    csr = token_for(roles=CSR, subject="chris-opp")
    past = await client.post("/v2/opportunities", json={"customer_id": "CUST-2005", "name": "Past close date test",
                                                       "amount": "100.00", "expected_close": "2020-01-01"}, headers=auth(manager))
    assert past.status_code == 422 and past.json()["detail"]["code"] == "invalid_close_date"
    denied = await client.post("/v2/opportunities", json={"customer_id": "CUST-2005", "name": "Denied for service staff",
                                                         "amount": "100.00", "expected_close": "2030-01-01"}, headers=auth(csr))
    assert denied.status_code == 403


async def test_opportunities_list_filters_by_stage(client, token_for):
    manager = token_for(roles=MANAGER, subject="mia-opp3")
    await client.post("/v2/opportunities", json={"customer_id": "CUST-2005", "name": "Filter target deal", "amount": "5000.00",
                                                 "expected_close": "2030-01-01"}, headers=auth(manager))
    listed = (await client.get("/v2/opportunities?stage=prospecting", headers=auth(manager))).json()
    assert listed["total"] >= 1 and all(row["stage"] == "prospecting" for row in listed["items"])


async def test_attachment_round_trips_with_checksum_and_is_listed_on_the_case(client, token_for):
    csr = token_for(roles=CSR, subject="chris-att")
    case_id = await _case(client, csr)
    content = b"Delivery note: 12 pallets short on line 2.\n"
    body = {"filename": "delivery-note.txt", "content_type": "text/plain", "content_base64": base64.b64encode(content).decode()}
    created = await client.post(f"/v2/cases/{case_id}/attachments", json=body, headers=auth(csr))
    assert created.status_code == 201, created.text
    assert created.json()["sha256"] == hashlib.sha256(content).hexdigest()
    listed = (await client.get(f"/v2/cases/{case_id}/attachments", headers=auth(csr))).json()["items"]
    assert [a["filename"] for a in listed] == ["delivery-note.txt"]
    downloaded = await client.get(f"/v2/attachments/{created.json()['id']}/content", headers=auth(csr))
    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert downloaded.headers["content-type"].startswith("text/plain")


async def test_attachment_rejects_unsupported_types_bad_encoding_and_oversize(client, token_for):
    csr = token_for(roles=CSR, subject="chris-att2")
    case_id = await _case(client, csr)
    exe = {"filename": "payload.exe", "content_type": "application/x-msdownload", "content_base64": base64.b64encode(b"MZ").decode()}
    assert (await client.post(f"/v2/cases/{case_id}/attachments", json=exe, headers=auth(csr))).json()["detail"]["code"] == "unsupported_type"
    bad = {"filename": "bad.txt", "content_type": "text/plain", "content_base64": "%%%%"}
    assert (await client.post(f"/v2/cases/{case_id}/attachments", json=bad, headers=auth(csr))).status_code == 422
    big = {"filename": "big.txt", "content_type": "text/plain", "content_base64": base64.b64encode(b"x" * (2 * 1024 * 1024 + 1)).decode()}
    assert (await client.post(f"/v2/cases/{case_id}/attachments", json=big, headers=auth(csr))).json()["detail"]["code"] == "attachment_too_large"


async def test_segments_and_contacts_are_readable(client, token_for):
    csr = token_for(roles=CSR, subject="chris-seg")
    segments = (await client.get("/v2/segments", headers=auth(csr))).json()["items"]
    assert segments and all({"segment", "tier", "customers", "open_cases", "weighted_pipeline"} <= set(s) for s in segments)
    contacts = (await client.get("/v2/contacts?customer_id=CUST-2005", headers=auth(csr))).json()["items"]
    assert contacts and all(c["customer_id"] == "CUST-2005" for c in contacts)
    one = (await client.get(f"/v2/contacts/{contacts[0]['id']}", headers=auth(csr))).json()
    assert one["id"] == contacts[0]["id"]
