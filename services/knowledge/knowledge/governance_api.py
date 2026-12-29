"""/v2 document governance: submission, supersession, original files, permissions, libraries and incremental sync.

Mounted before the main document router so that fixed paths such as /v2/documents/changes are not read as document IDs.
"""
import base64
import binascii
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from knowledge import service
from knowledge.api import CURATOR_ROLES, SEARCH_ROLES, _roles

router = APIRouter(prefix="/v2", tags=["v2"])
PageSize = Annotated[int, Query(ge=1, le=200)]


class SupersedeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    successor_id: str = Field(pattern=r"^[A-Z]{2,6}-[A-Z0-9-]{2,30}$")


class OriginalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(pattern=r"^[A-Za-z0-9._ -]{1,120}$")
    content_type: str = Field(min_length=3, max_length=80)
    content_base64: str = Field(min_length=8, max_length=8_000_000)


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except service.DomainError as error:
            raise _fail(error) from error


def _iso(value):
    return value.isoformat() if value else None


def _governance_out(doc) -> dict:
    return {
        "id": doc.id, "title": doc.title, "kind": doc.kind, "version": doc.version, "status": doc.status,
        "department": doc.department, "allowed_roles": list(doc.allowed_roles),
        "effective_from": _iso(doc.effective_from), "effective_until": _iso(doc.effective_until),
        "superseded_by": doc.superseded_by, "approval_requested_by": doc.approval_requested_by,
        "approved_by": doc.approved_by, "approved_at": _iso(doc.approved_at), "updated_by": doc.updated_by,
        "updated_at": _iso(doc.updated_at),
        "original": None if not doc.original_filename else {
            "filename": doc.original_filename, "content_type": doc.original_content_type, "size_bytes": doc.original_size,
            "sha256": doc.original_sha256,
        },
    }


@router.post("/documents/{document_id}/submit", summary="Submit a draft for approval (the submitter cannot publish it)")
async def submit(document_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        doc = await service.submit_document(session, tenant_id=principal.tenant_id, document_id=document_id, actor=_actor(principal))
        return _governance_out(doc)
    return await _write(request, action)


@router.post("/documents/{document_id}/supersede", summary="Archive a document and point it at the published document that replaces it")
async def supersede(document_id: str, payload: SupersedeIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    async def action(session):
        doc = await service.supersede_document(session, tenant_id=principal.tenant_id, document_id=document_id,
                                               successor_id=payload.successor_id, actor=_actor(principal))
        return _governance_out(doc)
    return await _write(request, action)


@router.put("/documents/{document_id}/original", summary="Attach the original PDF or DOCX file (5 MB limit)")
async def attach_original(document_id: str, payload: OriginalIn, request: Request,
                          principal: Annotated[Principal, Depends(require_roles(*CURATOR_ROLES))]) -> dict:
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise HTTPException(422, {"code": "invalid_encoding", "message": "content_base64 is not valid base64"}) from error

    async def action(session):
        doc = await service.attach_original(session, tenant_id=principal.tenant_id, document_id=document_id, filename=payload.filename,
                                            content_type=payload.content_type, content=content, actor=_actor(principal))
        return _governance_out(doc)
    return await _write(request, action)


@router.get("/documents/changes", summary="Incremental sync: documents changed since a timestamp, with a cursor for the next page")
async def changes(request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))],
                  since: datetime = Query(..., description="ISO 8601 timestamp; documents updated at or after it"),
                  cursor: str | None = Query(default=None, max_length=120), limit: PageSize = 50) -> dict:
    roles = _roles(principal)
    async with request.app.state.session_factory() as session:
        rows, next_cursor = await service.changes_since(session, tenant_id=principal.tenant_id, roles=roles,
                                                        curator=bool(roles & set(CURATOR_ROLES)), since=since, after=cursor, limit=limit)
    return {"items": [{"id": d.id, "version": d.version, "status": d.status, "updated_at": _iso(d.updated_at), "updated_by": d.updated_by}
                      for d in rows], "next_cursor": next_cursor}


@router.get("/documents/{document_id}/permissions", summary="Who may read the document, its department, and its validity dates")
async def permissions(document_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> dict:
    roles = _roles(principal)
    async with request.app.state.session_factory() as session:
        try:
            doc, _versions = await service.read_document(session, tenant_id=principal.tenant_id, roles=roles,
                                                         curator=bool(roles & set(CURATOR_ROLES)), document_id=document_id)
        except service.DomainError as error:
            raise _fail(error) from error
    return {"id": doc.id, "allowed_roles": list(doc.allowed_roles), "department": doc.department, "status": doc.status,
            "effective_from": _iso(doc.effective_from), "effective_until": _iso(doc.effective_until), "superseded_by": doc.superseded_by}


@router.get("/documents/{document_id}/original", summary="Download the original PDF or DOCX file")
async def download_original(document_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> Response:
    roles = _roles(principal)
    async with request.app.state.session_factory() as session:
        try:
            doc, _versions = await service.read_document(session, tenant_id=principal.tenant_id, roles=roles,
                                                         curator=bool(roles & set(CURATOR_ROLES)), document_id=document_id)
        except service.DomainError as error:
            raise _fail(error) from error
        if doc.original_bytes is None:
            raise HTTPException(404, {"code": "no_original", "message": "This document has no original file"})
    return Response(content=doc.original_bytes, media_type=doc.original_content_type,
                    headers={"Content-Disposition": f'attachment; filename="{doc.original_filename}"', "X-Content-SHA256": doc.original_sha256})


@router.get("/libraries", summary="Departmental libraries with document counts by folder (kind)")
async def libraries(request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> dict:
    roles = _roles(principal)
    async with request.app.state.session_factory() as session:
        return {"items": await service.libraries(session, tenant_id=principal.tenant_id, roles=roles, curator=bool(roles & set(CURATOR_ROLES)))}
