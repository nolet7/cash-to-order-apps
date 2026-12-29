"""/v2 EDI endpoints. Authorization comes from the bearer token only.

Operators (data_engineer, enterprise_administrator) submit inbound interchanges, generate outbound documents, and
replay failures. Business users can read transactions and validated purchase orders.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from edi import service
from edi.models import DeadLetter, EdiTransaction, TradingPartner

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("sales_representative", "commercial_manager", "finance_analyst", "executive_viewer", "data_engineer", "enterprise_administrator")
OPS_ROLES = ("data_engineer", "enterprise_administrator")
ADMIN_ROLES = ("enterprise_administrator",)
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class InterchangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw: str = Field(min_length=106, max_length=200_000, description="One X12 interchange, ISA through IEA")


class PartnerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^PTR-[A-Z0-9-]{2,30}$")
    name: str = Field(min_length=3, max_length=160)
    sender_id: str = Field(min_length=2, max_length=15, pattern=r"^[A-Za-z0-9 ]+$")


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1, le=999)
    sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    uom: str = Field(default="EA", min_length=2, max_length=3)
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=4)


class Ack855In(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: Literal["855"]
    partner_id: str
    po_number: str = Field(min_length=2, max_length=22)
    order_status: str = Field(default="accepted", max_length=20)
    lines: list[LineIn] = Field(min_length=1, max_length=200)


class Invoice810In(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: Literal["810"]
    partner_id: str
    invoice_id: str = Field(min_length=3, max_length=40)
    po_number: str = Field(min_length=2, max_length=22)
    issued_on: date
    total: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    lines: list[LineIn] = Field(min_length=1, max_length=200)


class ShipNotice856In(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: Literal["856"]
    partner_id: str
    shipment_id: str = Field(min_length=3, max_length=40)
    tracking_number: str | None = Field(default=None, max_length=60)
    po_number: str | None = Field(default=None, max_length=22)
    shipped_at: datetime


class InventoryRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=2, max_length=64)
    on_hand: int = Field(ge=0, le=10_000_000)
    available: int = Field(ge=0, le=10_000_000)


class Inventory846In(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: Literal["846"]
    partner_id: str
    rows: list[InventoryRow] = Field(min_length=1, max_length=500)


OutboundIn = Annotated[Ack855In | Invoice810In | ShipNotice856In | Inventory846In, Field(discriminator="doc_type")]


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


def _tx_out(row: EdiTransaction, include_raw: bool = False) -> dict:
    out = {"id": row.public_id, "direction": row.direction, "doc_type": row.doc_type, "partner_id": row.partner_id,
           "control_number": row.control_number, "status": row.status, "order_reference": row.order_id, "summary": row.summary,
           "error_code": row.error_code, "error": row.error, "created_at": row.created_at, "updated_at": row.updated_at}
    if include_raw:
        out["raw"] = row.raw
    return out


@router.get("/partners", summary="Trading partners")
async def list_partners(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(TradingPartner).where(TradingPartner.tenant_id == principal.tenant_id).order_by(TradingPartner.id))).scalars().all()
    return {"items": [{"id": p.id, "name": p.name, "sender_id": p.sender_id, "active": p.active} for p in rows]}


@router.post("/partners", status_code=201, summary="Add a trading partner (administrator)")
async def create_partner(payload: PartnerIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*ADMIN_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        exists = (await session.execute(select(TradingPartner).where(
            TradingPartner.tenant_id == principal.tenant_id, (TradingPartner.id == payload.id) | (TradingPartner.sender_id == payload.sender_id)))).scalar_one_or_none()
        if exists is not None:
            raise HTTPException(409, {"code": "partner_exists", "message": "A partner with this ID or sender ID already exists"})
        partner = TradingPartner(id=payload.id, tenant_id=principal.tenant_id, name=payload.name, sender_id=payload.sender_id,
                                 customer_id=payload.id, active=True)
        session.add(partner)
    return {"id": payload.id, "name": payload.name, "sender_id": payload.sender_id, "active": True}


@router.post("/inbound", status_code=201, summary="Receive one X12 interchange: parse, validate, dedupe, acknowledge")
async def receive(payload: InterchangeIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*OPS_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        results = await service.receive(session, tenant_id=principal.tenant_id, raw=payload.raw)
    return {"results": [
        {"id": r.public_id, "doc_type": r.doc_type, "control_number": r.control, "status": r.status, "error_code": r.error_code,
         "dead_letter_id": r.dead_letter_id} for r in results]}


@router.get("/transactions", summary="List transactions in either direction")
async def list_transactions(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                            direction: Literal["inbound", "outbound"] | None = None,
                            doc_type: Literal["850", "855", "856", "810", "846", "997"] | None = None,
                            status: str | None = Query(default=None, max_length=24),
                            partner_id: str | None = Query(default=None, max_length=40),
                            q: str | None = Query(default=None, max_length=80),
                            sort: Literal["created_at", "doc_type", "status"] = "created_at", direction_sort: Literal["asc", "desc"] = "desc",
                            page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.list_transactions(session, tenant_id=principal.tenant_id, direction=direction, doc_type=doc_type,
                                                  status=status, partner_id=partner_id, q=q, sort=sort,
                                                  descending=direction_sort == "desc", page=page, page_size=page_size)
    return {"items": [_tx_out(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/transactions/{public_id}", summary="One transaction, including its raw X12 text")
async def read_transaction(public_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    row = (await session.execute(select(EdiTransaction).where(EdiTransaction.tenant_id == principal.tenant_id,
                                                               EdiTransaction.public_id == public_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, {"code": "transaction_not_found", "message": "Transaction not found"})
    return _tx_out(row, include_raw=True)


@router.post("/transactions/{public_id}/replay", summary="Re-validate a rejected inbound transaction")
async def replay(public_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*OPS_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            row = await service.replay_transaction(session, tenant_id=principal.tenant_id, public_id=public_id)
        except service.DomainError as error:
            raise _fail(error) from error
        return _tx_out(row)


@router.get("/purchase-orders", summary="Validated inbound purchase orders")
async def purchase_orders(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                          page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.list_transactions(session, tenant_id=principal.tenant_id, direction="inbound", doc_type="850",
                                                  status="validated", partner_id=None, q=None, sort="created_at", descending=True,
                                                  page=page, page_size=page_size)
    return {"items": [{**_tx_out(r), "lines": r.summary.get("lines", []), "po_number": r.summary.get("po_number")} for r in rows],
            "total": total, "page": page, "page_size": page_size}


@router.post("/outbound", status_code=201, summary="Build and record an outbound 855, 810, 856 or 846 from supplied business data")
async def outbound(payload: OutboundIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*OPS_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        partner = (await session.execute(select(TradingPartner).where(TradingPartner.tenant_id == principal.tenant_id,
                                                                       TradingPartner.id == payload.partner_id))).scalar_one_or_none()
        if partner is None or not partner.active:
            raise HTTPException(404, {"code": "partner_not_found", "message": "Trading partner not found"})
        body = payload.model_dump(mode="json")
        try:
            row = await service.create_outbound(session, tenant_id=principal.tenant_id, doc_type=payload.doc_type, partner=partner, payload=body)
        except service.DomainError as error:
            raise _fail(error) from error
        return _tx_out(row, include_raw=True)


@router.get("/dead-letters", summary="Dead letters: unparseable interchanges, unknown partners, failed transactions")
async def dead_letters(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*OPS_ROLES))],
                       open_only: bool = Query(default=True), page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    from sqlalchemy import func
    conditions = [DeadLetter.tenant_id == principal.tenant_id]
    if open_only:
        conditions.append(DeadLetter.resolved_at.is_(None))
    total = await session.scalar(select(func.count()).select_from(DeadLetter).where(*conditions))
    rows = (await session.execute(select(DeadLetter).where(*conditions).order_by(DeadLetter.id.desc())
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{"id": d.id, "transaction_id": d.transaction_id, "reason_code": d.reason_code, "detail": d.detail,
                       "attempts": d.attempts, "resolved_at": d.resolved_at, "created_at": d.created_at} for d in rows],
            "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/dead-letters/{letter_id}/replay", summary="Replay a dead letter from its stored raw text")
async def replay_dead_letter(letter_id: int, request: Request, principal: Annotated[Principal, Depends(require_roles(*OPS_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        letter = (await session.execute(select(DeadLetter).where(DeadLetter.id == letter_id, DeadLetter.tenant_id == principal.tenant_id))).scalar_one_or_none()
        if letter is None:
            raise HTTPException(404, {"code": "dead_letter_not_found", "message": "Dead letter not found"})
        if letter.resolved_at is not None:
            raise HTTPException(409, {"code": "already_resolved", "message": "This dead letter was already replayed"})
        letter.attempts += 1
        results = await service.receive(session, tenant_id=principal.tenant_id, raw=letter.raw, reuse_letter=letter)
        still_failing = [r for r in results if r.status == "dead_lettered"]
        if not still_failing:
            letter.resolved_at = service._now()
        return {"resolved": not still_failing, "results": [{"id": r.public_id, "doc_type": r.doc_type, "status": r.status,
                                                             "error_code": r.error_code} for r in results]}


@router.get("/dashboard", summary="Transaction counts, dead letters and acknowledgement rate")
async def dashboard(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    return await service.dashboard(session, tenant_id=principal.tenant_id)
