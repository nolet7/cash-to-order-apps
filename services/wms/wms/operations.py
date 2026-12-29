"""Warehouse operations: bins, lots, receiving and putaway, transfers, cycle counts, damage, and returns.

Callers own the transaction and commit it. Each operation updates the aggregate stock balance and the lot balances
together, and writes a stock movement, so the invariant in ops_models.py holds after every committed change.
"""
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import and_, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from wms.models import Balance, Item, Warehouse
from wms.ops_models import Bin, CycleCount, DamageReport, LotBalance, Receipt, ReceiptLine, ReplenishmentTask, Return, Transfer
from wms.service import DomainError, _balance, _movement, _warehouse

SELLABLE = ("RECEIVING", "STORAGE", "PICK")
ZONE_PLAN = ((1, 10, "RECEIVING"), (11, 80, "STORAGE"), (81, 95, "PICK"), (96, 100, "DAMAGE"))
LEGACY_LOT = "LEGACY"
ADJUSTMENT_LOT = "ADJUST"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event(session: AsyncSession, tenant_id: str, event_type: str, payload: dict[str, Any], key: str) -> None:
    enqueue(session, EventEnvelope(
        event_type=event_type, correlation_id=f"wms-{key}".ljust(8, "0")[:100], idempotency_key=f"{event_type}:{key}",
        occurred_at=_now(), source="wms", tenant_id=tenant_id, payload=payload,
    ))


async def ensure_bins(session: AsyncSession, tenant_id: str) -> int:
    """One hundred bins per warehouse: receiving, storage, pick and damage zones. Existing warehouses keep their bins."""
    warehouses = (await session.execute(select(Warehouse).where(Warehouse.tenant_id == tenant_id))).scalars().all()
    created = 0
    for warehouse in warehouses:
        exists = await session.scalar(select(Bin.id).where(Bin.warehouse_id == warehouse.id).limit(1))
        if exists:
            continue
        for start, end, zone in ZONE_PLAN:
            for number in range(start, end + 1):
                session.add(Bin(id=f"BIN-{warehouse.id}-{number:03d}", tenant_id=tenant_id, warehouse_id=warehouse.id, zone=zone, capacity=1000))
                created += 1
    await session.flush()
    return created


async def _first_bin(session: AsyncSession, tenant_id: str, warehouse_id: str, zone: str) -> Bin:
    row = (await session.execute(select(Bin).where(Bin.tenant_id == tenant_id, Bin.warehouse_id == warehouse_id, Bin.zone == zone)
                                 .order_by(Bin.id).limit(1))).scalar_one_or_none()
    if row is None:
        raise DomainError(409, "no_bins", f"Warehouse {warehouse_id} has no {zone} bin")
    return row


