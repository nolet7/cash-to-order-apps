"""Controlled document library with conventional keyword search. Callers own the transaction and commit it.

Lifecycle: a document is created as a draft, published (searchable, readable by its allowed roles), and archived
(kept for history, no longer searchable). Every revision creates a new version. Changes write outbox events for the
application's webhooks.

Access is decided by the document's allowed roles, and the search query filters on them in SQL before ranking, so a
document the caller cannot read never reaches the ranking step. A document the caller cannot read reports as not
found, so its existence is not revealed.
"""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import String, and_, bindparam, func, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from knowledge.models import Document, DocumentVersion, QueryLog

MAX_TOP_K = 10
SEARCH_METHOD = "postgres_full_text"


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
                          allowed_roles: list[str], content: str, actor: str, status: str = "draft") -> Document:
    if await _document(session, tenant_id, document_id) is not None:
        raise DomainError(409, "document_exists", "A document with this ID already exists")
    now = _now()
    document = Document(id=document_id, tenant_id=tenant_id, title=title, kind=kind, version=version,
                        allowed_roles=sorted(set(allowed_roles)), content=content, status=status, updated_by=actor, updated_at=now)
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


async def publish_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    return await _transition(session, tenant_id=tenant_id, document_id=document_id, allowed_from=("draft",), to="published",
                             actor=actor, event_type="document.published")


async def archive_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    return await _transition(session, tenant_id=tenant_id, document_id=document_id, allowed_from=("published",), to="archived",
                             actor=actor, event_type="document.archived")


async def list_documents(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool, kind: str | None,
                         status: str | None, q: str | None, page: int, page_size: int) -> tuple[list[Document], int]:
    conditions: list[Any] = [Document.tenant_id == tenant_id]
    if not curator:
        conditions.append(Document.status == "published")
        conditions.append(visible_to(roles))
    elif status:
        conditions.append(Document.status == status)
    if kind:
        conditions.append(Document.kind == kind)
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
