"""Controlled documents, role-filtered retrieval, curation, the answer audit, and the legacy /v1 contract.
Real PostgreSQL with pgvector; no mocks of retrieval."""
import pytest

from knowledge.embedding import MAX_CHUNK_WORDS, chunk, embed, tokens
from tests.conftest import auth

CSR = ("customer_service_representative",)
MANAGER = ("commercial_manager",)
CURATOR = ("knowledge_administrator",)
REFUND_DOC = "POL-REFUNDS-002"
DELIVERY_DOC = "POL-DELIVERY-003"
SHIPPING_DOC = "POL-SHIPPING-001"


def _ids(results):
    return [r["document_id"] for r in results]


def test_embeddings_are_deterministic_and_unit_length():
    first = embed("Delivery compensation requires approval")
    second = embed("Delivery compensation requires approval")
    assert first == second
    assert abs(sum(v * v for v in first) - 1.0) < 1e-9


def test_stopwords_and_suffixes_do_not_split_one_idea():
    assert tokens("The approvals are required") == tokens("approval required")


def test_chunks_keep_whole_sentences_and_respect_the_size_limit():
    text = " ".join(f"Sentence number {i} says something about freight." for i in range(40))
    passages = chunk(text)
    assert len(passages) > 1
    assert all(p.endswith(".") for p in passages)
    assert all(len(p.split()) <= MAX_CHUNK_WORDS + 10 for p in passages)


async def test_search_ranks_the_matching_policy_first(client, token_for):
    response = await client.post("/v2/search", json={"query": "delivery compensation approval"}, headers=auth(token_for(roles=CSR)))
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "hashed_term_cosine_pgvector"
    assert body["results"][0]["document_id"] == DELIVERY_DOC
    assert body["results"][0]["citation"] == f"{DELIVERY_DOC}@3.0"


async def test_role_filter_removes_unreadable_passages_before_ranking(client, token_for):
    as_csr = await client.post("/v2/search", json={"query": "refund approval credit"}, headers=auth(token_for(roles=CSR)))
    assert REFUND_DOC not in _ids(as_csr.json()["results"])
    as_manager = await client.post("/v2/search", json={"query": "refund approval credit"}, headers=auth(token_for(roles=MANAGER)))
    assert REFUND_DOC in _ids(as_manager.json()["results"])


async def test_question_with_no_meaningful_terms_is_refused(client, token_for):
    response = await client.post("/v2/search", json={"query": "the and of"}, headers=auth(token_for(roles=CSR)))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "query_has_no_terms"


async def test_ask_answers_with_citation_or_says_nothing_is_visible(client, token_for):
    answered = await client.post("/v2/ask", json={"question": "How is compensation approved?"}, headers=auth(token_for(roles=CSR)))
    body = answered.json()
    assert body["method"] == "extractive"
    assert body["answer"] and body["citations"][0]["document_id"] == "POL-COMP-009"
    refused = await client.post("/v2/ask", json={"question": "refund approval SOP"}, headers=auth(token_for(roles=("sales_representative",))))
    assert refused.json()["answer"] is None
    assert refused.json()["citations"] == []
    partial = await client.post("/v2/ask", json={"question": "What is the refund approval rule?"}, headers=auth(token_for(roles=CSR)))
    assert partial.json()["answer"] is None


async def test_document_outside_roles_reads_as_not_found(client, token_for):
    hidden = await client.get(f"/v2/documents/{REFUND_DOC}", headers=auth(token_for(roles=CSR)))
    assert hidden.status_code == 404
    shown = await client.get(f"/v2/documents/{REFUND_DOC}", headers=auth(token_for(roles=MANAGER)))
    assert shown.status_code == 200
    assert shown.json()["versions"][0]["version"] == "2.1"


async def test_curator_sees_whole_library_but_search_stays_role_limited(client, token_for):
    curator = token_for(roles=CURATOR)
    listed = await client.get("/v2/documents?page_size=100", headers=auth(curator))
    assert REFUND_DOC in {item["id"] for item in listed.json()["items"]}
    search = await client.post("/v2/search", json={"query": "refund approval credit"}, headers=auth(curator))
    assert REFUND_DOC not in _ids(search.json()["results"])