async def _bin(session: AsyncSession, tenant_id: str, bin_id: str) -> Bin:
    row = (await session.execute(select(Bin).where(Bin.tenant_id == tenant_id, Bin.id == bin_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "bin_not_found", "Bin not found")
    return row


async def _lot_at(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, lot: str, bin_id: str) -> LotBalance | None:
    return (await session.execute(select(LotBalance).where(
        LotBalance.tenant_id == tenant_id, LotBalance.warehouse_id == warehouse_id, LotBalance.sku == sku,
        LotBalance.lot_number == lot, LotBalance.bin_id == bin_id).with_for_update())).scalar_one_or_none()


async def _add_lot(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, lot: str, bin_id: str,
                   quantity: int, expiry: date | None = None) -> None:
    row = await _lot_at(session, tenant_id, warehouse_id, sku, lot, bin_id)
    if row is None:
        session.add(LotBalance(tenant_id=tenant_id, warehouse_id=warehouse_id, sku=sku, lot_number=lot, bin_id=bin_id, expiry=expiry, on_hand=quantity))
    else:
        row.on_hand += quantity
        if expiry and row.expiry is None:
            row.expiry = expiry
    await session.flush()


async def _take(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, quantity: int, *, lot: str | None,
                zones: tuple[str, ...] = SELLABLE) -> None:
    """Remove quantity from lot balances, earliest expiry first. A specific lot restricts the choice to that lot."""
    query = (select(LotBalance).join(Bin, Bin.id == LotBalance.bin_id).where(
        LotBalance.tenant_id == tenant_id, LotBalance.warehouse_id == warehouse_id, LotBalance.sku == sku, Bin.zone.in_(zones),
        LotBalance.on_hand > 0))
    if lot is not None:
        query = query.where(LotBalance.lot_number == lot)
    rows = (await session.execute(query.order_by(LotBalance.expiry.is_(None), LotBalance.expiry, LotBalance.id).with_for_update())).scalars().all()
    remaining = quantity
    for row in rows:
        if remaining == 0:
            break
        taken = min(row.on_hand, remaining)
        row.on_hand -= taken
        remaining -= taken
    if remaining:
        raise DomainError(409, "lot_shortage", f"Not enough {sku} in sellable lots at {warehouse_id}")
    await session.flush()


async def _sellable_sum(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str) -> int:
    total = await session.scalar(select(func.coalesce(func.sum(LotBalance.on_hand), 0)).select_from(LotBalance)
                                 .join(Bin, Bin.id == LotBalance.bin_id).where(
                                     LotBalance.tenant_id == tenant_id, LotBalance.warehouse_id == warehouse_id,
                                     LotBalance.sku == sku, Bin.zone.in_(SELLABLE)))
    return int(total or 0)


async def reconcile_lots(session: AsyncSession, tenant_id: str) -> int:
    """Bring lot balances in line with aggregate balances. Stock that predates lot tracking becomes one LEGACY lot;
    any remaining difference is absorbed by the same lot so the invariant holds from here on."""
    adjusted = 0
    balances = (await session.execute(select(Balance).where(Balance.tenant_id == tenant_id))).scalars().all()
    for balance in balances:
        sellable = await _sellable_sum(session, tenant_id, balance.warehouse_id, balance.sku)
        difference = balance.on_hand - sellable
        if difference == 0:
            continue
        bin_row = await _first_bin(session, tenant_id, balance.warehouse_id, "STORAGE")
        if difference > 0:
            await _add_lot(session, tenant_id, balance.warehouse_id, balance.sku, LEGACY_LOT, bin_row.id, difference)
        else:
            await _take(session, tenant_id, balance.warehouse_id, balance.sku, -difference, lot=None)
        adjusted += 1
    return adjusted


async def invariant_holds(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str) -> bool:
    balance = await _balance(session, tenant_id, warehouse_id, sku, lock=False)
    on_hand = 0 if balance is None else balance.on_hand
    return on_hand == await _sellable_sum(session, tenant_id, warehouse_id, sku)


async def _balance_for_update(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str) -> Balance:
    balance = await _balance(session, tenant_id, warehouse_id, sku, lock=True)
    if balance is None:
        balance = Balance(warehouse_id=warehouse_id, sku=sku, tenant_id=tenant_id, on_hand=0, allocated=0, version=0)
        session.add(balance)
        await session.flush()
    return balance


async def _item(session: AsyncSession, tenant_id: str, sku: str) -> Item:
    item = (await session.execute(select(Item).where(Item.tenant_id == tenant_id, Item.sku == sku))).scalar_one_or_none()
    if item is None:
        raise DomainError(422, "unknown_sku", f"Unknown SKU {sku}")
    return item


async def receive(session: AsyncSession, *, tenant_id: str, warehouse_id: str, supplier_reference: str, lines: list[dict],
                  actor: str, correlation_id: str) -> Receipt:
    await _warehouse(session, tenant_id, warehouse_id)
    if await session.scalar(select(Receipt.id).where(Receipt.tenant_id == tenant_id, Receipt.warehouse_id == warehouse_id,
                                                     Receipt.supplier_reference == supplier_reference)):
        raise DomainError(409, "duplicate_receipt", "This supplier reference was already received at this warehouse")
    skus = [line["sku"] for line in lines]
    if len(set(skus)) != len(skus):
        raise DomainError(422, "duplicate_sku", "Each SKU may appear once per receipt; use separate lots as separate lines")
    number = (await session.execute(text("SELECT nextval('receipt_seq')"))).scalar_one()
    receipt = Receipt(id=f"RCV-{number}", tenant_id=tenant_id, warehouse_id=warehouse_id, supplier_reference=supplier_reference,
                      status="open", received_by=actor, received_at=_now())
    session.add(receipt)
    try:
        await session.flush()
    except IntegrityError as error:
        # Two submissions of the same reference can both pass the check above; the unique index settles the race.
        raise DomainError(409, "duplicate_receipt", "This supplier reference was already received at this warehouse") from error
    receiving = await _first_bin(session, tenant_id, warehouse_id, "RECEIVING")
    for index, line in enumerate(lines, start=1):
        await _item(session, tenant_id, line["sku"])
        balance = await _balance_for_update(session, tenant_id, warehouse_id, line["sku"])
        balance.on_hand += line["quantity"]
        balance.version += 1
        _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="receipt", quantity=line["quantity"],
                  actor=actor, correlation_id=correlation_id, reason=f"{receipt.id} lot {line['lot_number']}")
        await _add_lot(session, tenant_id, warehouse_id, line["sku"], line["lot_number"], receiving.id, line["quantity"], line.get("expiry"))
        session.add(ReceiptLine(tenant_id=tenant_id, receipt_id=receipt.id, line_no=index, sku=line["sku"], lot_number=line["lot_number"],
                                expiry=line.get("expiry"), quantity=line["quantity"], receiving_bin_id=receiving.id, putaway_quantity=0))
    await session.flush()
    _event(session, tenant_id, "inventory.received", {"receipt_id": receipt.id, "warehouse_id": warehouse_id}, receipt.id)
    await session.flush()
    return receipt


async def putaway(session: AsyncSession, *, tenant_id: str, receipt_id: str, line_no: int, bin_id: str, quantity: int, actor: str) -> ReceiptLine:
    receipt = (await session.execute(select(Receipt).where(Receipt.tenant_id == tenant_id, Receipt.id == receipt_id))).scalar_one_or_none()
    if receipt is None:
        raise DomainError(404, "receipt_not_found", "Receipt not found")
    line = (await session.execute(select(ReceiptLine).where(ReceiptLine.receipt_id == receipt_id, ReceiptLine.line_no == line_no).with_for_update())).scalar_one_or_none()
    if line is None:
        raise DomainError(404, "receipt_line_not_found", "Receipt line not found")
    target = await _bin(session, tenant_id, bin_id)
    if target.warehouse_id != receipt.warehouse_id or target.zone not in ("STORAGE", "PICK"):
        raise DomainError(422, "invalid_putaway_bin", "Putaway goes to a storage or pick bin in the receiving warehouse")
    if quantity > line.quantity - line.putaway_quantity:
        raise DomainError(422, "over_putaway", "Putaway would exceed the received quantity")
    source = await _lot_at(session, tenant_id, receipt.warehouse_id, line.sku, line.lot_number, line.receiving_bin_id)
    if source is None or source.on_hand < quantity:
        raise DomainError(409, "lot_shortage", "Not enough of this lot in the receiving bin")
    source.on_hand -= quantity
    await _add_lot(session, tenant_id, receipt.warehouse_id, line.sku, line.lot_number, bin_id, quantity, line.expiry)
    line.putaway_quantity += quantity
    if all(r.putaway_quantity == r.quantity for r in (await session.execute(select(ReceiptLine).where(ReceiptLine.receipt_id == receipt_id))).scalars()):
        receipt.status = "put_away"
    await session.flush()
    return line


async def create_transfer(session: AsyncSession, *, tenant_id: str, from_warehouse_id: str, to_warehouse_id: str, sku: str, lot_number: str,
                          quantity: int, actor: str, correlation_id: str) -> Transfer:
    if from_warehouse_id == to_warehouse_id:
        raise DomainError(422, "same_warehouse", "A transfer needs two different warehouses")
    await _warehouse(session, tenant_id, from_warehouse_id)
    await _warehouse(session, tenant_id, to_warehouse_id)
    await _item(session, tenant_id, sku)
    balance = await _balance_for_update(session, tenant_id, from_warehouse_id, sku)
    if balance.on_hand - balance.allocated < quantity:
        raise DomainError(409, "insufficient_available", "Not enough unallocated stock to transfer")
    await _take(session, tenant_id, from_warehouse_id, sku, quantity, lot=lot_number)
    balance.on_hand -= quantity
    balance.version += 1
    _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="transfer_out", quantity=-quantity, actor=actor,
              correlation_id=correlation_id, reason=f"to {to_warehouse_id} lot {lot_number}")
    number = (await session.execute(text("SELECT nextval('transfer_seq')"))).scalar_one()
    transfer = Transfer(id=f"TRF-{number}", tenant_id=tenant_id, from_warehouse_id=from_warehouse_id, to_warehouse_id=to_warehouse_id,
                        sku=sku, lot_number=lot_number, quantity=quantity, status="in_transit", created_by=actor, created_at=_now())
    session.add(transfer)
    await session.flush()
    _event(session, tenant_id, "inventory.transfer_started", {"transfer_id": transfer.id, "sku": sku, "quantity": quantity}, transfer.id)
    await session.flush()
    return transfer


