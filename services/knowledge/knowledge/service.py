"""Controlled document library with conventional keyword search. Callers own the transaction and commit it.

Lifecycle: a document is created as a draft, published (searchable, readable by its allowed roles), and archived
(kept for history, no longer searchable). Every revision creates a new version. Changes write outbox events for the
application's webhooks.

Access is decided by the document's allowed roles, and the search query filters on them in SQL before ranking, so a
document the caller cannot read never reaches the ranking step. A document the caller cannot read reports as not
found, so its existence is not revealed.
"""
import hashlib
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import String, and_, bindparam, func, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from knowledge.models import Document, DocumentVersion, QueryLog

MAX_TOP_K = 10
SEARCH_METHOD = "postgres_full_text"
MAX_ORIGINAL_BYTES = 5 * 1024 * 1024
ORIGINAL_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
}


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _now() -> datetime:
    return datetime.now(timezone.utc)


def visible_to(roles: frozenset[str]):
    """Documents whose allowed roles overlap the caller's roles."""
    return Document.allowed_roles.overlap(sorted(roles))


def _event(session: AsyncSession, tenant_id: str, event_type: str, document: Document) -> None:
    enqueue(session, EventEnvelope(
        event_type=event_type, correlation_id=f"doc-{document.id}-{document.version}".ljust(8, "0")[:100],
        idempotency_key=f"{event_type}:{document.id}:{document.version}:{document.status}",
        occurred_at=_now(), source="knowledge", tenant_id=tenant_id,
        payload={"document_id": document.id, "version": document.version, "status": document.status, "kind": document.kind},
    ))


async def _document(session: AsyncSession, tenant_id: str, document_id: str) -> Document | None:
    return (await session.execute(select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id))).scalar_one_or_none()


async def create_document(session: AsyncSession, *, tenant_id: str, document_id: str, title: str, kind: str, version: str = "1.0",
                          allowed_roles: list[str], content: str, actor: str, status: str = "draft", department: str = "General",
                          effective_from: date | None = None, effective_until: date | None = None) -> Document:
    if await _document(session, tenant_id, document_id) is not None:
        raise DomainError(409, "document_exists", "A document with this ID already exists")
    if effective_from and effective_until and effective_until < effective_from:
        raise DomainError(422, "invalid_period", "effective_until is before effective_from")
    now = _now()
    document = Document(id=document_id, tenant_id=tenant_id, title=title, kind=kind, version=version,
                        allowed_roles=sorted(set(allowed_roles)), content=content, status=status, updated_by=actor, updated_at=now,
                        department=department, effective_from=effective_from, effective_until=effective_until)
    session.add(document)
    session.add(DocumentVersion(tenant_id=tenant_id, document_id=document_id, version=version, content=content, changed_by=actor, changed_at=now))
    await session.flush()
    _event(session, tenant_id, "document.created", document)
    await session.flush()
    return document


