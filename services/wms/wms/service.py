"""Warehouse business rules. Callers own the transaction and commit it.

Concurrency: every stock change locks its balance rows with SELECT ... FOR UPDATE, taken in a fixed
(warehouse, sku) order, so concurrent releases and dispatches cannot oversell or deadlock. Database
CHECK constraints back this up: stock never goes negative and never falls below allocation.
"""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from wms.models import Balance, FulfilmentLine, FulfilmentOrder, Item, Movement, Warehouse

OPEN_STATUSES = ("allocated", "picking", "picked", "packed")


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _lock_order(session: AsyncSession, tenant_id: str, order_id: str) -> None:
    # Serialises every state change on one order, so concurrent requests see each other's commits
    # before they check the status. Released automatically at commit or rollback.
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"wms-order:{tenant_id}:{order_id}"})


async def _balance(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, *, lock: bool) -> Balance | None:
    query = select(Balance).where(Balance.tenant_id == tenant_id, Balance.warehouse_id == warehouse_id, Balance.sku == sku)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def _warehouse(session: AsyncSession, tenant_id: str, warehouse_id: str) -> Warehouse:
    warehouse = (
        await session.execute(select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if warehouse is None or not warehouse.active:
        raise DomainError(404, "warehouse_not_found", "Warehouse not found or inactive")
    return warehouse


def _movement(session: AsyncSession, *, tenant_id: str, balance: Balance, order_id: str | None, kind: str, quantity: int,
              actor: str, correlation_id: str, reason: str | None = None) -> None:
    session.add(
        Movement(
            tenant_id=tenant_id, warehouse_id=balance.warehouse_id, sku=balance.sku, order_id=order_id, kind=kind,
            quantity=quantity, on_hand_after=balance.on_hand, allocated_after=balance.allocated, actor=actor,
            reason=reason, correlation_id=correlation_id, created_at=_now(),
        )
    )


def _event(event_type: str, order: FulfilmentOrder, correlation_id: str, extra: dict[str, Any] | None = None) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        correlation_id=correlation_id,
        idempotency_key=f"{event_type}:{order.id}:{order.status}",
        occurred_at=_now(),
        source="wms",
        tenant_id=order.tenant_id,
        payload={
            "order_id": order.id,
            "warehouse_id": order.warehouse_id,
            "status": order.status,
            "lines": [{"sku": line.sku, "allocated": line.allocated, "picked": line.picked, "packed": line.packed}
                      for line in order.lines],
            **(extra or {}),
        },
    )


async def get_order(session: AsyncSession, *, tenant_id: str, order_id: str) -> FulfilmentOrder | None:
    return (
        await session.execute(select(FulfilmentOrder).where(FulfilmentOrder.id == order_id, FulfilmentOrder.tenant_id == tenant_id))
    ).scalar_one_or_none()


async def release_order(
    session: AsyncSession,
    *,
    tenant_id: str,
    order_id: str,
    lines: list[dict[str, Any]],
    warehouse_id: str,
    actor: str,
    correlation_id: str,
) -> tuple[FulfilmentOrder, bool]:
    """Allocate stock for a warehouse order received with its lines. Either every line is allocated or nothing is.

    A repeated release of the same order returns the existing fulfilment order.
    """
    await _lock_order(session, tenant_id, order_id)
    existing = await get_order(session, tenant_id=tenant_id, order_id=order_id)
    if existing is not None:
        return existing, False
    if len({line["sku"] for line in lines}) != len(lines):
        raise DomainError(422, "duplicate_sku", "Each SKU may appear once per order; combine the quantities")
    await _warehouse(session, tenant_id, warehouse_id)

    ordered = sorted(lines, key=lambda line: line["sku"])
    shortages = []
    balances: dict[str, Balance] = {}
    for line in ordered:
        balance = await _balance(session, tenant_id, warehouse_id, line["sku"], lock=True)
        available = 0 if balance is None else balance.on_hand - balance.allocated
        if balance is None or line["quantity"] > available:
            shortages.append({"sku": line["sku"], "requested": line["quantity"], "available": max(available, 0)})
        else:
            balances[line["sku"]] = balance
    if shortages:
        raise DomainError(409, "insufficient_stock", "Not enough available stock in this warehouse", details=shortages)

    now = _now()
    order = FulfilmentOrder(
        id=order_id, tenant_id=tenant_id, warehouse_id=warehouse_id, status="allocated",
        released_by=actor, created_at=now, updated_at=now,
        lines=[
            FulfilmentLine(line_no=number, sku=line["sku"], allocated=line["quantity"], picked=0, packed=0)
            for number, line in enumerate(lines, start=1)
        ],
    )
    session.add(order)
    await session.flush()
    for line in order.lines:
        balance = balances[line.sku]
        balance.allocated += line.allocated
        balance.version += 1
        _movement(session, tenant_id=tenant_id, balance=balance, order_id=order_id, kind="allocate",
                  quantity=line.allocated, actor=actor, correlation_id=correlation_id)
    enqueue(session, _event("inventory.reserved", order, correlation_id, {"order_id": order_id}))
    await session.flush()
    return order, True


async def _require_order(session: AsyncSession, tenant_id: str, order_id: str) -> FulfilmentOrder:
    await _lock_order(session, tenant_id, order_id)
    order = await get_order(session, tenant_id=tenant_id, order_id=order_id)
    if order is None:
        raise DomainError(404, "order_not_found", "Warehouse order not found")
    return order


async def pick(session: AsyncSession, *, tenant_id: str, order_id: str, sku: str, quantity: int, actor: str, correlation_id: str) -> FulfilmentOrder:
    order = await _require_order(session, tenant_id, order_id)
    if order.status not in ("allocated", "picking"):
        raise DomainError(409, "invalid_transition", f"Cannot pick an order in status {order.status}")
    line = next((line for line in order.lines if line.sku == sku), None)
    if line is None:
        raise DomainError(422, "unknown_line", f"{sku} is not on this warehouse order")
    if line.picked + quantity > line.allocated:
        raise DomainError(409, "over_pick", f"Picking {quantity} would exceed the {line.allocated} allocated for {sku}")
    line.picked += quantity
    order.status = "picking"
    order.updated_at = _now()
    balance = await _balance(session, tenant_id, order.warehouse_id, sku, lock=False)
    _movement(session, tenant_id=tenant_id, balance=balance, order_id=order_id, kind="pick", quantity=quantity,
              actor=actor, correlation_id=correlation_id)
    if all(item.picked == item.allocated for item in order.lines):
        order.status = "picked"
        enqueue(session, _event("warehouse.picking_completed", order, correlation_id))
    await session.flush()
    return order


async def pack(session: AsyncSession, *, tenant_id: str, order_id: str, actor: str, correlation_id: str) -> FulfilmentOrder:
    order = await _require_order(session, tenant_id, order_id)
    if order.status != "picked":
        raise DomainError(409, "invalid_transition", f"Only fully picked orders can be packed (status is {order.status})")
    for line in order.lines:
        line.packed = line.picked
    order.status = "packed"
    order.updated_at = _now()
    enqueue(session, _event("warehouse.packing_completed", order, correlation_id, {"actor": actor}))
    await session.flush()
    return order


async def dispatch(session: AsyncSession, *, tenant_id: str, order_id: str, actor: str, correlation_id: str) -> FulfilmentOrder:
    """Remove packed stock from on-hand and allocation. A second dispatch is refused."""
    order = await _require_order(session, tenant_id, order_id)
    if order.status == "dispatched":
        raise DomainError(409, "duplicate_dispatch", "This order has already been dispatched")
    if order.status != "packed":
        raise DomainError(409, "invalid_transition", f"Only packed orders can be dispatched (status is {order.status})")
    from wms.operations import take_stock

    for line in sorted(order.lines, key=lambda l: l.sku):
        await take_stock(session, tenant_id, order.warehouse_id, line.sku, line.packed)
        balance = await _balance(session, tenant_id, order.warehouse_id, line.sku, lock=True)
        balance.on_hand -= line.packed
        balance.allocated -= line.packed
        balance.version += 1
        _movement(session, tenant_id=tenant_id, balance=balance, order_id=order_id, kind="dispatch",
                  quantity=line.packed, actor=actor, correlation_id=correlation_id)
    now = _now()
    order.status = "dispatched"
    order.dispatched_at = now
    order.dispatched_by = actor
    order.updated_at = now
    enqueue(session, _event("warehouse.order_dispatched", order, correlation_id, {"dispatched_by": actor}))
    await session.flush()
    return order


async def adjust(session: AsyncSession, *, tenant_id: str, warehouse_id: str, sku: str, delta: int, reason: str,
                 actor: str, correlation_id: str) -> Balance:
    balance = await _balance(session, tenant_id, warehouse_id, sku, lock=True)
    if balance is None:
        raise DomainError(404, "stock_not_found", "No stock record for this warehouse and SKU")
    new_on_hand = balance.on_hand + delta
    if new_on_hand < balance.allocated:
        raise DomainError(409, "would_undercut_allocation", f"Adjustment would leave {new_on_hand} on hand, below the {balance.allocated} allocated")
    from wms.operations import add_adjustment_lot, take_stock

    if delta > 0:
        await add_adjustment_lot(session, tenant_id, warehouse_id, sku, delta)
    elif delta < 0:
        await take_stock(session, tenant_id, warehouse_id, sku, -delta)
    balance.on_hand = new_on_hand
    balance.version += 1
    _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="adjustment", quantity=delta,
              actor=actor, correlation_id=correlation_id, reason=reason)
    await session.flush()
    return balance


