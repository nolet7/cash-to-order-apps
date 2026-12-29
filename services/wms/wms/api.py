"""/v2 endpoints. Authorization comes from the bearer token; tenant is never a request parameter."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from wms import service
from wms.erp_client import ErpClient, ErpUnavailable
from wms.models import FulfilmentOrder, Item, Warehouse
from wms.schemas import (
    AdjustIn,
    DashboardOut,
    FulfilmentOut,
    FulfilmentSummary,
    InventoryOut,
    InventorySort,
    LineOut,
    MovementOut,
    OrderSort,
    Page,
    PickIn,
    ReleaseIn,
    SortOrder,
    WarehouseOut,
)

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("warehouse_operator", "warehouse_manager", "executive_viewer", "enterprise_administrator")
WORK_ROLES = ("warehouse_operator", "warehouse_manager")
MANAGER_ROLES = ("warehouse_manager",)
PageSize = Annotated[int, Query(ge=1, le=100)]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message, "details": error.details})


async def _order_out(session: AsyncSession, order: FulfilmentOrder) -> FulfilmentOut:
    descriptions = dict(
        (await session.execute(select(Item.sku, Item.description).where(Item.sku.in_({line.sku for line in order.lines})))).all()
    )
    return FulfilmentOut(
        id=order.id,
        warehouse_id=order.warehouse_id,
        status=order.status,
        erp_status_at_release=order.erp_status_at_release,
        released_by=order.released_by,
        dispatched_at=order.dispatched_at,
        dispatched_by=order.dispatched_by,
        created_at=order.created_at,
        lines=[
            LineOut(line_no=line.line_no, sku=line.sku, description=descriptions.get(line.sku, ""),
                    allocated=line.allocated, picked=line.picked, packed=line.packed)
            for line in order.lines
        ],
    )


@router.get("/warehouses", response_model=list[WarehouseOut])
async def list_warehouses(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[WarehouseOut]:
    rows = (await session.execute(select(Warehouse).where(Warehouse.tenant_id == principal.tenant_id).order_by(Warehouse.id))).scalars()
    return [WarehouseOut(id=w.id, name=w.name, region=w.region, active=w.active) for w in rows]


@router.get("/fulfilment-orders", response_model=Page[FulfilmentSummary])
async def list_orders(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    status: Literal["allocated", "picking", "picked", "packed", "dispatched"] | None = None,
    q: str | None = Query(default=None, max_length=80),
    sort: OrderSort = "created_at",
    direction: SortOrder = "desc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[FulfilmentSummary]:
    rows, total = await service.list_orders(session, tenant_id=principal.tenant_id, status=status, q=q, sort=sort,
                                            direction=direction, page=page, page_size=page_size)
    items = [FulfilmentSummary(id=o.id, warehouse_id=o.warehouse_id, status=o.status, line_count=len(o.lines), created_at=o.created_at)
             for o in rows]
    return Page[FulfilmentSummary](items=items, total=total, page=page, page_size=page_size)


@router.get("/fulfilment-orders/{order_id}", response_model=FulfilmentOut)
async def read_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> FulfilmentOut:
    order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    if order is None:
        raise HTTPException(404, {"code": "order_not_found", "message": "Warehouse order not found"})
    return await _order_out(session, order)


@router.post("/fulfilment-orders", status_code=201, response_model=FulfilmentOut,
             summary="Release a confirmed ERP order to a warehouse (allocates stock)")
async def release(payload: ReleaseIn, request: Request, response: Response, principal: Annotated[Principal, Depends(require_roles(*MANAGER_ROLES))]) -> FulfilmentOut:
    erp: ErpClient = request.app.state.erp
    try:
        erp_order = await erp.sales_order(payload.erp_order_id)
    except ErpUnavailable as exc:
        raise HTTPException(503, {"code": "erp_unavailable", "message": f"Order not released: {exc}"}) from exc
    if erp_order is None:
        raise HTTPException(404, {"code": "erp_order_not_found", "message": "No such sales order in the ERP"})
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order, created = await service.release_order(
                session, tenant_id=principal.tenant_id, erp_order=erp_order, warehouse_id=payload.warehouse_id,
                actor=principal.username or principal.subject, correlation_id=_correlation(),
            )
        except service.DomainError as error:
            raise _fail(error) from error
        out = await _order_out(session, order)
    response.status_code = 201 if created else 200
    return out


@router.post("/fulfilment-orders/{order_id}/picks", response_model=FulfilmentOut, summary="Record picked quantity for one line")
async def pick(order_id: str, payload: PickIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> FulfilmentOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order = await service.pick(session, tenant_id=principal.tenant_id, order_id=order_id, sku=payload.sku,
                                       quantity=payload.quantity, actor=principal.username or principal.subject,
                                       correlation_id=_correlation())
        except service.DomainError as error:
            raise _fail(error) from error
        return await _order_out(session, order)


@router.post("/fulfilment-orders/{order_id}/pack", response_model=FulfilmentOut)
async def pack(order_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> FulfilmentOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order = await service.pack(session, tenant_id=principal.tenant_id, order_id=order_id,
                                       actor=principal.username or principal.subject, correlation_id=_correlation())
        except service.DomainError as error:
            raise _fail(error) from error
        return await _order_out(session, order)


@router.post("/fulfilment-orders/{order_id}/dispatch", response_model=FulfilmentOut, summary="Dispatch a packed order (once)")
async def dispatch(order_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> FulfilmentOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order = await service.dispatch(session, tenant_id=principal.tenant_id, order_id=order_id,
                                           actor=principal.username or principal.subject, correlation_id=_correlation())
        except service.DomainError as error:
            raise _fail(error) from error
        return await _order_out(session, order)


@router.get("/inventory", response_model=Page[InventoryOut])
async def list_inventory(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    warehouse_id: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=80),
    sort: InventorySort = "sku",
    direction: SortOrder = "asc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[InventoryOut]:
    rows, total = await service.inventory_rows(session, tenant_id=principal.tenant_id, warehouse_id=warehouse_id, q=q,
                                               sort=sort, direction=direction, page=page, page_size=page_size)
    items = [InventoryOut(warehouse_id=b.warehouse_id, sku=b.sku, description=description, on_hand=b.on_hand,
                          allocated=b.allocated, available=b.on_hand - b.allocated, version=b.version)
             for b, description in rows]
    return Page[InventoryOut](items=items, total=total, page=page, page_size=page_size)


@router.post("/inventory/{warehouse_id}/{sku}/adjust", response_model=InventoryOut, summary="Adjust on-hand stock with a reason (manager)")
async def adjust(warehouse_id: str, sku: str, payload: AdjustIn, request: Request,
                 principal: Annotated[Principal, Depends(require_roles(*MANAGER_ROLES))]) -> InventoryOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            balance = await service.adjust(session, tenant_id=principal.tenant_id, warehouse_id=warehouse_id, sku=sku,
                                           delta=payload.delta, reason=payload.reason,
                                           actor=principal.username or principal.subject, correlation_id=_correlation())
        except service.DomainError as error:
            raise _fail(error) from error
        description = await session.scalar(select(Item.description).where(Item.sku == sku))
    return InventoryOut(warehouse_id=balance.warehouse_id, sku=balance.sku, description=description or "",
                        on_hand=balance.on_hand, allocated=balance.allocated, available=balance.on_hand - balance.allocated,
                        version=balance.version)


@router.get("/movements", response_model=Page[MovementOut], summary="Inventory movement history (newest first)")
async def list_movements(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    sku: str | None = Query(default=None, max_length=64),
    warehouse_id: str | None = Query(default=None, max_length=32),
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[MovementOut]:
    rows, total = await service.movements(session, tenant_id=principal.tenant_id, sku=sku, warehouse_id=warehouse_id,
                                          page=page, page_size=page_size)
    items = [MovementOut.model_validate(row, from_attributes=True) for row in rows]
    return Page[MovementOut](items=items, total=total, page=page, page_size=page_size)


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> DashboardOut:
    return DashboardOut(**await service.dashboard(session, tenant_id=principal.tenant_id))