async def receive_transfer(session: AsyncSession, *, tenant_id: str, transfer_id: str, bin_id: str, actor: str, correlation_id: str) -> Transfer:
    transfer = (await session.execute(select(Transfer).where(Transfer.tenant_id == tenant_id, Transfer.id == transfer_id).with_for_update())).scalar_one_or_none()
    if transfer is None:
        raise DomainError(404, "transfer_not_found", "Transfer not found")
    if transfer.status != "in_transit":
        raise DomainError(409, "invalid_transition", "Only in-transit transfers can be received")
    target = await _bin(session, tenant_id, bin_id)
    if target.warehouse_id != transfer.to_warehouse_id or target.zone != "RECEIVING":
        raise DomainError(422, "invalid_receiving_bin", "Transfers are received into a receiving bin at the destination")
    balance = await _balance_for_update(session, tenant_id, transfer.to_warehouse_id, transfer.sku)
    balance.on_hand += transfer.quantity
    balance.version += 1
    _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="transfer_in", quantity=transfer.quantity, actor=actor,
              correlation_id=correlation_id, reason=f"from {transfer.from_warehouse_id} {transfer.id}")
    await _add_lot(session, tenant_id, transfer.to_warehouse_id, transfer.sku, transfer.lot_number, bin_id, transfer.quantity)
    transfer.status, transfer.received_by, transfer.received_at = "received", actor, _now()
    await session.flush()
    _event(session, tenant_id, "inventory.transfer_received", {"transfer_id": transfer.id}, transfer.id)
    await session.flush()
    return transfer