async def list_orders(session: AsyncSession, *, tenant_id: str, status: str | None, q: str | None, sort: str, direction: str,
                      page: int, page_size: int):
    conditions = [FulfilmentOrder.tenant_id == tenant_id]
    if status:
        conditions.append(FulfilmentOrder.status == status)
    if q:
        conditions.append(or_(FulfilmentOrder.id.ilike(f"%{q.strip()}%"), FulfilmentOrder.warehouse_id.ilike(f"%{q.strip()}%")))
    columns = {"id": FulfilmentOrder.id, "status": FulfilmentOrder.status, "created_at": FulfilmentOrder.created_at,
               "warehouse_id": FulfilmentOrder.warehouse_id}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(FulfilmentOrder).where(and_(*conditions)))
    rows = (
        await session.execute(
            select(FulfilmentOrder).where(and_(*conditions)).order_by(order_by, FulfilmentOrder.id)
            .offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()
    return rows, int(total or 0)


async def inventory_rows(session: AsyncSession, *, tenant_id: str, warehouse_id: str | None, q: str | None, sort: str, direction: str,
                         page: int, page_size: int):
    conditions = [Balance.tenant_id == tenant_id]
    if warehouse_id:
        conditions.append(Balance.warehouse_id == warehouse_id)
    if q:
        conditions.append(or_(Balance.sku.ilike(f"%{q.strip()}%"), Item.description.ilike(f"%{q.strip()}%")))
    base = select(Balance, Item.description).join(Item, Item.sku == Balance.sku).where(and_(*conditions))
    columns = {"sku": Balance.sku, "warehouse_id": Balance.warehouse_id, "on_hand": Balance.on_hand,
               "allocated": Balance.allocated}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Balance).join(Item, Item.sku == Balance.sku).where(and_(*conditions)))
    rows = (await session.execute(base.order_by(order_by, Balance.warehouse_id, Balance.sku).offset((page - 1) * page_size).limit(page_size))).all()
    return rows, int(total or 0)


