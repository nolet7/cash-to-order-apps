"""Document governance against real PostgreSQL: corpus, submission and approval, supersession, originals, sync and freshness."""
import base64
import hashlib
from datetime import date, datetime, timedelta, timezone

from knowledge.originals import make_docx, make_pdf

CURATOR = ("knowledge_administrator",)
SALES = ("sales_representative",)


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _draft(client, curator: str, document_id: str, roles=("sales_representative",)) -> dict:
    body = {"id": document_id, "title": f"Draft {document_id}", "kind": "policy", "allowed_roles": list(roles),
            "content": "A draft created by a test to exercise the approval workflow in the governance suite.", "department": "Sales"}
    response = await client.post("/v2/documents", json=body, headers=auth(curator))
    assert response.status_code == 201, response.text
    return response.json()


async def test_corpus_has_at_least_one_hundred_documents_with_superseded_and_expired_versions(client, token_for):
    curator = token_for(roles=CURATOR, subject="kim-kb")
    listed = (await client.get("/v2/documents?page_size=100", headers=auth(curator))).json()
    assert listed["total"] >= 100
    archived = (await client.get("/v2/documents?status=archived&page_size=100", headers=auth(curator))).json()["items"]
    assert any(d["superseded_by"] for d in archived)
    expired = (await client.get("/v2/documents?effective=expired&page_size=100", headers=auth(curator))).json()["items"]
    assert expired and all(d["effective_until"] < date.today().isoformat() for d in expired)


async def test_non_curators_do_not_see_superseded_documents(client, token_for):
    sales = token_for(roles=SALES, subject="sam-kb")
    listed = (await client.get("/v2/documents?page_size=100", headers=auth(sales))).json()["items"]
    assert all(d["status"] == "published" for d in listed)


async def test_the_submitter_cannot_publish_their_own_document(client, token_for):
    first = token_for(roles=CURATOR, subject="kim-one")
    second = token_for(roles=CURATOR, subject="lee-two")
    await _draft(client, first, "KB-GOV-01")
    assert (await client.post("/v2/documents/KB-GOV-01/submit", headers=auth(first))).json()["status"] == "pending_approval"
    refused = await client.post("/v2/documents/KB-GOV-01/publish", headers=auth(first))
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "segregation_of_duties"
    published = await client.post("/v2/documents/KB-GOV-01/publish", headers=auth(second))
    assert published.status_code == 200 and published.json()["status"] == "published"


async def test_supersession_archives_the_old_document_and_links_its_successor(client, token_for):
    curator = token_for(roles=CURATOR, subject="kim-sup")
    await _draft(client, curator, "KB-GOV-02")
    await client.post("/v2/documents/KB-GOV-02/publish", headers=auth(curator))
    await _draft(client, curator, "KB-GOV-03")
    await client.post("/v2/documents/KB-GOV-03/publish", headers=auth(curator))
    done = await client.post("/v2/documents/KB-GOV-02/supersede", json={"successor_id": "KB-GOV-03"}, headers=auth(curator))
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "archived" and done.json()["superseded_by"] == "KB-GOV-03"
    assert done.json()["effective_until"] <= date.today().isoformat()


async def test_pdf_and_docx_originals_download_with_checksum_and_respect_access(client, token_for):
    service_rep = token_for(roles=("customer_service_representative",), subject="chris-orig")
    listed = (await client.get("/v2/documents?kind=policy&page_size=100", headers=auth(service_rep))).json()["items"]
    originals = [d for d in listed if d["has_original"] and d["id"].startswith("KB-CMP")]
    assert len(originals) >= 2
    downloads = [await client.get(f"/v2/documents/{d['id']}/original", headers=auth(service_rep)) for d in originals[:2]]
    kinds = {b"%PDF": "pdf", b"PK\x03\x04": "docx"}
    found = {next((kind for magic, kind in kinds.items() if r.content.startswith(magic)), None) for r in downloads}
    assert found == {"pdf", "docx"}, "both PDF and DOCX originals must be stored and served"
    for download in downloads:
        assert download.status_code == 200
        assert download.headers["x-content-sha256"] == hashlib.sha256(download.content).hexdigest()

    admin = token_for(roles=("enterprise_administrator",), subject="ada-r")
    restricted = next(d for d in (await client.get("/v2/documents?page_size=100", headers=auth(admin))).json()["items"]
                      if d["id"].startswith("KB-FAM"))
    sales = token_for(roles=SALES, subject="sam-orig")
    refused = await client.get(f"/v2/documents/{restricted['id']}/original", headers=auth(sales))
    assert refused.status_code == 404


