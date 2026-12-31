"""Controlled documents: keyword search, lifecycle (draft, published, archived), role limits, versions, the search
audit, outbox events, and the legacy /v1 contract. Real PostgreSQL with full-text search."""
from sqlalchemy import text

from tests.conftest import auth

CSR = ("customer_service_representative",)
MANAGER = ("commercial_manager",)
CURATOR = ("knowledge_administrator",)
REFUND_DOC = "POL-REFUNDS-002"
DELIVERY_DOC = "POL-DELIVERY-003"
SHIPPING_DOC = "POL-SHIPPING-001"


def _ids(results):
    return [r["document_id"] for r in results]


def _draft(**overrides):
    body = {"id": "SOP-TEST-900", "title": "Pallet label standard", "kind": "sop", "allowed_roles": ["customer_service_representative"],
            "content": "Every pallet carries a label with the lot number and the best-before date for traceability."}
    body.update(overrides)
    return body


async def test_keyword_search_ranks_the_matching_policy_first(client, token_for):
    response = await client.post("/v2/search", json={"query": "delivery compensation approval"}, headers=auth(token_for(roles=CSR)))
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "postgres_full_text"
    assert body["results"][0]["document_id"] == DELIVERY_DOC
    assert body["results"][0]["citation"] == f"{DELIVERY_DOC}@3.0"
    assert "<b>" in body["results"][0]["excerpt"]


async def test_role_filter_removes_unreadable_documents_before_ranking(client, token_for):
    as_csr = await client.post("/v2/search", json={"query": "refund approval credit"}, headers=auth(token_for(roles=CSR)))
    assert REFUND_DOC not in _ids(as_csr.json()["results"])
    as_manager = await client.post("/v2/search", json={"query": "refund approval credit"}, headers=auth(token_for(roles=MANAGER)))
    assert REFUND_DOC in _ids(as_manager.json()["results"])


async def test_question_with_no_matching_words_returns_nothing(client, token_for):
    response = await client.post("/v2/search", json={"query": "zebra xylophone"}, headers=auth(token_for(roles=CSR)))
    assert response.status_code == 200 and response.json()["results"] == []


async def test_document_outside_roles_reads_as_not_found(client, token_for):
    hidden = await client.get(f"/v2/documents/{REFUND_DOC}", headers=auth(token_for(roles=CSR)))
    assert hidden.status_code == 404
    shown = await client.get(f"/v2/documents/{REFUND_DOC}", headers=auth(token_for(roles=MANAGER)))
    assert shown.status_code == 200 and shown.json()["versions"][0]["version"] == "2.1"


async def test_only_curators_write_documents(client, token_for):
    assert (await client.post("/v2/documents", json=_draft(), headers=auth(token_for(roles=CSR)))).status_code == 403
    created = await client.post("/v2/documents", json=_draft(), headers=auth(token_for(roles=CURATOR)))
    assert created.status_code == 201 and created.json()["status"] == "draft"


async def test_draft_is_invisible_until_published_then_archived_disappears(client, token_for):
    curator = auth(token_for(roles=CURATOR, subject="kim"))
    reader = auth(token_for(roles=CSR))
    await client.post("/v2/documents", json=_draft(), headers=curator)
    assert "SOP-TEST-900" not in _ids((await client.post("/v2/search", json={"query": "pallet label lot"}, headers=reader)).json()["results"])
    assert (await client.get("/v2/documents/SOP-TEST-900", headers=reader)).status_code == 404
    published = await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    assert published.status_code == 200 and published.json()["status"] == "published"
    assert "SOP-TEST-900" in _ids((await client.post("/v2/search", json={"query": "pallet label lot"}, headers=reader)).json()["results"])
    archived = await client.post("/v2/documents/SOP-TEST-900/archive", headers=curator)
    assert archived.json()["status"] == "archived"
    assert "SOP-TEST-900" not in _ids((await client.post("/v2/search", json={"query": "pallet label lot"}, headers=reader)).json()["results"])


async def test_publish_and_archive_follow_the_lifecycle(client, token_for):
    curator = auth(token_for(roles=CURATOR))
    await client.post("/v2/documents", json=_draft(), headers=curator)
    assert (await client.post("/v2/documents/SOP-TEST-900/archive", headers=curator)).status_code == 409
    await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    again = await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "invalid_transition"


