"""Controlled document library and role-filtered retrieval. Callers own the transaction and commit it.

Access is decided by the document's allowed roles, and the search query filters on them before ranking, so
a passage the caller cannot read never reaches the ranking step, let alone the response. A document the
caller cannot read reports as not found, so its existence is not revealed.
"""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge.embedding import chunk, embed, to_pgvector, tokens
from knowledge.models import Document, DocumentVersion, QueryLog

MIN_SCORE = 0.05
ANSWER_COVERAGE = 0.5
MAX_TOP_K = 10
RETRIEVAL_METHOD = "hashed_term_cosine_pgvector"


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


async def _document(session: AsyncSession, tenant_id: str, document_id: str) -> Document | None:
    return (await session.execute(select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id))).scalar_one_or_none()


async def _index(session: AsyncSession, tenant_id: str, document: Document) -> None:
    """Replace the document's passages and vectors. A retired document keeps no passages."""
    await session.execute(text("DELETE FROM chunks WHERE document_id = :document_id"), {"document_id": document.id})
    if document.status != "active":
        return
    for ordinal, passage in enumerate(chunk(document.content)):
        await session.execute(
            text(
                "INSERT INTO chunks (tenant_id, document_id, document_version, ordinal, text, allowed_roles, embedding) "
                "VALUES (:tenant_id, :document_id, :document_version, :ordinal, :passage, "
                "CAST(:allowed_roles AS varchar[]), CAST(:embedding AS vector))"
            ),
            {
                "tenant_id": tenant_id,
                "document_id": document.id,
                "document_version": document.version,
                "ordinal": ordinal,
                "passage": passage,
                "allowed_roles": list(document.allowed_roles),
                "embedding": to_pgvector(embed(passage)),
            },
        )


async def create_document(session: AsyncSession, *, tenant_id: str, document_id: str, title: str, kind: str, version: str = "1.0",
                          allowed_roles: list[str], content: str, actor: str) -> Document:
    if await _document(session, tenant_id, document_id) is not None:
        raise DomainError(409, "document_exists", "A document with this ID already exists")
    document = Document(id=document_id, tenant_id=tenant_id, title=title, kind=kind, version=version,
                        allowed_roles=sorted(set(allowed_roles)), content=content, status="active", updated_by=actor, updated_at=_now())
    session.add(document)
    session.add(DocumentVersion(tenant_id=tenant_id, document_id=document_id, version=version, content=content, changed_by=actor, changed_at=_now()))
    await session.flush()
    await _index(session, tenant_id, document)
    await session.flush()
    return document


async def revise_document(session: AsyncSession, *, tenant_id: str, document_id: str, title: str, allowed_roles: list[str],
                          content: str, actor: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    if document.status != "active":
        raise DomainError(409, "document_retired", "A retired document cannot be revised")
    major, minor = document.version.split(".")
    document.version = f"{major}.{int(minor) + 1}"
    document.title = title
    document.allowed_roles = sorted(set(allowed_roles))
    document.content = content
    document.updated_by = actor
    document.updated_at = _now()
    session.add(DocumentVersion(tenant_id=tenant_id, document_id=document_id, version=document.version, content=content, changed_by=actor, changed_at=_now()))
    await session.flush()
    await _index(session, tenant_id, document)
    await session.flush()
    return document


async def retire_document(session: AsyncSession, *, tenant_id: str, document_id: str, actor: str) -> Document:
    document = await _document(session, tenant_id, document_id)
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    document.status = "retired"
    document.updated_by = actor
    document.updated_at = _now()
    await session.flush()
    await _index(session, tenant_id, document)
    await session.flush()
    return document


async def list_documents(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], curator: bool, kind: str | None,
                         q: str | None, page: int, page_size: int) -> tuple[list[Document], int]:
    conditions: list[Any] = [Document.tenant_id == tenant_id, Document.status == "active"]
    if not curator:
        conditions.append(visible_to(roles))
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
        conditions.append(visible_to(roles))
    document = (await session.execute(select(Document).where(and_(*conditions)))).scalar_one_or_none()
    if document is None:
        raise DomainError(404, "document_not_found", "Document not found")
    versions = list((await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == document_id)
                                           .order_by(DocumentVersion.id))).scalars())
    return document, versions


async def search(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], actor: str, query: str, top_k: int) -> list[dict]:
    if not tokens(query):
        raise DomainError(422, "query_has_no_terms", "Use at least one meaningful word in the question")
    top_k = max(1, min(top_k, MAX_TOP_K))
    vector = to_pgvector(embed(query))
    rows = (await session.execute(
        text(
            "SELECT c.document_id, c.document_version, c.text, d.title, d.kind, "
            "1 - (c.embedding <=> CAST(:vector AS vector)) AS score "
            "FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE c.tenant_id = :tenant_id AND d.status = 'active' "
            "AND c.allowed_roles && CAST(:roles AS varchar[]) "
            "ORDER BY c.embedding <=> CAST(:vector AS vector) LIMIT :candidates"
        ),
        {"vector": vector, "tenant_id": tenant_id, "roles": sorted(roles), "candidates": top_k * 8},
    )).all()
    question_terms = set(tokens(query))
    scored = []
    for row in rows:
        shared = question_terms & set(tokens(row.text))
        # Hashed vectors can collide, so a passage must share a real term with the question. The final score
        # blends cosine similarity with coverage (share of the question's terms the passage contains), because
        # cosine alone favours short passages that repeat one word.
        if not shared:
            continue
        combined = 0.5 * float(row.score) + 0.5 * len(shared) / len(question_terms)
        if combined < MIN_SCORE:
            continue
        scored.append((combined, row))
    scored.sort(key=lambda item: item[0], reverse=True)
    best: dict[str, dict] = {}
    for combined, row in scored:
        if row.document_id in best:
            continue
        best[row.document_id] = {
            "document_id": row.document_id, "title": row.title, "kind": row.kind, "version": row.document_version,
            "excerpt": row.text, "score": round(combined, 4), "citation": f"{row.document_id}@{row.document_version}",
        }
    results = list(best.values())[:top_k]
    session.add(QueryLog(tenant_id=tenant_id, actor=actor, roles=",".join(sorted(roles))[:400], query=query[:1000],
                         hit_document_ids=[r["document_id"] for r in results], created_at=_now()))
    await session.flush()
    return results


async def ask(session: AsyncSession, *, tenant_id: str, roles: frozenset[str], actor: str, question: str) -> dict:
    """Extractive answer: the best passage the caller may read, with its citation. Nothing is generated."""
    results = await search(session, tenant_id=tenant_id, roles=roles, actor=actor, query=question, top_k=3)
    refusal = {"answer": None, "method": "extractive", "message": "No document you can read clearly answers this question.", "citations": []}
    if not results:
        return refusal
    question_terms = set(tokens(question))
    if len(question_terms & set(tokens(results[0]["excerpt"]))) / len(question_terms) < ANSWER_COVERAGE:
        return refusal
    return {
        "answer": results[0]["excerpt"],
        "method": "extractive",
        "message": None,
        "citations": [{"document_id": r["document_id"], "title": r["title"], "citation": r["citation"], "score": r["score"]} for r in results],
    }


async def query_log(session: AsyncSession, *, tenant_id: str, page: int, page_size: int) -> tuple[list[QueryLog], int]:
    total = await session.scalar(select(func.count()).select_from(QueryLog).where(QueryLog.tenant_id == tenant_id))
    rows = (await session.execute(select(QueryLog).where(QueryLog.tenant_id == tenant_id).order_by(QueryLog.id.desc())
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)