async def test_original_upload_accepts_docx_and_rejects_mismatched_content(client, token_for):
    curator = token_for(roles=CURATOR, subject="kim-up")
    await _draft(client, curator, "KB-GOV-04")
    docx = make_docx("Upload test", "A DOCX uploaded by the governance test.")
    body = {"filename": "upload-test.docx", "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "content_base64": base64.b64encode(docx).decode()}
    stored = await client.put("/v2/documents/KB-GOV-04/original", json=body, headers=auth(curator))
    assert stored.status_code == 200, stored.text
    assert stored.json()["original"]["sha256"] == hashlib.sha256(docx).hexdigest()
    fake_pdf = {"filename": "fake.pdf", "content_type": "application/pdf", "content_base64": base64.b64encode(b"not a pdf").decode()}
    mismatch = await client.put("/v2/documents/KB-GOV-04/original", json=fake_pdf, headers=auth(curator))
    assert mismatch.status_code == 422 and mismatch.json()["detail"]["code"] == "type_mismatch"
    image = {"filename": "scan.png", "content_type": "image/png", "content_base64": base64.b64encode(b"\x89PNG").decode()}
    assert (await client.put("/v2/documents/KB-GOV-04/original", json=image, headers=auth(curator))).json()["detail"]["code"] == "unsupported_type"


async def test_incremental_sync_pages_through_changes_without_repeats(client, token_for):
    curator = token_for(roles=CURATOR, subject="kim-sync")
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    seen, cursor, pages = [], None, 0
    while True:
        params = {"since": since, "limit": 40}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get("/v2/documents/changes", params=params, headers=auth(curator))).json()
        seen.extend(item["id"] for item in page["items"])
        pages += 1
        cursor = page["next_cursor"]
        if not cursor or pages > 20:
            break
    assert len(seen) == len(set(seen)), "a page repeated a document"
    assert len(seen) >= 100
    assert pages >= 3


async def test_libraries_and_permissions_are_exposed(client, token_for):
    service_rep = token_for(roles=("customer_service_representative",), subject="chris-lib")
    libraries = (await client.get("/v2/libraries", headers=auth(service_rep))).json()["items"]
    assert libraries and all(lib["documents"] == sum(lib["folders"].values()) for lib in libraries)
    permissions = (await client.get("/v2/documents/KB-CMP-01/permissions", headers=auth(service_rep))).json()
    assert permissions["department"] == "Customer Service"
    assert "sales_representative" not in permissions["allowed_roles"]
    assert permissions["effective_from"] is not None
    sales = token_for(roles=SALES, subject="sam-lib")
    assert (await client.get("/v2/documents/KB-CMP-01/permissions", headers=auth(sales))).status_code == 404


async def test_the_document_has_its_own_listing_filter_by_department(client, token_for):
    curator = token_for(roles=CURATOR, subject="kim-dep")
    listed = (await client.get("/v2/documents?department=Finance&page_size=100", headers=auth(curator))).json()["items"]
    assert listed and all(d["department"] == "Finance" for d in listed)


async def test_pdf_builder_output_is_a_well_formed_file(client):
    data = make_pdf("Builder check", "A short body used to check the PDF writer.")
    assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
    assert b"startxref" in data