async def revise_document(session: AsyncSession, *, tenant_id: str, document_id: str, title: str, allowed_roles: list[str],
                          content: str, actor: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if document.status == "archived":
        raise DomainError(409, "document_archived", "An archived document cannot be revised")
    major, minor = document.version.split(".")
    document.version = f"{major}.{int(minor) + 1}"
    document.title = title
    document.allowed_roles = sorted(set(allowed_roles))
    document.content = content
    document.updated_by = actor
    document.updated_at = _now()
    session.add(DocumentVersion(tenant_id=tenant_id, document_id=document_id, version=document.version, content=content,
                                changed_by=actor, changed_at=_now()))
    await session.flush()
    _event(session, tenant_id, "document.updated", document)
    await session.flush()
    return document


async def _transition(session: AsyncSession, *, tenant_id: str, document_id: str, allowed_from: tuple[str, ...], to: str,
                      actor: str, event_type: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if document.status not in allowed_from:
        raise DomainError(409, "invalid_transition", f"A {document.status} document cannot move to {to}")
    document.status = to
    document.updated_by = actor
    document.updated_at = _now()
    await session.flush()
    _event(session, tenant_id, event_type, document)
    await session.flush()
    return document


async def submit_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    document = await _transition(session, tenant_id=tenant_id, document_id=document_id, allowed_from=("draft",), to="pending_approval",
                                 actor=actor, event_type="document.submitted")
    document.approval_requested_by = actor
    await session.flush()
    return document


async def publish_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if document.status == "pending_approval" and document.approval_requested_by == actor:
        raise DomainError(403, "segregation_of_duties", "The person who submitted a document cannot approve it")
    if document.status == "pending_approval":
        document.approved_by = actor
        document.approved_at = _now()
    return await _transition(session, tenant_id=tenant_id, document_id=document_id, allowed_from=("draft", "pending_approval"),
                             to="published", actor=actor, event_type="document.published")


async def supersede_document(session: AsyncSession, *, tenant_id: str, document_id: str, successor_id: str, actor: str) -> Document:
    """The old document is archived and points at its successor. Its effective end is no later than today."""
    if document_id == successor_id:
        raise DomainError(422, "self_supersede", "A document cannot supersede itself")
    old = await _document(session, tenant_id, document_id)
    successor = await _document(session, tenant_id, successor_id)
    if old is None or successor is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if successor.status != "published":
        raise DomainError(409, "successor_not_published", "The successor must be published first")
    if old.status not in ("published", "archived"):
        raise DomainError(409, "invalid_transition", f"A {old.status} document cannot be superseded")
    today = _now().date()
    old.superseded_by = successor_id
    old.status = "archived"
    old.effective_until = today if old.effective_until is None or old.effective_until > today else old.effective_until
    old.updated_by = actor
    old.updated_at = _now()
    await session.flush()
    _event(session, tenant_id, "document.archived", old)
    await session.flush()
    return old


async def attach_original(session: AsyncSession, *, tenant_id: str, document_id: str, filename: str, content_type: str,
                          content: bytes, actor: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if document.status == "archived":
        raise DomainError(409, "document_archived", "An archived document cannot take a new original file")
    if content_type not in ORIGINAL_TYPES:
        raise DomainError(422, "unsupported_type", "Original files must be PDF or DOCX")
    if not content:
        raise DomainError(422, "empty_file", "The file is empty")
    if len(content) > MAX_ORIGINAL_BYTES:
        raise DomainError(422, "file_too_large", "Original files are limited to 5 MB")
    if content_type == "application/pdf" and not content.startswith(b"%PDF"):
        raise DomainError(422, "type_mismatch", "The file does not start with a PDF header")
    if content_type.endswith("document") and not content.startswith(b"PK"):
        raise DomainError(422, "type_mismatch", "The file is not a DOCX package")
    document.original_filename = filename
    document.original_content_type = content_type
    document.original_size = len(content)
    document.original_sha256 = hashlib.sha256(content).hexdigest()
    document.original_bytes = content
    document.updated_by = actor
    document.updated_at = _now()
    await session.flush()
    return document


async def archive_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    return await _transition(session, tenant_id=tenant_id, document_id=document_id, allowed_from=("published",), to="archived",
                             actor=actor, event_type="document.archived")


async def list_documents(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool, kind: str | None,
                         status: str | None, q: str | None, page: int, page_size: int, department: str | None = None,
                         effective: str | None = None) -> tuple[list[Document], int]:
    conditions: list[Any] = [Document.tenant_id == tenant_id]
    if not curator:
        conditions.append(Document.status == "published")
        conditions.append(visible_to(roles))
    elif status:
        conditions.append(Document.status == status)
    if kind:
        conditions.append(Document.kind == kind)
    if department:
        conditions.append(Document.department == department)
    today = _now().date()
    if effective == "current":
        conditions.append(or_(Document.effective_until.is_(None), Document.effective_until >= today))
    elif effective == "expired":
        conditions.append(and_(Document.effective_until.is_not(None), Document.effective_until < today))
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(Document.id.ilike(pattern), Document.title.ilike(pattern)))
    total = await session.scalar(select(func.count()).select_from(Document).where(and_(*conditions)))
    rows = (await session.execute(select(Document).where(and_(*conditions)).order_by(Document.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)


async def read_document(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool,
                        document_id: str) -> tuple[Document, list[DocumentVersion]]:
    conditions: list[Any] = [Document.id == document_id, Document.tenant_id == tenant_id]
    if not curator:
        conditions.append(Document.status == "published")
        conditions.append(visible_to(roles))
    document = (await session.execute(select(Document).where(and_(*conditions)))).scalar_one_or_none()
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    versions = list((await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == document_id)
                                           .order_by(DocumentVersion.id))).scalars())
    return document, versions


async def changes_since(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool, since: datetime,
                        after: str | None, limit: int) -> tuple[list[Document], str | None]:
    """Incremental sync: documents changed at or after ``since``, ordered by (updated_at, id). Pass the returned cursor back
    to continue. Non-curators see published documents they may read, as they do in every other listing."""
    conditions: list[Any] = [Document.tenant_id == tenant_id, Document.updated_at >= since]
    if not curator:
        conditions.append(Document.status == "published")
        conditions.append(visible_to(roles))
    if after:
        cursor_at, _, cursor_id = after.partition("|")
        cursor_time = datetime.fromisoformat(cursor_at)
        conditions.append(or_(Document.updated_at > cursor_time, and_(Document.updated_at == cursor_time, Document.id > cursor_id)))
    rows = (await session.execute(select(Document).where(and_(*conditions)).order_by(Document.updated_at, Document.id).limit(limit + 1))).scalars().all()
    page = list(rows[:limit])
    next_cursor = f"{page[-1].updated_at.isoformat()}|{page[-1].id}" if len(rows) > limit and page else None
    return page, next_cursor


async def libraries(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool) -> list[dict[str, Any]]:
    """Departmental libraries with document counts. Non-curators count only what they may read."""
    conditions: list[Any] = [Document.tenant_id == tenant_id]
    if not curator:
        conditions.append(Document.status == "published")
        conditions.append(visible_to(roles))
    rows = (await session.execute(select(Document.department, Document.kind, func.count()).where(and_(*conditions))
                                  .group_by(Document.department, Document.kind).order_by(Document.department, Document.kind))).all()
    by_department: dict[str, dict[str, Any]] = {}
    for department, kind, count in rows:
        entry = by_department.setdefault(department, {"department": department, "documents": 0, "folders": {}})
        entry["documents"] += int(count)
        entry["folders"][kind] = int(count)
    return list(by_department.values())


SEARCH_SQL = text(
    "SELECT d.id AS document_id, d.title, d.kind, d.version, "
    "ts_headline('english', d.content, q, 'MaxFragments=2, MaxWords=30, MinWords=8') AS excerpt, "
    "ts_rank(d.search_vector, q) AS score "
    "FROM documents d, websearch_to_tsquery('english', :query) AS q "
    "WHERE d.tenant_id = :tenant_id AND d.status = 'published' AND d.allowed_roles && :roles "
    "AND d.search_vector @@ q ORDER BY score DESC, d.id LIMIT :limit"
).bindparams(bindparam("roles", type_=ARRAY(String(60))))


async def search(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], actor: str, query: str, top_k: int) -> list[dict]:
    top_k = max(1, min(top_k, MAX_TOP_K))
    rows = (await session.execute(SEARCH_SQL, {"query": query, "tenant_id": tenant_id, "roles": sorted(roles), "limit": top_k})).all()
    results = [{"document_id": r.document_id, "title": r.title, "kind": r.kind, "version": r.version, "excerpt": r.excerpt,
                "score": round(float(r.score), 4), "citation": f"{r.document_id}@{r.version}"} for r in rows]
    session.add(QueryLog(tenant_id=tenant_id, actor=actor, roles=",".join(sorted(roles))[:400], query=query[:1000],
                         hit_document_ids=[r["document_id"] for r in results], created_at=_now()))
    await session.flush()
    return results


async def query_log(session: AsyncSession, *, tenant_id: str, page: int, page_size: int) -> tuple[list[QueryLog], int]:
    total = await session.scalar(select(func.count()).select_from(QueryLog).where(QueryLog.tenant_id == tenant_id))
    rows = (await session.execute(select(QueryLog).where(QueryLog.tenant_id == tenant_id).order_by(QueryLog.id.desc())
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)
