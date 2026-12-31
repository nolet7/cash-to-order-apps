"""/v2 knowledge endpoints. Authorization comes from the bearer token only.

Search and document reads are limited to published documents the caller's roles may read. A curator
(knowledge_administrator) can list every state and revise documents for maintenance, but search answers are still
limited to what the curator's own roles may read.
"""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from knowledge import service
from knowledge.models import Document

router = APIRouter(prefix="/v2", tags=["v2"])
SEARCH_ROLES = (
    "customer_service_representative", "commercial_manager", "sales_representative", "warehouse_operator", "warehouse_manager",
    "transportation_planner", "carrier_coordinator", "finance_analyst", "finance_approver", "executive_viewer", "data_engineer",
    "ml_engineer", "enterprise_administrator", "knowledge_administrator",
)
CURATOR_ROLES = ("knowledge_administrator",)
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
ROLE_NAME = Annotated[str, Field(pattern=r"^[a-z_]{3,60}$")]
KIND = Literal["policy", "sop", "playbook", "product"]


class DocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Z]{2,6}-[A-Z0-9-]{2,30}$")
    title: str = Field(min_length=4, max_length=200)
    kind: KIND
    allowed_roles: list[ROLE_NAME] = Field(min_length=1, max_length=20)
    content: str = Field(min_length=20, max_length=20_000)
    department: str = Field(default="General", min_length=2, max_length=60)
    effective_from: date | None = None
    effective_until: date | None = None


class DocumentRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=4, max_length=200)
    allowed_roles: list[ROLE_NAME] = Field(min_length=1, max_length=20)
    content: str = Field(min_length=20, max_length=20_000)


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=300)
    top_k: int = Field(default=5, ge=1, le=10)


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _roles(principal: Principal) -> frozenset[str]:
    return frozenset(principal.roles)


def _document_out(doc: Document) -> dict:
    return {"id": doc.id, "title": doc.title, "kind": doc.kind, "version": doc.version, "allowed_roles": list(doc.allowed_roles),
            "status": doc.status, "updated_by": doc.updated_by, "updated_at": doc.updated_at, "department": doc.department,
            "effective_from": doc.effective_from, "effective_until": doc.effective_until, "superseded_by": doc.superseded_by,
            "has_original": doc.original_bytes is not None}


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except service.DomainError as error:
            raise _fail(error) from error


@router.get("/documents")
async def list_documents(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))],
                         kind: KIND | None = None,
                         status: Literal["draft", "pending_approval", "published", "archived"] | None = None,
                         department: str | None = Query(default=None, max_length=60),
                         effective: Literal["current", "expired"] | None = None,
                         q: str | None = Query(default=None, max_length=80),
                         page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    roles = _roles(principal)
    rows, total = await service.list_documents(session, tenant_id=principal.tenant_id, roles=roles,
                                               curator=bool(roles & set(CURATOR_ROLES)), kind=kind, status=status, q=q,
                                               page=page, page_size=page_size, department=department, effective=effective)
    return {"items": [_document_out(d) for d in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/documents/{document_id}")
async def read_document(document_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> dict:
    roles = _roles(principal)
    try:
        doc, versions = await service.read_document(session, tenant_id=principal.tenant_id, roles=roles,
                                                    curator=bool(roles & set(CURATOR_ROLES)), document_id=document_id)
    except service.DomainError as error:
        raise _fail(error) from error
    return {**_document_out(doc), "content": doc.content,
            "versions": [{"version": v.version, "changed_by": v.changed_by, "changed_at": v.changed_at} for v in versions]}


@router.post("/documents", status_code=201, summary="Create a document as a draft")
async def create_document(payload: DocumentIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        doc = await service.create_document(session, tenant_id=principal.tenant_id, document_id=payload.id, title=payload.title,
                                            kind=payload.kind, allowed_roles=payload.allowed_roles, content=payload.content, actor=_actor(principal),
                                            department=payload.department, effective_from=payload.effective_from,
                                            effective_until=payload.effective_until)
        return _document_out(doc)
    return await _write(request, action)


@router.put("/documents/{document_id}", summary="Revise a document: new version")
async def revise_document(document_id: str, payload: DocumentRevision, request: Request,
                          principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        doc = await service.revise_document(session, tenant_id=principal.tenant_id, document_id=document_id, title=payload.title,
                                            allowed_roles=payload.allowed_roles, content=payload.content, actor=_actor(principal))
        return _document_out(doc)
    return await _write(request, action)


@router.post("/documents/{document_id}/publish", summary="Publish a draft: searchable by its allowed roles")
async def publish_document(document_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        return _document_out(await service.publish_document(session, tenant_id=principal.tenant_id, document_id=document_id, actor=_actor(principal)))
    return await _write(request, action)


@router.post("/documents/{document_id}/archive", summary="Archive a published document: kept for history, no longer searchable")
async def archive_document(document_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        return _document_out(await service.archive_document(session, tenant_id=principal.tenant_id, document_id=document_id, actor=_actor(principal)))
    return await _write(request, action)


@router.post("/search", summary="Keyword search over published documents the caller's roles may read")
async def search(payload: SearchIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> dict:
    async def action(session):
        results = await service.search(session, tenant_id=principal.tenant_id, roles=_roles(principal), actor=_actor(principal),
                                       query=payload.query, top_k=payload.top_k)
        return {"method": service.SEARCH_METHOD, "results": results}
    return await _write(request, action)


@router.get("/query-log", summary="Audit of searches and the documents they returned (curators only)")
async def query_log(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))],
                    page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.query_log(session, tenant_id=principal.tenant_id, page=page, page_size=page_size)
    return {"items": [{"id": r.id, "actor": r.actor, "roles": r.roles, "query": r.query, "hit_document_ids": list(r.hit_document_ids),
                       "created_at": r.created_at} for r in rows], "total": total, "page": page, "page_size": page_size}