async def open_cycle_count(session: AsyncSession, *, tenant_id: str, warehouse_id: str, bin_id: str, sku: str, lot_number: str, actor: str) -> CycleCount:
    target = await _bin(session, tenant_id, bin_id)
    if target.warehouse_id != warehouse_id:
        raise DomainError(422, "bin_warehouse_mismatch", "The bin belongs to another warehouse")
    lot = await _lot_at(session, tenant_id, warehouse_id, sku, lot_number, bin_id)
    if lot is None:
        raise DomainError(404, "lot_not_found", "No such lot in this bin")
    number = (await session.execute(text("SELECT nextval('cycle_count_seq')"))).scalar_one()
    count = CycleCount(id=f"CC-{number}", tenant_id=tenant_id, warehouse_id=warehouse_id, bin_id=bin_id, sku=sku, lot_number=lot_number,
                       expected=lot.on_hand, status="open", opened_by=actor, created_at=_now())
    session.add(count)
    await session.flush()
    return count


async def submit_cycle_count(session: AsyncSession, *, tenant_id: str, count_id: str, counted: int, actor: str, correlation_id: str) -> CycleCount:
    count = (await session.execute(select(CycleCount).where(CycleCount.tenant_id == tenant_id, CycleCount.id == count_id).with_for_update())).scalar_one_or_none()
    if count is None:
        raise DomainError(404, "count_not_found", "Cycle count not found")
    if count.status != "open":
        raise DomainError(409, "invalid_transition", "This cycle count was already submitted")
    lot = await _lot_at(session, tenant_id, count.warehouse_id, count.sku, count.lot_number, count.bin_id)
    if lot is None:
        raise DomainError(404, "lot_not_found", "The lot no longer exists in this bin")
    variance = counted - lot.on_hand
    zone = (await _bin(session, tenant_id, count.bin_id)).zone
    if variance != 0:
        if lot.on_hand + variance < 0:
            raise DomainError(422, "invalid_count", "The counted quantity cannot leave a lot negative")
        lot.on_hand += variance
        if zone != "DAMAGE":
            balance = await _balance_for_update(session, tenant_id, count.warehouse_id, count.sku)
            if balance.on_hand + variance < balance.allocated:
                raise DomainError(409, "would_undercut_allocation", "The count would leave less than is allocated")
            balance.on_hand += variance
            balance.version += 1
            _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="cycle_count", quantity=variance, actor=actor,
                      correlation_id=correlation_id, reason=f"{count.id} lot {count.lot_number}")
    count.counted, count.variance, count.counted_by, count.status = counted, variance, actor, "counted"
    await session.flush()
    _event(session, tenant_id, "inventory.counted", {"cycle_count_id": count.id, "variance": variance}, count.id)
    await session.flush()
    return count