async def test_only_curators_write_documents(client, token_for):
    body = {"id": "SOP-TEST-900", "title": "Test procedure for access", "kind": "sop", "allowed_roles": ["customer_service_representative"],
            "content": "Use this test procedure to check access rules for writing documents."}
    denied = await client.post("/v2/documents", json=body, headers=auth(token_for(roles=CSR)))
    assert denied.status_code == 403
    created = await client.post("/v2/documents", json=body, headers=auth(token_for(roles=CURATOR)))
    assert created.status_code == 201


async def test_revision_creates_a_version_and_replaces_passages(client, token_for):
    curator = auth(token_for(roles=CURATOR, username="kim.knowledge"))
    await client.post("/v2/documents", json={
        "id": "SOP-TEST-901", "title": "Pallet label standard", "kind": "sop", "allowed_roles": ["warehouse_operator"],
        "content": "Every pallet carries a label with the lot number and the best-before date.",
    }, headers=curator)
    before = await client.post("/v2/search", json={"query": "pallet label lot number"}, headers=auth(token_for(roles=("warehouse_operator",))))
    assert "SOP-TEST-901" in _ids(before.json()["results"])
    revised = await client.put("/v2/documents/SOP-TEST-901", json={
        "title": "Pallet label standard", "allowed_roles": ["warehouse_operator"],
        "content": "Every pallet carries a barcode with the supplier reference and the weight in kilograms.",
    }, headers=curator)
    assert revised.status_code == 200 and revised.json()["version"] == "1.1"
    old_terms = await client.post("/v2/search", json={"query": "lot number best-before"}, headers=auth(token_for(roles=("warehouse_operator",))))
    assert "SOP-TEST-901" not in _ids(old_terms.json()["results"])
    new_terms = await client.post("/v2/search", json={"query": "barcode supplier reference"}, headers=auth(token_for(roles=("warehouse_operator",))))
    assert new_terms.json()["results"][0]["citation"] == "SOP-TEST-901@1.1"
    detail = (await client.get("/v2/documents/SOP-TEST-901", headers=curator)).json()
    assert [v["version"] for v in detail["versions"]] == ["1.0", "1.1"]


async def test_retired_document_leaves_the_library_and_search(client, token_for):
    curator = token_for(roles=CURATOR, username="kim.knowledge")
    retired = await client.post(f"/v2/documents/{SHIPPING_DOC}/retire", headers=auth(curator))
    assert retired.status_code == 200 and retired.json()["status"] == "retired"
    search = await client.post("/v2/search", json={"query": "shipment delayed carrier event ETA"}, headers=auth(token_for(roles=("transportation_planner",))))
    assert SHIPPING_DOC not in _ids(search.json()["results"])
    listed = await client.get("/v2/documents?page_size=100", headers=auth(token_for(roles=CURATOR)))
    assert SHIPPING_DOC not in {item["id"] for item in listed.json()["items"]}


async def test_query_log_records_hits_and_is_curator_only(client, token_for):
    await client.post("/v2/search", json={"query": "delivery compensation approval"}, headers=auth(token_for(roles=CSR, username="chris.service")))
    denied = await client.get("/v2/query-log", headers=auth(token_for(roles=CSR)))
    assert denied.status_code == 403
    log = (await client.get("/v2/query-log", headers=auth(token_for(roles=CURATOR)))).json()
    entry = log["items"][0]
    assert entry["actor"] == "chris.service"
    assert DELIVERY_DOC in entry["hit_document_ids"]


async def test_legacy_search_keeps_the_portal_visibility_rules(client, token_for):
    manager = token_for(roles=MANAGER)
    refund = await client.post("/v1/search", json={"query": "refund approval", "role": "commercial_manager"}, headers=auth(manager))
    assert REFUND_DOC in {r["document_id"] for r in refund.json()["results"]}
    csr = token_for(roles=CSR)
    hidden = await client.post("/v1/search", json={"query": "refund approval", "role": "customer_service"}, headers=auth(csr))
    assert REFUND_DOC not in {r["document_id"] for r in hidden.json()["results"]}
    shipping = await client.post("/v1/search", json={"query": "shipment delayed ETA", "role": "operations"},
                                 headers=auth(token_for(roles=("warehouse_operator",))))
    results = shipping.json()["results"]
    assert SHIPPING_DOC in {r["document_id"] for r in results}
    first = next(r for r in results if r["document_id"] == SHIPPING_DOC)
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
