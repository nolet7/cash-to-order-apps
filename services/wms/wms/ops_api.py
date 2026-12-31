"""/v2 warehouse operations: bins, lots, receiving and putaway, transfers, cycle counts, damage and returns.

Warehouse operators and managers do the floor work. Reads follow the same role set as the rest of the warehouse API.
"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from wms import operations
from wms.ops_models import Bin, CycleCount, DamageReport, Receipt, ReceiptLine, ReplenishmentTask, Return, Transfer
from wms.service import DomainError

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("warehouse_operator", "warehouse_manager", "executive_viewer", "enterprise_administrator")
WORK_ROLES = ("warehouse_operator", "warehouse_manager")
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
LOT = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{2,40}$")]


class ReceiptLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=2, max_length=64)
    lot_number: LOT
    expiry: date | None = None
    quantity: int = Field(gt=0, le=1_000_000)


class ReceiptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: str = Field(min_length=3, max_length=32)
    supplier_reference: str = Field(min_length=3, max_length=80)
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=50)


class PutawayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1, le=999)
    bin_id: str = Field(min_length=5, max_length=40)
    quantity: int = Field(gt=0, le=1_000_000)


class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_warehouse_id: str = Field(min_length=3, max_length=32)
    to_warehouse_id: str = Field(min_length=3, max_length=32)
    sku: str = Field(min_length=2, max_length=64)
    lot_number: LOT
    quantity: int = Field(gt=0, le=1_000_000)


class TransferReceiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bin_id: str = Field(min_length=5, max_length=40)


class CycleCountOpenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: str = Field(min_length=3, max_length=32)
    bin_id: str = Field(min_length=5, max_length=40)
    sku: str = Field(min_length=2, max_length=64)
    lot_number: LOT


class CycleCountSubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    counted: int = Field(ge=0, le=10_000_000)


class DamageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: str = Field(min_length=3, max_length=32)
    sku: str = Field(min_length=2, max_length=64)
    lot_number: LOT
    quantity: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=5, max_length=300)


class ReturnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: str = Field(min_length=3, max_length=32)
    fulfilment_order_id: str | None = Field(default=None, max_length=40)
    sku: str = Field(min_length=2, max_length=64)
    lot_number: LOT
    quantity: int = Field(gt=0, le=1_000_000)
    disposition: str = Field(pattern="^(restock|damage)$")


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except DomainError as error:
            raise HTTPException(error.status, {"code": error.code, "message": error.message, "details": error.details}) from error


@router.get("/bins", summary="Storage bins with their zone and capacity")
async def list_bins(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                    warehouse_id: str | None = Query(default=None, max_length=32), zone: str | None = Query(default=None, max_length=12),
                    page: PageNumber = 1, page_size: PageSize = 50) -> dict:
    conditions = [Bin.tenant_id == principal.tenant_id]
    if warehouse_id:
        conditions.append(Bin.warehouse_id == warehouse_id)
    if zone:
        conditions.append(Bin.zone == zone)
    total = await session.scalar(select(func.count()).select_from(Bin).where(*conditions))
    rows = (await session.execute(select(Bin).where(*conditions).order_by(Bin.id).offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{"id": b.id, "warehouse_id": b.warehouse_id, "zone": b.zone, "capacity": b.capacity} for b in rows],
            "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/lots", summary="Lot balances by warehouse, SKU, bin and zone")
async def list_lots(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                    warehouse_id: str | None = Query(default=None, max_length=32), sku: str | None = Query(default=None, max_length=64)) -> dict:
    return {"items": await operations.lots_view(session, tenant_id=principal.tenant_id, warehouse_id=warehouse_id, sku=sku)}


@router.post("/receipts", status_code=201, summary="Receive goods against a supplier reference (lots, expiry, receiving bin)")
async def receive(payload: ReceiptIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        receipt = await operations.receive(session, tenant_id=principal.tenant_id, warehouse_id=payload.warehouse_id,
                                           supplier_reference=payload.supplier_reference,
                                           lines=[line.model_dump() for line in payload.lines], actor=_actor(principal),
                                           correlation_id=_correlation())
        return {"id": receipt.id, "warehouse_id": receipt.warehouse_id, "status": receipt.status, "supplier_reference": receipt.supplier_reference}
    return await _write(request, action)


@router.get("/receipts", summary="Receipts and their putaway state")
async def list_receipts(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                        page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    total = await session.scalar(select(func.count()).select_from(Receipt).where(Receipt.tenant_id == principal.tenant_id))
    rows = (await session.execute(select(Receipt).where(Receipt.tenant_id == principal.tenant_id).order_by(Receipt.id.desc())
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{"id": r.id, "warehouse_id": r.warehouse_id, "status": r.status, "supplier_reference": r.supplier_reference,
                       "received_by": r.received_by, "received_at": r.received_at} for r in rows], "total": int(total or 0),
            "page": page, "page_size": page_size}


@router.post("/receipts/{receipt_id}/putaway", summary="Put a received quantity away to a storage or pick bin")
async def putaway(receipt_id: str, payload: PutawayIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        line = await operations.putaway(session, tenant_id=principal.tenant_id, receipt_id=receipt_id, line_no=payload.line_no,
                                        bin_id=payload.bin_id, quantity=payload.quantity, actor=_actor(principal))
        return {"receipt_id": receipt_id, "line_no": line.line_no, "putaway_quantity": line.putaway_quantity, "quantity": line.quantity}
    return await _write(request, action)


@router.post("/transfers", status_code=201, summary="Transfer a lot between warehouses (out of stock now, in when received)")
async def create_transfer(payload: TransferIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        t = await operations.create_transfer(session, tenant_id=principal.tenant_id, from_warehouse_id=payload.from_warehouse_id,
                                             to_warehouse_id=payload.to_warehouse_id, sku=payload.sku, lot_number=payload.lot_number,
                                             quantity=payload.quantity, actor=_actor(principal), correlation_id=_correlation())
        return {"id": t.id, "status": t.status, "from_warehouse_id": t.from_warehouse_id, "to_warehouse_id": t.to_warehouse_id, "quantity": t.quantity}
    return await _write(request, action)


@router.post("/transfers/{transfer_id}/receive", summary="Receive an in-transit transfer into a receiving bin at the destination")
async def receive_transfer(transfer_id: str, payload: TransferReceiveIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        t = await operations.receive_transfer(session, tenant_id=principal.tenant_id, transfer_id=transfer_id, bin_id=payload.bin_id,
                                              actor=_actor(principal), correlation_id=_correlation())
        return {"id": t.id, "status": t.status, "received_by": t.received_by}
    return await _write(request, action)


@router.get("/transfers", summary="Transfers between warehouses")
async def list_transfers(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(Transfer).where(Transfer.tenant_id == principal.tenant_id).order_by(Transfer.id.desc()).limit(100))).scalars().all()
    return {"items": [{"id": t.id, "status": t.status, "sku": t.sku, "lot_number": t.lot_number, "quantity": t.quantity,
                       "from_warehouse_id": t.from_warehouse_id, "to_warehouse_id": t.to_warehouse_id} for t in rows]}


@router.post("/cycle-counts", status_code=201, summary="Open a cycle count for one lot in one bin (expected quantity recorded)")
async def open_count(payload: CycleCountOpenIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        c = await operations.open_cycle_count(session, tenant_id=principal.tenant_id, warehouse_id=payload.warehouse_id, bin_id=payload.bin_id,
                                              sku=payload.sku, lot_number=payload.lot_number, actor=_actor(principal))
        return {"id": c.id, "status": c.status, "expected": c.expected, "bin_id": c.bin_id, "lot_number": c.lot_number}
    return await _write(request, action)


@router.post("/cycle-counts/{count_id}/count", summary="Submit the counted quantity; any variance is posted as stock movement")
async def submit_count(count_id: str, payload: CycleCountSubmitIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        c = await operations.submit_cycle_count(session, tenant_id=principal.tenant_id, count_id=count_id, counted=payload.counted,
                                                actor=_actor(principal), correlation_id=_correlation())
        return {"id": c.id, "status": c.status, "expected": c.expected, "counted": c.counted, "variance": c.variance}
    return await _write(request, action)


@router.get("/cycle-counts", summary="Cycle counts and their variances")
async def list_counts(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(CycleCount).where(CycleCount.tenant_id == principal.tenant_id).order_by(CycleCount.id.desc()).limit(100))).scalars().all()
    return {"items": [{"id": c.id, "status": c.status, "sku": c.sku, "lot_number": c.lot_number, "bin_id": c.bin_id, "expected": c.expected,
                       "counted": c.counted, "variance": c.variance} for c in rows]}


@router.post("/damage-reports", status_code=201, summary="Report damaged stock: moved to a damage bin and out of sellable stock")
async def report_damage(payload: DamageIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        d = await operations.report_damage(session, tenant_id=principal.tenant_id, warehouse_id=payload.warehouse_id, sku=payload.sku,
                                           lot_number=payload.lot_number, quantity=payload.quantity, reason=payload.reason,
                                           actor=_actor(principal), correlation_id=_correlation())
        return {"id": d.id, "quantity": d.quantity, "sku": d.sku, "lot_number": d.lot_number}
    return await _write(request, action)


@router.post("/returns", status_code=201, summary="Receive a return: restock to storage or hold in the damage bin")
async def receive_return(payload: ReturnIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        r = await operations.record_return(session, tenant_id=principal.tenant_id, warehouse_id=payload.warehouse_id,
                                           fulfilment_order_id=payload.fulfilment_order_id, sku=payload.sku, lot_number=payload.lot_number,
                                           quantity=payload.quantity, disposition=payload.disposition, actor=_actor(principal),
                                           correlation_id=_correlation())
        return {"id": r.id, "disposition": r.disposition, "quantity": r.quantity}
    return await _write(request, action)


@router.get("/returns", summary="Returns received")
async def list_returns(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(Return).where(Return.tenant_id == principal.tenant_id).order_by(Return.id.desc()).limit(100))).scalars().all()
    return {"items": [{"id": r.id, "warehouse_id": r.warehouse_id, "sku": r.sku, "lot_number": r.lot_number, "quantity": r.quantity,
                       "disposition": r.disposition, "fulfilment_order_id": r.fulfilment_order_id} for r in rows]}


@router.get("/damage-reports", summary="Damage reports")
async def list_damage(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(DamageReport).where(DamageReport.tenant_id == principal.tenant_id).order_by(DamageReport.id.desc()).limit(100))).scalars().all()
    return {"items": [{"id": d.id, "warehouse_id": d.warehouse_id, "sku": d.sku, "lot_number": d.lot_number, "quantity": d.quantity, "reason": d.reason}
                      for d in rows]}


class ReplenishmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: str = Field(min_length=3, max_length=32)
    sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)


@router.get("/replenishment/suggestions", summary="Warehouse and SKU pairs whose available stock is below the reorder point")
async def replenishment_suggestions(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    return {"items": await operations.replenishment_suggestions(session, tenant_id=principal.tenant_id)}


@router.get("/replenishment/tasks", summary="Replenishment tasks")
async def list_replenishment_tasks(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(ReplenishmentTask).where(ReplenishmentTask.tenant_id == principal.tenant_id)
                                  .order_by(ReplenishmentTask.id.desc()).limit(200))).scalars().all()
    return {"items": [{"id": t.id, "warehouse_id": t.warehouse_id, "sku": t.sku, "quantity": t.quantity, "status": t.status,
                       "created_by": t.created_by, "completed_by": t.completed_by, "receipt_id": t.receipt_id} for t in rows]}


@router.post("/replenishment/tasks", status_code=201, summary="Open a replenishment task (one open task per warehouse and SKU)")
async def create_replenishment_task(payload: ReplenishmentIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        t = await operations.create_replenishment_task(session, tenant_id=principal.tenant_id, warehouse_id=payload.warehouse_id,
                                                       sku=payload.sku, quantity=payload.quantity, actor=_actor(principal))
        return {"id": t.id, "status": t.status, "warehouse_id": t.warehouse_id, "sku": t.sku, "quantity": t.quantity}
    return await _write(request, action)


@router.post("/replenishment/tasks/{task_id}/complete", summary="Complete a task: the replenishment stock is received as a normal receipt")
async def complete_replenishment_task(task_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async def action(session):
        t = await operations.complete_replenishment_task(session, tenant_id=principal.tenant_id, task_id=task_id,
                                                         actor=_actor(principal), correlation_id=_correlation())
        return {"id": t.id, "status": t.status, "receipt_id": t.receipt_id}
    return await _write(request, action)

