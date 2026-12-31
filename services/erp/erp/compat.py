"""/v1 compatibility routes that reproduce the legacy simulator's response shapes.

Contract (see contracts/legacy/ and tests/test_legacy_contract.py):
- /v1/orders returns a plain array (the portal worklist depends on that), not a page envelope.
- Money fields are JSON numbers (ADR 0005), so legacy consumers keep working unchanged.
- The legacy order is flattened from its first line; multi-line orders expose line one here.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from erp import service
from erp.api import READ_ROLES, _session
from erp.models import SalesOrder

router = APIRouter(prefix="/v1", tags=["legacy-v1"])
SessionDep = Annotated[AsyncSession, Depends(_session)]


def _flatten(order: SalesOrder, descriptions: dict[str, str]) -> dict:
    first = order.lines[0] if order.lines else None
    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "product": descriptions.get(first.product_sku, "") if first else "",
        "quantity": first.quantity if first else 0,
        "unit": first.uom if first else "",
        "status": order.status,
        "unit_price": float(first.unit_price) if first else 0.0,
        "currency": order.currency,
        "requested_delivery": order.requested_delivery.isoformat() if order.requested_delivery else "",
    }


@router.get("/orders")
async def legacy_orders(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    orders = list(
        (await session.execute(select(SalesOrder).where(SalesOrder.tenant_id == principal.tenant_id).order_by(SalesOrder.id))).scalars()
    )
    skus = {order.lines[0].product_sku for order in orders if order.lines}
    descriptions = await service.product_descriptions(session, principal.tenant_id, skus)
    return [_flatten(order, descriptions) for order in orders]


@router.get("/orders/{order_id}")
async def legacy_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    descriptions = await service.product_descriptions(session, principal.tenant_id, {line.product_sku for line in order.lines})
    return _flatten(order, descriptions)


@router.get("/invoices/order/{order_id}")
async def legacy_invoices_for_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    invoices = await service.invoices_for_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    return [
        {
            "id": invoice.id,
            "order_id": invoice.order_id,
            "amount": float(invoice.amount),
            "currency": invoice.currency,
            "status": invoice.status,
        }
        for invoice in invoices
    ]