async def report_damage(session: AsyncSession, *, tenant_id: str, warehouse_id: str, sku: str, lot_number: str, quantity: int,
                        reason: str, actor: str, correlation_id: str) -> DamageReport:
    await _warehouse(session, tenant_id, warehouse_id)
    await _item(session, tenant_id, sku)
    balance = await _balance_for_update(session, tenant_id, warehouse_id, sku)
    if balance.on_hand - quantity < balance.allocated:
        raise DomainError(409, "would_undercut_allocation", "Reporting this damage would leave less than is allocated")
    await _take(session, tenant_id, warehouse_id, sku, quantity, lot=lot_number)
    damage_bin = await _first_bin(session, tenant_id, warehouse_id, "DAMAGE")
    await _add_lot(session, tenant_id, warehouse_id, sku, lot_number, damage_bin.id, quantity)
    balance.on_hand -= quantity
    balance.version += 1
    _movement(session, tenant_id=tenant_id, balance=balance, order_id=None, kind="damage", quantity=-quantity, actor=actor,
              correlation_id=correlation_id, reason=reason[:200])
    number = (await session.execute(text("SELECT nextval('damage_seq')"))).scalar_one()
    report = DamageReport(id=f"DMG-{number}", tenant_id=tenant_id, warehouse_id=warehouse_id, sku=sku, lot_number=lot_number,
                          quantity=quantity, reason=reason, reported_by=actor, created_at=_now())
    session.add(report)
    await session.flush()
    return report


async def record_return(session: AsyncSession, *, tenant_id: str, warehouse_id: str, fulfilment_order_id: str | None, sku: str,
                        lot_number: str, quantity: int, disposition: str, actor: str, correlation_id: str) -> Return:
    await _warehouse(session, tenant_id, warehouse_id)
    await _item(session, tenant_id, sku)
    if disposition == "restock":
        balance = await _balance_for_update(session, tenant_id, warehouse_id, sku)
        balance.on_hand += quantity
        balance.version += 1
        _movement(session, tenant_id=tenant_id, balance=balance, order_id=fulfilment_order_id, kind="return", quantity=quantity,
                  actor=actor, correlation_id=correlation_id, reason=f"lot {lot_number}")
        storage = await _first_bin(session, tenant_id, warehouse_id, "STORAGE")
        await _add_lot(session, tenant_id, warehouse_id, sku, lot_number, storage.id, quantity)
    else:
        damage_bin = await _first_bin(session, tenant_id, warehouse_id, "DAMAGE")
        await _add_lot(session, tenant_id, warehouse_id, sku, lot_number, damage_bin.id, quantity)
    number = (await session.execute(text("SELECT nextval('return_seq')"))).scalar_one()
    row = Return(id=f"RET-{number}", tenant_id=tenant_id, warehouse_id=warehouse_id, fulfilment_order_id=fulfilment_order_id, sku=sku,
                 lot_number=lot_number, quantity=quantity, disposition=disposition, received_by=actor, created_at=_now())
    session.add(row)
    await session.flush()
    _event(session, tenant_id, "inventory.returned", {"return_id": row.id, "disposition": disposition, "quantity": quantity}, row.id)
    await session.flush()
    return row


async def lots_view(session: AsyncSession, *, tenant_id: str, warehouse_id: str | None, sku: str | None) -> list[dict]:
    conditions = [LotBalance.tenant_id == tenant_id]
    if warehouse_id:
        conditions.append(LotBalance.warehouse_id == warehouse_id)
    if sku:
        conditions.append(LotBalance.sku == sku)
    rows = (await session.execute(select(LotBalance, Bin.zone).join(Bin, Bin.id == LotBalance.bin_id).where(and_(*conditions))
                                  .order_by(LotBalance.warehouse_id, LotBalance.sku, LotBalance.lot_number, LotBalance.bin_id))).all()
    return [{"warehouse_id": lot.warehouse_id, "sku": lot.sku, "lot_number": lot.lot_number, "bin_id": lot.bin_id, "zone": zone,
             "expiry": lot.expiry, "on_hand": lot.on_hand} for lot, zone in rows]


