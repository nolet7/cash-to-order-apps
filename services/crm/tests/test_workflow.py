"""Customer and case workflow against real PostgreSQL: cases, SLA, escalation, compensation approval,
segregation of duties, idempotent requests, ERP credit-note execution, roles and tenancy."""
from datetime import datetime, timezone

import pytest

from c2o_common.events import EventEnvelope
from crm import events as crm_events
from crm.service import DomainError
from tests.conftest import TEST_TENANT, auth

CSR = ("customer_service_representative",)
MANAGER = ("commercial_manager",)
READERS = ("executive_viewer",)
REASON = "Late delivery beyond the committed window"
GOLDEN_CASE = "CASE-7001"


def _comp_body(**overrides):
    body = {"amount": "125.00", "reason": REASON, "policy_reference": "POL-DELIVERY-003"}
    body.update(overrides)
    return body


async def _open_case(client, token: str, priority: str = "medium") -> str:
    response = await client.post(
        "/v2/cases",
        json={"customer_id": "CUST-2005", "order_id": "ORD-10246", "subject": "Short shipment on second line", "priority": priority},
        headers=auth(token),
    )
    assert response.status_code == 201
    return response.json()["id"]


async def test_golden_seed_matches_legacy_identifiers(client, token_for):
    body = (await client.get(f"/v2/cases/{GOLDEN_CASE}", headers=auth(token_for(roles=READERS)))).json()
    assert body["case"]["customer_id"] == "CUST-2005"
    assert body["case"]["order_id"] == "ORD-10245"
    assert body["case"]["status"] == "open" and body["case"]["priority"] == "high"


async def test_create_case_sets_sla_from_priority(client, token_for):
    response = await client.post(
        "/v2/cases",
        json={"customer_id": "CUST-2005", "order_id": "ORD-10246", "subject": "Short shipment on second line", "priority": "high"},
        headers=auth(token_for(roles=CSR, username="chris.service")),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"].startswith("CASE-")
    opened = datetime.fromisoformat(str(body["opened_at"]))
    due = datetime.fromisoformat(str(body["sla_due_at"]))
    assert (due - opened).total_seconds() == 4 * 3600


async def test_case_cannot_be_reopened_after_resolution(client, token_for):
    csr = auth(token_for(roles=CSR, username="chris.service"))
    resolved = await client.post(f"/v2/cases/{GOLDEN_CASE}/status", json={"status": "resolved", "resolution": "Credit agreed and delivered"}, headers=csr)
    assert resolved.status_code == 200
    again = await client.post(f"/v2/cases/{GOLDEN_CASE}/status", json={"status": "open"}, headers=csr)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "invalid_transition"


async def test_resolution_text_is_required(client, token_for):
    response = await client.post(f"/v2/cases/{GOLDEN_CASE}/status", json={"status": "resolved"}, headers=auth(token_for(roles=CSR)))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "resolution_required"


async def test_satisfaction_only_after_resolution(client, token_for):
    csr = auth(token_for(roles=CSR, username="chris.service"))
    case_id = await _open_case(client, token_for(roles=CSR, username="chris.service"))
    early = await client.post(f"/v2/cases/{case_id}/satisfaction", json={"score": 5}, headers=csr)
    assert early.status_code == 409
    await client.post(f"/v2/cases/{case_id}/status", json={"status": "resolved", "resolution": "Delivery confirmed by customer"}, headers=csr)
    ok = await client.post(f"/v2/cases/{case_id}/satisfaction", json={"score": 4, "comment": "Quick answer"}, headers=csr)
    assert ok.status_code == 200 and ok.json()["satisfaction"] == 4


async def test_escalation_raises_priority_and_records_timeline(client, token_for):
    csr_token = token_for(roles=CSR, username="chris.service")
    case_id = await _open_case(client, csr_token, priority="low")
    response = await client.post(f"/v2/cases/{case_id}/escalate", json={"reason": "Customer threatens to switch supplier"}, headers=auth(csr_token))
    assert response.status_code == 200
    body = response.json()
    assert body["escalated"] is True and body["priority"] == "high"
    detail = (await client.get(f"/v2/cases/{case_id}", headers=auth(token_for(roles=READERS)))).json()
    assert [event["event_type"] for event in detail["events"]][-1] == "escalated"


async def test_compensation_is_requested_then_approved_by_another_person(client, token_for):
    requester = token_for(roles=CSR, subject="csr-1", username="chris.service")
    approver = token_for(roles=MANAGER, subject="mgr-1", username="mia.manager")
    case_id = await _open_case(client, requester)
    created = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(),
                                headers={**auth(requester), "Idempotency-Key": "req-0001"})
    assert created.status_code == 201
    assert created.json()["status"] == "requested"
    comp_id = created.json()["id"]
    decided = await client.post(f"/v2/compensation-requests/{comp_id}/approve", json={"note": "Within policy"}, headers=auth(approver))
    assert decided.status_code == 200 and decided.json()["status"] == "approved"


async def test_requester_cannot_approve_own_compensation(client, token_for):
    same_person = token_for(roles=("customer_service_representative", "commercial_manager"), subject="both-1", username="both.person")
    case_id = await _open_case(client, same_person)
    created = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(),
                                headers={**auth(same_person), "Idempotency-Key": "req-seg-1"})
    comp_id = created.json()["id"]
    decided = await client.post(f"/v2/compensation-requests/{comp_id}/approve", json={}, headers=auth(same_person))
    assert decided.status_code == 403
    assert decided.json()["detail"]["code"] == "segregation_of_duties"


