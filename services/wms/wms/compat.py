"""/v1 compatibility routes reproducing the legacy warehouse simulator's shapes (contracts/legacy).

- A warehouse order is flattened from its first line, as the legacy simulator modelled one SKU per order.
- /v1/warehouse/orders/{id}/dispatch keeps the legacy one-call behaviour: packs a fully picked order
  and dispatches it.
- /v1/inventory keeps the legacy per-SKU totals. Allocated now counts open allocations only, so a
  dispatched order no longer shows as allocated (the one intended change, recorded in the status file).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from wms import service
from wms.api import READ_ROLES, WORK_ROLES, _session
from wms.models import Balance, FulfilmentOrder, Item
from pydantic import BaseModel, ConfigDict, Field


router = APIRouter(prefix="/v1", tags=["legacy-v1"])


class LegacyPickIn(BaseModel):
    """The legacy simulator took only a quantity; the line is implied by the single-SKU order."""

    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0, le=1_000_000)
SessionDep = Annotated[AsyncSession, Depends(_session)]


def _flatten(order: FulfilmentOrder) -> dict:
    first = order.lines[0]
    return {
        "id": order.id,
        "sku": first.sku,
        "allocated": first.allocated,
        "picked": first.picked,
        "packed": first.packed,
        "dispatched": order.status == "dispatched",
        "warehouse": order.warehouse_id,
    }


def _legacy_error(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, error.message)


@router.get("/warehouse/orders")
async def legacy_orders(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    orders = list(
        (await session.execute(select(FulfilmentOrder).where(FulfilmentOrder.tenant_id == principal.tenant_id).order_by(FulfilmentOrder.id))).scalars()
    )
    return [_flatten(order) for order in orders]


@router.get("/warehouse/orders/{order_id}")
async def legacy_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    if order is None:
        raise HTTPException(404, "Warehouse order not found")
    return _flatten(order)


@router.post("/warehouse/orders/{order_id}/pick")
async def legacy_pick(order_id: str, payload: LegacyPickIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
        if order is None:
            raise HTTPException(404, "Warehouse order not found")
        if order.status == "dispatched":
            raise HTTPException(409, "Cannot pick a dispatched order")
        try:
            order = await service.pick(session, tenant_id=principal.tenant_id, order_id=order_id, sku=order.lines[0].sku,
                                       quantity=payload.quantity, actor=principal.username or principal.subject,
                                       correlation_id=request.headers.get("x-correlation-id", "legacy-pick-request"))
        except service.DomainError as error:
            if error.code == "over_pick":
                raise HTTPException(409, "Picked quantity would exceed allocation") from error
            raise _legacy_error(error) from error
        return _flatten(order)


@router.post("/warehouse/orders/{order_id}/dispatch")
async def legacy_dispatch(order_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*WORK_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
        if order is None:
            raise HTTPException(404, "Warehouse order not found")
        if order.status == "dispatched":
            raise HTTPException(409, "Already dispatched")
        if order.status != "picked":
            raise HTTPException(409, "Cannot dispatch until all allocated units are picked")
        actor = principal.username or principal.subject
        correlation = request.headers.get("x-correlation-id", "legacy-dispatch-request")
        try:
            await service.pack(session, tenant_id=principal.tenant_id, order_id=order_id, actor=actor, correlation_id=correlation)
            order = await service.dispatch(session, tenant_id=principal.tenant_id, order_id=order_id, actor=actor, correlation_id=correlation)
        except service.DomainError as error:
            raise _legacy_error(error) from error
        return _flatten(order)


@router.get("/inventory")
async def legacy_inventory(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    rows = (
        await session.execute(
            select(Balance.sku, Item.description, func.sum(Balance.on_hand), func.sum(Balance.allocated))
            .join(Item, Item.sku == Balance.sku).where(Balance.tenant_id == principal.tenant_id)
            .group_by(Balance.sku, Item.description).order_by(Balance.sku)
        )
    ).all()
    return [{"id": sku, "description": description, "on_hand": int(on_hand), "allocated": int(allocated)}
            for sku, description, on_hand, allocated in rows]
