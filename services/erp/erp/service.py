"""Sales order business logic. Callers own the transaction and commit it."""
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from erp.models import SalesOrder
from erp.schemas import SalesOrderCreate

CENTS = Decimal("0.01")
PRICE_PLACES = Decimal("0.0001")


def money(value: Decimal) -> str:
    """Decimal money as a string (ADR 0005, /v2 policy)."""
    return str(value.quantize(CENTS, rounding=ROUND_HALF_EVEN))


def order_payload(order: SalesOrder) -> dict[str, Any]:
    return {
        "id": order.id,
        "tenant_id": order.tenant_id,
        "customer_id": order.customer_id,
        "product_sku": order.product_sku,
        "quantity": order.quantity,
        "unit_price": str(order.unit_price),
        "total_amount": money(order.total_amount),
        "currency": order.currency,
        "status": order.status,
        "created_at": order.created_at.isoformat(),
    }


async def _find_by_key(session: AsyncSession, tenant_id: str, idempotency_key: str) -> SalesOrder | None:
    result = await session.execute(
        select(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.idempotency_key == idempotency_key)
    )
    return result.scalar_one_or_none()


async def create_sales_order(
    session: AsyncSession,
    *,
    tenant_id: str,
    idempotency_key: str,
    correlation_id: str,
    data: SalesOrderCreate,
) -> tuple[SalesOrder, bool]:
    """Create a draft order and its ``sales_order.created`` event in one transaction.

    Returns ``(order, created)``. A repeated idempotency key returns the original order with
    ``created=False`` and writes nothing new.
    """
    existing = await _find_by_key(session, tenant_id, idempotency_key)
    if existing is not None:
        return existing, False

    now = datetime.now(timezone.utc)
    unit_price = data.unit_price.quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN)
    order = SalesOrder(
        id="SO-" + uuid.uuid4().hex[:12].upper(),
        tenant_id=tenant_id,
        idempotency_key=idempotency_key,
        customer_id=data.customer_id,
        product_sku=data.product_sku,
        quantity=data.quantity,
        unit_price=unit_price,
        total_amount=(Decimal(data.quantity) * unit_price).quantize(CENTS, rounding=ROUND_HALF_EVEN),
        currency=data.currency,
        status="draft",
        created_at=now,
    )
    try:
        # A savepoint keeps the caller's transaction usable if a concurrent request won the race.
        async with session.begin_nested():
            session.add(order)
            await session.flush()
            enqueue(
                session,
                EventEnvelope(
                    event_type="sales_order.created",
                    correlation_id=correlation_id,
                    idempotency_key=f"sales_order.created:{order.id}",
                    occurred_at=now,
                    source="erp",
                    tenant_id=tenant_id,
                    payload=order_payload(order),
                ),
            )
            await session.flush()
    except IntegrityError:
        winner = await _find_by_key(session, tenant_id, idempotency_key)
        if winner is None:
            raise
        return winner, False
    return order, True


async def get_sales_order(session: AsyncSession, *, tenant_id: str, order_id: str) -> SalesOrder | None:
    """Tenant-scoped lookup. Another tenant's order is indistinguishable from a missing one."""
    result = await session.execute(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id))
    return result.scalar_one_or_none()