async def test_revision_creates_a_version_and_changes_the_search_index(client, token_for):
    curator = auth(token_for(roles=CURATOR, subject="kim"))
    reader = auth(token_for(roles=CSR))
    await client.post("/v2/documents", json=_draft(), headers=curator)
    await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    revised = await client.put("/v2/documents/SOP-TEST-900", json={
        "title": "Pallet label standard", "allowed_roles": ["customer_service_representative"],
        "content": "Every pallet carries a barcode with the supplier reference and the weight in kilograms for receiving.",
    }, headers=curator)
    assert revised.status_code == 200 and revised.json()["version"] == "1.1"
    assert "SOP-TEST-900" not in _ids((await client.post("/v2/search", json={"query": "best-before traceability"}, headers=reader)).json()["results"])
    new = await client.post("/v2/search", json={"query": "barcode supplier reference"}, headers=reader)
    assert new.json()["results"][0]["citation"] == "SOP-TEST-900@1.1"
    detail = (await client.get("/v2/documents/SOP-TEST-900", headers=curator)).json()
    assert [v["version"] for v in detail["versions"]] == ["1.0", "1.1"]


async def test_archived_document_cannot_be_revised(client, token_for):
    curator = auth(token_for(roles=CURATOR))
    await client.post("/v2/documents", json=_draft(), headers=curator)
    await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    await client.post("/v2/documents/SOP-TEST-900/archive", headers=curator)
    response = await client.put("/v2/documents/SOP-TEST-900", json={"title": "Pallet label standard", "allowed_roles": ["warehouse_operator"],
                                                                     "content": "A change to an archived procedure that must be refused."}, headers=curator)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "document_archived"


async def test_lifecycle_writes_outbox_events_for_webhooks(client, token_for, session_factory):
    curator = auth(token_for(roles=CURATOR))
    await client.post("/v2/documents", json=_draft(), headers=curator)
    await client.post("/v2/documents/SOP-TEST-900/publish", headers=curator)
    async with session_factory() as session:
        types = [row[0] for row in (await session.execute(text(
            "SELECT event_type FROM outbox_events WHERE payload->>'document_id' = 'SOP-TEST-900' ORDER BY id"))).all()]
    assert types == ["document.created", "document.published"]


async def test_query_log_records_the_documents_returned_and_is_curator_only(client, token_for):
    await client.post("/v2/search", json={"query": "delivery compensation approval"}, headers=auth(token_for(roles=CSR, subject="chris")))
    assert (await client.get("/v2/query-log", headers=auth(token_for(roles=CSR)))).status_code == 403
    log = (await client.get("/v2/query-log", headers=auth(token_for(roles=CURATOR)))).json()
    assert DELIVERY_DOC in log["items"][0]["hit_document_ids"]


async def test_legacy_search_keeps_the_portal_visibility_rules(client, token_for):
    refund = await client.post("/v1/search", json={"query": "refund approval", "role": "commercial_manager"}, headers=auth(token_for(roles=MANAGER)))
    assert REFUND_DOC in {r["document_id"] for r in refund.json()["results"]}
    hidden = await client.post("/v1/search", json={"query": "refund approval", "role": "customer_service"}, headers=auth(token_for(roles=CSR)))
    assert REFUND_DOC not in {r["document_id"] for r in hidden.json()["results"]}
    shipping = await client.post("/v1/search", json={"query": "shipment delayed ETA", "role": "operations"},
                                 headers=auth(token_for(roles=("warehouse_operator",))))
    first = next(r for r in shipping.json()["results"] if r["document_id"] == SHIPPING_DOC)
    assert set(first) == {"document_id", "title", "version", "excerpt", "score", "citation"}
    assert first["excerpt"].startswith("When a shipment is delayed")


async def test_legacy_document_list_matches_legacy_roles(client, token_for):
    body = (await client.get("/v1/documents?role=operations", headers=auth(token_for(roles=("warehouse_operator",))))).json()
    golden = {DELIVERY_DOC, REFUND_DOC, SHIPPING_DOC}
    assert golden & {item["id"] for item in body} == {SHIPPING_DOC}
    assert next(item for item in body if item["id"] == SHIPPING_DOC) == {"id": SHIPPING_DOC, "title": "Shipping Exception Playbook", "version": "1.4"}


async def test_legacy_role_must_be_carried_by_the_token(client, token_for):
    response = await client.post("/v1/search", json={"query": "refund approval", "role": "commercial_manager"},
                                 headers=auth(token_for(roles=("executive_viewer",))))
    assert response.status_code == 403


async def test_token_without_a_knowledge_role_is_refused(client, token_for):
    response = await client.post("/v2/search", json={"query": "delivery compensation"}, headers=auth(token_for(roles=("guest_user",))))
    assert response.status_code == 403