async def movements(session: AsyncSession, *, tenant_id: str, sku: str | None, warehouse_id: str | None, page: int, page_size: int):
    conditions = [Movement.tenant_id == tenant_id]
    if sku:
        conditions.append(Movement.sku == sku)
    if warehouse_id:
        conditions.append(Movement.warehouse_id == warehouse_id)
    total = await session.scalar(select(func.count()).select_from(Movement).where(and_(*conditions)))
    rows = (
        await session.execute(
            select(Movement).where(and_(*conditions)).order_by(Movement.id.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()
    return rows, int(total or 0)


async def dashboard(session: AsyncSession, *, tenant_id: str) -> dict[str, Any]:
    stock = (
        await session.execute(
            select(Balance.sku, Item.description, func.sum(Balance.on_hand), func.sum(Balance.allocated))
            .join(Item, Item.sku == Balance.sku).where(Balance.tenant_id == tenant_id)
            .group_by(Balance.sku, Item.description).order_by(Balance.sku)
        )
    ).all()
    availability = [
        {"sku": sku, "description": description, "on_hand": int(on_hand), "allocated": int(allocated),
         "available": int(on_hand) - int(allocated)}
        for sku, description, on_hand, allocated in stock
    ]
    status_rows = (
        await session.execute(select(FulfilmentOrder.status, func.count()).where(FulfilmentOrder.tenant_id == tenant_id)
                              .group_by(FulfilmentOrder.status))
    ).all()
    by_status = {status: int(count) for status, count in status_rows}
    dispatched = by_status.get("dispatched", 0)
    total = sum(by_status.values())
    utilisation = await session.execute(
        select(Balance.warehouse_id, func.sum(Balance.on_hand), func.sum(Balance.allocated))
        .where(Balance.tenant_id == tenant_id).group_by(Balance.warehouse_id).order_by(Balance.warehouse_id)
    )
    from wms.ops_models import Bin, LotBalance

    shortages = [
        {"warehouse_id": wid, "sku": sku, "available": int(on_hand) - int(allocated), "reorder_point": reorder_point}
        for wid, sku, on_hand, allocated, reorder_point in (await session.execute(
            select(Balance.warehouse_id, Balance.sku, Balance.on_hand, Balance.allocated, Item.reorder_point)
            .join(Item, Item.sku == Balance.sku).where(Balance.tenant_id == tenant_id, Item.reorder_point > 0,
                                                       Balance.on_hand - Balance.allocated < Item.reorder_point)
            .order_by(Balance.warehouse_id, Balance.sku))).all()
    ]
    picked = (await session.execute(
        select(func.coalesce(func.sum(FulfilmentLine.picked), 0), func.coalesce(func.sum(FulfilmentLine.allocated), 0))
        .join(FulfilmentOrder, FulfilmentOrder.id == FulfilmentLine.order_id)
        .where(FulfilmentOrder.tenant_id == tenant_id, FulfilmentOrder.status == "dispatched"))).one()
    pending_units = await session.scalar(
        select(func.coalesce(func.sum(FulfilmentLine.allocated - FulfilmentLine.picked), 0))
        .join(FulfilmentOrder, FulfilmentOrder.id == FulfilmentLine.order_id)
        .where(FulfilmentOrder.tenant_id == tenant_id, FulfilmentOrder.status.in_(("allocated", "picking"))))
    timings = (await session.execute(select(FulfilmentOrder.created_at, FulfilmentOrder.dispatched_at).where(
        FulfilmentOrder.tenant_id == tenant_id, FulfilmentOrder.status == "dispatched", FulfilmentOrder.dispatched_at.is_not(None)))).all()
    hours = [(dispatched - created).total_seconds() / 3600 for created, dispatched in timings if created]
    capacity = dict((await session.execute(select(Bin.warehouse_id, func.sum(Bin.capacity)).where(Bin.tenant_id == tenant_id)
                                           .group_by(Bin.warehouse_id))).all())
    stored = dict((await session.execute(select(Bin.warehouse_id, func.sum(LotBalance.on_hand)).select_from(LotBalance).join(Bin, Bin.id == LotBalance.bin_id)
                                         .where(LotBalance.tenant_id == tenant_id, Bin.zone != "DAMAGE")
                                         .group_by(Bin.warehouse_id))).all())
    utilisation_by_bins = [
        {"warehouse_id": wid, "stored_units": int(stored.get(wid, 0) or 0), "capacity_units": int(cap or 0),
         "utilisation_percent": str(round(int(stored.get(wid, 0) or 0) * 100 / int(cap), 1)) if cap else "0.0"}
        for wid, cap in sorted(capacity.items())
    ]
    return {
        "inventory_availability": availability,
        "orders_by_status": by_status,
        "pending_picks": by_status.get("allocated", 0) + by_status.get("picking", 0),
        "pending_pick_units": int(pending_units or 0),
        "awaiting_dispatch": by_status.get("packed", 0),
        "dispatched_orders": dispatched,
        "fulfilment_rate_percent": str(round(dispatched * 100 / total, 1) if total else 0.0),
        "picking_accuracy_percent": str(round(int(picked[0]) * 100 / int(picked[1]), 1)) if int(picked[1]) else "0.0",
        "average_hours_to_dispatch": str(round(sum(hours) / len(hours), 1)) if hours else None,
        "warehouse_utilisation": utilisation_by_bins,
        "stock_shortages": shortages,
        "allocated_share_by_warehouse": [
            {"warehouse_id": wid, "on_hand": int(on_hand), "allocated": int(allocated),
             "allocated_percent": str(round(int(allocated) * 100 / int(on_hand), 1)) if on_hand else "0.0"}
            for wid, on_hand, allocated in utilisation.all()
        ],
    }