async def take_stock(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, quantity: int) -> None:
    """Dispatch and negative adjustments consume sellable lots earliest expiry first."""
    await _take(session, tenant_id, warehouse_id, sku, quantity, lot=None)


async def add_adjustment_lot(session: AsyncSession, tenant_id: str, warehouse_id: str, sku: str, quantity: int) -> None:
    storage = await _first_bin(session, tenant_id, warehouse_id, "STORAGE")
    await _add_lot(session, tenant_id, warehouse_id, sku, ADJUSTMENT_LOT, storage.id, quantity)


async def replenishment_suggestions(session: AsyncSession, *, tenant_id: str) -> list[dict[str, Any]]:
    """Warehouse and SKU pairs whose available stock (on hand less allocated) is below the SKU's reorder point.
    A pair with an open task is not suggested again."""
    rows = (await session.execute(select(Balance, Item).join(Item, Item.sku == Balance.sku).where(
        Balance.tenant_id == tenant_id, Item.reorder_point > 0))).all()
    open_pairs = set((await session.execute(select(ReplenishmentTask.warehouse_id, ReplenishmentTask.sku).where(
        ReplenishmentTask.tenant_id == tenant_id, ReplenishmentTask.status == "open"))).all())
    suggestions = []
    for balance, item in rows:
        available = balance.on_hand - balance.allocated
        if available >= item.reorder_point or (balance.warehouse_id, balance.sku) in open_pairs:
            continue
        quantity = item.replenishment_quantity or item.reorder_point
        suggestions.append({"warehouse_id": balance.warehouse_id, "sku": balance.sku, "available": available,
                            "reorder_point": item.reorder_point, "suggested_quantity": quantity})
    return sorted(suggestions, key=lambda row: (row["warehouse_id"], row["sku"]))


async def create_replenishment_task(session: AsyncSession, *, tenant_id: str, warehouse_id: str, sku: str, quantity: int,
                                    actor: str) -> ReplenishmentTask:
    await _warehouse(session, tenant_id, warehouse_id)
    await _item(session, tenant_id, sku)
    existing = await session.scalar(select(ReplenishmentTask.id).where(
        ReplenishmentTask.tenant_id == tenant_id, ReplenishmentTask.warehouse_id == warehouse_id,
        ReplenishmentTask.sku == sku, ReplenishmentTask.status == "open"))
    if existing:
        raise DomainError(409, "task_open", f"An open replenishment task already exists for {sku} at {warehouse_id}")
    number = (await session.execute(text("SELECT nextval('replenishment_seq')"))).scalar_one()
    task = ReplenishmentTask(id=f"REP-{number}", tenant_id=tenant_id, warehouse_id=warehouse_id, sku=sku, quantity=quantity,
                             status="open", created_by=actor, created_at=_now())
    session.add(task)
    await session.flush()
    return task


async def complete_replenishment_task(session: AsyncSession, *, tenant_id: str, task_id: str, actor: str,
                                      correlation_id: str) -> ReplenishmentTask:
    """Receiving the replenishment stock is a normal receipt, so it moves the balance and the lot together."""
    task = (await session.execute(select(ReplenishmentTask).where(ReplenishmentTask.id == task_id, ReplenishmentTask.tenant_id == tenant_id)
                                  .with_for_update())).scalar_one_or_none()
    if task is None:
        raise DomainError(404, "task_not_found", "Replenishment task not found")
    if task.status != "open":
        raise DomainError(409, "invalid_transition", "Only open replenishment tasks can be completed")
    receipt = await receive(session, tenant_id=tenant_id, warehouse_id=task.warehouse_id, supplier_reference=f"REPL-{task.id}",
                            lines=[{"sku": task.sku, "lot_number": task.id, "quantity": task.quantity, "expiry": None}],
                            actor=actor, correlation_id=correlation_id)
    task.status, task.completed_by, task.completed_at, task.receipt_id = "completed", actor, _now(), receipt.id
    await session.flush()
    return task

