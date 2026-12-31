"""/v2 opportunities, case attachments, segment summary, and contacts."""
import base64
import binascii
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from crm import engagement
from crm.engagement import OPEN_STAGES, TERMINAL_STAGES
from crm.service import DomainError

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("customer_service_representative", "commercial_manager", "finance_analyst", "executive_viewer", "enterprise_administrator")
CASE_ROLES = ("customer_service_representative", "commercial_manager")
PIPELINE_ROLES = ("commercial_manager",)
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
ATTACHMENT_NAME = r"^[A-Za-z0-9._ -]{1,120}$"


class OpportunityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=3, max_length=160)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    expected_close: date


class StageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["prospecting", "qualification", "proposal", "negotiation", "won", "lost"]


class AttachmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(pattern=ATTACHMENT_NAME)
    content_type: str = Field(min_length=3, max_length=60)
    content_base64: str = Field(min_length=4, max_length=2_800_000)


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _fail(error: DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


async def _read(request: Request, action):
    async with request.app.state.session_factory() as session:
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


def _opportunity_out(row) -> dict:
    return {"id": row.id, "customer_id": row.customer_id, "name": row.name, "stage": row.stage, "probability": row.probability,
            "amount": str(row.amount.quantize(Decimal("0.01"))), "expected_close": row.expected_close, "owner": row.owner,
            "is_open": row.stage not in TERMINAL_STAGES}


def _attachment_out(row) -> dict:
    return {"id": row.id, "case_id": row.case_id, "filename": row.filename, "content_type": row.content_type,
            "size_bytes": row.size_bytes, "sha256": row.sha256, "uploaded_by": row.uploaded_by, "created_at": row.created_at}


@router.post("/opportunities", status_code=201, summary="Open a sales opportunity for a customer")
async def create_opportunity(payload: OpportunityIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PIPELINE_ROLES))]) -> dict:
    async def action(session):
        row = await engagement.create_opportunity(session, tenant_id=principal.tenant_id, customer_id=payload.customer_id, name=payload.name,
                                                  amount=payload.amount, expected_close=payload.expected_close, owner=_actor(principal))
        return _opportunity_out(row)
    return await _write(request, action)


@router.get("/opportunities", summary="Sales opportunities, filterable by customer and stage")
async def list_opportunities(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                             customer_id: str | None = Query(default=None, max_length=64),
                             stage: Literal["prospecting", "qualification", "proposal", "negotiation", "won", "lost"] | None = None,
                             page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    async def action(session):
        rows, total = await engagement.list_opportunities(session, tenant_id=principal.tenant_id, customer_id=customer_id, stage=stage,
                                                          page=page, page_size=page_size)
        return {"items": [_opportunity_out(r) for r in rows], "total": total, "page": page, "page_size": page_size}
    return await _read(request, action)


@router.get("/opportunities/{opportunity_id}", summary="One opportunity")
async def get_opportunity(opportunity_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return _opportunity_out(await engagement.get_opportunity(session, tenant_id=principal.tenant_id, opportunity_id=opportunity_id))
    return await _read(request, action)


@router.post("/opportunities/{opportunity_id}/stage", summary="Move an open opportunity to another stage (won and lost are final)")
async def move_opportunity(opportunity_id: str, payload: StageIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PIPELINE_ROLES))]) -> dict:
    async def action(session):
        row = await engagement.move_opportunity(session, tenant_id=principal.tenant_id, opportunity_id=opportunity_id, stage=payload.stage)
        return _opportunity_out(row)
    return await _write(request, action)


@router.post("/cases/{case_id}/attachments", status_code=201, summary="Attach a PDF, PNG, JPEG, TXT or CSV file to a case (2 MB limit)")
async def add_attachment(case_id: str, payload: AttachmentIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise HTTPException(422, {"code": "invalid_encoding", "message": "content_base64 is not valid base64"}) from error

    async def action(session):
        row = await engagement.add_attachment(session, tenant_id=principal.tenant_id, case_id=case_id, filename=payload.filename,
                                              content_type=payload.content_type, content=content, uploaded_by=_actor(principal))
        return _attachment_out(row)
    return await _write(request, action)


@router.get("/cases/{case_id}/attachments", summary="Attachments on a case")
async def list_attachments(case_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        rows = await engagement.list_attachments(session, tenant_id=principal.tenant_id, case_id=case_id)
        return {"items": [_attachment_out(r) for r in rows]}
    return await _read(request, action)


@router.get("/attachments/{attachment_id}/content", summary="Download an attachment with its original content type")
async def download_attachment(attachment_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> Response:
    async def action(session):
        return await engagement.get_attachment(session, tenant_id=principal.tenant_id, attachment_id=attachment_id)
    row = await _read(request, action)
    return Response(content=row.content, media_type=row.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{row.filename}"', "X-Content-SHA256": row.sha256})


@router.get("/segments", summary="Customers, open cases and weighted pipeline by segment and tier")
async def segments(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return {"items": await engagement.segments(session, tenant_id=principal.tenant_id)}
    return await _read(request, action)


@router.get("/contacts", summary="Customer contacts")
async def list_contacts(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                        customer_id: str | None = Query(default=None, max_length=64), q: str | None = Query(default=None, max_length=80),
                        page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    async def action(session):
        rows, total = await engagement.contacts_for(session, tenant_id=principal.tenant_id, customer_id=customer_id, q=q,
                                                    page=page, page_size=page_size)
        return {"items": [{"id": c.id, "customer_id": c.customer_id, "name": c.name, "email": c.email, "phone": c.phone, "role": c.role}
                          for c in rows], "total": total, "page": page, "page_size": page_size}
    return await _read(request, action)


@router.get("/contacts/{contact_id}", summary="One customer contact")
async def get_contact(contact_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        c = await engagement.get_contact(session, tenant_id=principal.tenant_id, contact_id=contact_id)
        return {"id": c.id, "customer_id": c.customer_id, "name": c.name, "email": c.email, "phone": c.phone, "role": c.role}
    return await _read(request, action)