async def test_compensation_request_is_idempotent_per_key(client, token_for):
    csr = token_for(roles=CSR, username="chris.service")
    case_id = await _open_case(client, csr)
    headers = {**auth(csr), "Idempotency-Key": "req-idem-1"}
    first = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(), headers=headers)
    second = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(), headers=headers)
    assert first.json()["id"] == second.json()["id"]


async def test_only_one_compensation_can_be_pending_per_case(client, token_for):
    csr = token_for(roles=CSR, username="chris.service")
    case_id = await _open_case(client, csr)
    await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(), headers={**auth(csr), "Idempotency-Key": "req-pend-1"})
    second = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(), headers={**auth(csr), "Idempotency-Key": "req-pend-2"})
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "already_pending"


async def test_amount_above_cap_needs_finance_review(client, token_for):
    csr = token_for(roles=CSR, username="chris.service")
    case_id = await _open_case(client, csr)
    response = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(amount="25000.00"),
                                 headers={**auth(csr), "Idempotency-Key": "req-cap-1"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "above_cap"


async def test_erp_credit_note_executes_approved_compensation_once(client, token_for, session_factory):
    csr = token_for(roles=CSR, username="chris.service")
    approver = token_for(roles=MANAGER, subject="mgr-2", username="mia.manager")
    case_id = await _open_case(client, csr)
    created = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(amount="80.00"),
                                headers={**auth(csr), "Idempotency-Key": "req-exec-1"})
    comp_id = created.json()["id"]
    await client.post(f"/v2/compensation-requests/{comp_id}/approve", json={}, headers=auth(approver))
    envelope = EventEnvelope(
        event_type="compensation.executed", correlation_id="erp-credit-note-1", idempotency_key=f"exec:{comp_id}",
        occurred_at=datetime.now(timezone.utc), source="erp", tenant_id=TEST_TENANT,
        payload={"compensation_request_id": comp_id, "credit_note_id": "CN-5001", "amount": "80.00"},
    )
    handler = crm_events.erp_handler(session_factory)
    await handler(envelope)
    await handler(envelope)
    body = (await client.get(f"/v2/compensation-requests/{comp_id}", headers=auth(token_for(roles=READERS)))).json()
    assert body["status"] == "executed" and body["credit_note_id"] == "CN-5001"


async def test_credit_note_amount_mismatch_is_refused(client, token_for, session_factory):
    csr = token_for(roles=CSR, username="chris.service")
    approver = token_for(roles=MANAGER, subject="mgr-3", username="mia.manager")
    case_id = await _open_case(client, csr)
    created = await client.post(f"/v2/cases/{case_id}/compensation-requests", json=_comp_body(amount="60.00"),
                                headers={**auth(csr), "Idempotency-Key": "req-mm-1"})
    comp_id = created.json()["id"]
    await client.post(f"/v2/compensation-requests/{comp_id}/approve", json={}, headers=auth(approver))
    envelope = EventEnvelope(
        event_type="compensation.executed", correlation_id="erp-credit-note-2", idempotency_key=f"exec-mm:{comp_id}",
        occurred_at=datetime.now(timezone.utc), source="erp", tenant_id=TEST_TENANT,
        payload={"compensation_request_id": comp_id, "credit_note_id": "CN-5002", "amount": "61.00"},
    )
    with pytest.raises(DomainError) as refused:
        await crm_events.erp_handler(session_factory)(envelope)
    assert refused.value.code == "amount_mismatch"
    body = (await client.get(f"/v2/compensation-requests/{comp_id}", headers=auth(token_for(roles=READERS)))).json()
    assert body["status"] == "approved"


async def test_roles_and_tenant_isolation(client, token_for):
    assert (await client.get("/v2/cases", headers=auth(token_for(roles=("sales_representative",))))).status_code == 403
    other_tenant = await client.get(f"/v2/cases/{GOLDEN_CASE}", headers=auth(token_for(tenant="lsk-eu", roles=READERS)))
    assert other_tenant.status_code == 404


async def test_case_list_pagination_and_sorting(client, token_for):
    response = await client.get("/v2/cases?page_size=5&sort=opened_at&direction=asc", headers=auth(token_for(roles=READERS)))
    body = response.json()
    assert len(body["items"]) == 5 and body["total"] >= 5
    opened = [item["opened_at"] for item in body["items"]]
    assert opened == sorted(opened)


async def test_unknown_sort_field_is_rejected(client, token_for):
    response = await client.get("/v2/cases?sort=drop_table", headers=auth(token_for(roles=READERS)))
    assert response.status_code == 422


async def test_dashboard_figures_are_consistent_with_cases(client, token_for):
    body = (await client.get("/v2/dashboard", headers=auth(token_for(roles=READERS)))).json()
    assert body["open_cases"] == sum(body["open_by_priority"].values())
    assert body["pending_compensation_approvals"] >= 1
    assert body["average_satisfaction"] is not None


async def test_customer_360_lists_contacts_and_cases(client, token_for):
    body = (await client.get("/v2/customers/CUST-2005", headers=auth(token_for(roles=READERS)))).json()
    assert body["customer"]["name"] == "Gulf Coast Foods (Fictional)"
    assert len(body["contacts"]) == 2
    assert any(case["id"] == GOLDEN_CASE for case in body["cases"])
