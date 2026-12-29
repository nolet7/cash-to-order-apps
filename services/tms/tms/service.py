"""Transport business rules. Callers own the transaction and commit it.

Every state change appends a timeline event. Outbound facts that other services need (in transit,
delayed, delivered) are staged in the outbox, in the same transaction as the change.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import and_, case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from tms.models import Carrier, Driver, Shipment, ShipmentEvent, Vehicle

CLOSED = ("delivered", "cancelled")
EXCEPTION_TYPES = {
    "carrier_mechanical_failure": "Carrier mechanical failure",
    "weather_delay": "Weather delay",
    "missed_appointment": "Missed delivery appointment",
    "traffic_delay": "Traffic delay",
    "damaged_shipment": "Damaged shipment",
    "partial_delivery": "Partial delivery",
    "incorrect_address": "Incorrect delivery address",
    "carrier_cancellation": "Carrier cancellation",
}
LEGACY_STATUSES = ("pending", "scheduled", "in_transit", "delayed", "delivered")
LEGACY_TZ = timezone(timedelta(hours=-5))  # the legacy simulator reported every time in this offset


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _shipment_event(session: AsyncSession, shipment: Shipment, event_type: str, actor: str, correlation_id: str,
                    detail: str | None = None) -> None:
    session.add(ShipmentEvent(tenant_id=shipment.tenant_id, shipment_id=shipment.id, event_type=event_type,
                              status=shipment.status, detail=detail, eta=shipment.eta, actor=actor,
                              correlation_id=correlation_id, created_at=_now()))


def _fact(event_type: str, shipment: Shipment, correlation_id: str, extra: dict[str, Any] | None = None) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        correlation_id=correlation_id,
        idempotency_key=f"{event_type}:{shipment.id}:{uuid.uuid4().hex}",
        occurred_at=_now(),
        source="tms",
        tenant_id=shipment.tenant_id,
        payload={
            "shipment_id": shipment.id,
            "order_id": shipment.order_id,
            "status": shipment.status,
            "carrier_id": shipment.carrier_id,
            "eta": shipment.eta.isoformat() if shipment.eta else None,
            **(extra or {}),
        },
    )


async def get_shipment(session: AsyncSession, *, tenant_id: str, shipment_id: str) -> Shipment | None:
    return (
        await session.execute(select(Shipment).where(Shipment.id == shipment_id, Shipment.tenant_id == tenant_id))
    ).scalar_one_or_none()


async def _require(session: AsyncSession, tenant_id: str, shipment_id: str) -> Shipment:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    return shipment


async def create_shipment(session: AsyncSession, *, tenant_id: str, order_id: str, warehouse_id: str,
                          correlation_id: str) -> tuple[Shipment, bool]:
    """Create the shipment for an order. A repeated request for the same order returns the original shipment.
    The carrier is preselected deterministically; the planner can reassign it."""
    existing = (
        await session.execute(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.order_id == order_id))
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    carriers = list((await session.execute(select(Carrier).where(Carrier.tenant_id == tenant_id, Carrier.active.is_(True)).order_by(Carrier.id))).scalars())
    if not carriers:
        raise DomainError(503, "no_carriers", "No active carriers are configured")
    carrier = carriers[sum(ord(ch) for ch in order_id) % len(carriers)]
    number = (await session.execute(text("SELECT nextval('shipment_seq')"))).scalar_one()
    now = _now()
    shipment = Shipment(
        id=f"SHP-{number}", tenant_id=tenant_id, order_id=order_id, warehouse_id=warehouse_id, carrier_id=carrier.id,
        status="pending", tracking_number=f"{carrier.scac}-{number}", freight_cost=Decimal("0.00"),
        partial=False, created_at=now, updated_at=now,
    )
    session.add(shipment)
    await session.flush()
    _shipment_event(session, shipment, "shipment_created", "system", correlation_id, f"Created for warehouse {warehouse_id}")
    enqueue(session, _fact("shipment.created", shipment, correlation_id))
    await session.flush()
    return shipment, True


async def assign(session: AsyncSession, *, tenant_id: str, shipment_id: str, carrier_id: str, vehicle_id: str | None,
                 driver_id: str | None, actor: str, correlation_id: str) -> Shipment:
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status != "pending":
        raise DomainError(409, "invalid_transition", f"Only pending shipments can be assigned (status is {shipment.status})")
    carrier = (await session.execute(select(Carrier).where(Carrier.id == carrier_id, Carrier.tenant_id == tenant_id, Carrier.active.is_(True)))).scalar_one_or_none()
    if carrier is None:
        raise DomainError(422, "unknown_carrier", "Carrier not found or inactive")
    if vehicle_id:
        vehicle = (await session.execute(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.carrier_id == carrier_id, Vehicle.active.is_(True)))).scalar_one_or_none()
        if vehicle is None:
            raise DomainError(422, "unknown_vehicle", "Vehicle does not belong to this carrier")
    if driver_id:
        driver = (await session.execute(select(Driver).where(Driver.id == driver_id, Driver.carrier_id == carrier_id))).scalar_one_or_none()
        if driver is None:
            raise DomainError(422, "unknown_driver", "Driver does not belong to this carrier")
    shipment.carrier_id = carrier_id
    shipment.vehicle_id = vehicle_id
    shipment.driver_id = driver_id
    shipment.status = "scheduled"
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "carrier_assigned", actor, correlation_id, carrier.name)
    await session.flush()
    return shipment


async def pickup(session: AsyncSession, *, tenant_id: str, shipment_id: str, actor: str, correlation_id: str) -> Shipment:
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status != "scheduled":
        raise DomainError(409, "invalid_transition", f"Pickup needs a scheduled shipment (status is {shipment.status})")
    shipment.status = "in_transit"
    shipment.pickup_at = _now()
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "pickup_confirmed", actor, correlation_id)
    enqueue(session, _fact("shipment.in_transit", shipment, correlation_id))
    await session.flush()
    return shipment


async def report_exception(session: AsyncSession, *, tenant_id: str, shipment_id: str, exception_type: str, detail: str | None,
                           actor: str, correlation_id: str) -> Shipment:
    if exception_type not in EXCEPTION_TYPES:
        raise DomainError(422, "unknown_exception_type", "Unknown exception type")
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status in CLOSED:
        raise DomainError(409, "invalid_transition", f"A {shipment.status} shipment cannot take an exception")
    text_detail = (detail or EXCEPTION_TYPES[exception_type])[:300]
    shipment.exception_type = exception_type
    shipment.exception = text_detail
    shipment.updated_at = _now()
    from tms.ext import record_exception

    await record_exception(session, shipment, exception_type, text_detail, actor)
    if exception_type == "carrier_cancellation":
        shipment.status = "cancelled"
        _shipment_event(session, shipment, "carrier_cancelled", actor, correlation_id, text_detail)
        await session.flush()
        return shipment
    shipment.status = "delayed"
    _shipment_event(session, shipment, "exception_reported", actor, correlation_id, text_detail)
    enqueue(session, _fact("shipment.delayed", shipment, correlation_id, {"exception_type": exception_type}))
    await session.flush()
    return shipment


async def update_eta(session: AsyncSession, *, tenant_id: str, shipment_id: str, eta: datetime, reason: str | None,
                     actor: str, correlation_id: str) -> Shipment:
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status in CLOSED:
        raise DomainError(409, "invalid_transition", f"A {shipment.status} shipment cannot be rescheduled")
    shipment.eta = eta
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "eta_updated", actor, correlation_id, reason)
    await session.flush()
    return shipment


async def deliver(session: AsyncSession, *, tenant_id: str, shipment_id: str, recipient: str, partial: bool,
                  actor: str, correlation_id: str) -> Shipment:
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status not in ("in_transit", "delayed"):
        raise DomainError(409, "invalid_transition", f"Only shipments in transit can be delivered (status is {shipment.status})")
    now = _now()
    shipment.status = "delivered"
    shipment.delivered_at = now
    shipment.recipient = recipient
    shipment.partial = partial
    shipment.updated_at = now
    if partial:
        shipment.exception_type = "partial_delivery"
        shipment.exception = "Delivered in part; balance to follow"
    on_time = shipment.eta is not None and now <= shipment.eta
    _shipment_event(session, shipment, "delivered", actor, correlation_id, f"Received by {recipient}" + (" (partial)" if partial else ""))
    enqueue(session, _fact("shipment.delivered", shipment, correlation_id, {"on_time": on_time, "partial": partial}))
    await session.flush()
    return shipment


async def cancel(session: AsyncSession, *, tenant_id: str, shipment_id: str, reason: str, actor: str, correlation_id: str) -> Shipment:
    shipment = await _require(session, tenant_id, shipment_id)
    if shipment.status not in ("pending", "scheduled"):
        raise DomainError(409, "invalid_transition", f"Only pending or scheduled shipments can be cancelled (status is {shipment.status})")
    shipment.status = "cancelled"
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "cancelled", actor, correlation_id, reason)
    await session.flush()
    return shipment


async def legacy_update(session: AsyncSession, *, tenant_id: str, order_id: str, status: str, exception: str | None,
                        eta: datetime | None, actor: str, correlation_id: str) -> Shipment:
    """The legacy simulator's PATCH: any status, with the same refusal to revert a delivered shipment."""
    shipment = (
        await session.execute(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.order_id == order_id))
    ).scalar_one_or_none()
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    if shipment.status == "delivered" and status != "delivered":
        raise DomainError(409, "invalid_transition", "Delivered shipment cannot revert")
    shipment.status = status
    shipment.exception = exception
    if exception is None:
        shipment.exception_type = None
    if eta is not None:
        shipment.eta = eta
    shipment.updated_at = _now()
    if status == "delivered" and shipment.delivered_at is None:
        shipment.delivered_at = _now()
    _shipment_event(session, shipment, "legacy_update", actor, correlation_id, exception)
    if status == "delayed":
        enqueue(session, _fact("shipment.delayed", shipment, correlation_id))
    elif status == "in_transit":
        enqueue(session, _fact("shipment.in_transit", shipment, correlation_id))
    elif status == "delivered":
        enqueue(session, _fact("shipment.delivered", shipment, correlation_id, {"on_time": None, "partial": False}))
    await session.flush()
    return shipment


async def events_for(session: AsyncSession, shipment_id: str) -> list[ShipmentEvent]:
    return list(
        (await session.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == shipment_id).order_by(ShipmentEvent.id))).scalars()
    )


async def list_shipments(session: AsyncSession, *, tenant_id: str, status: str | None, carrier_id: str | None, q: str | None,
                         sort: str, direction: str, page: int, page_size: int):
    conditions = [Shipment.tenant_id == tenant_id]
    if status:
        conditions.append(Shipment.status == status)
    if carrier_id:
        conditions.append(Shipment.carrier_id == carrier_id)
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(Shipment.id.ilike(pattern) | Shipment.order_id.ilike(pattern) | Shipment.tracking_number.ilike(pattern))
    columns = {"id": Shipment.id, "status": Shipment.status, "eta": Shipment.eta, "created_at": Shipment.created_at, "carrier_id": Shipment.carrier_id}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Shipment).where(and_(*conditions)))
    rows = (
        await session.execute(
            select(Shipment, Carrier.name).join(Carrier, Carrier.id == Shipment.carrier_id).where(and_(*conditions))
            .order_by(order_by, Shipment.id).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return [(s, name) for s, name in rows], int(total or 0)


async def shipment_with_carrier(session: AsyncSession, tenant_id: str, shipment: Shipment) -> str:
    return (await session.execute(select(Carrier.name).where(Carrier.id == shipment.carrier_id, Carrier.tenant_id == tenant_id))).scalar_one()


async def carrier_performance(session: AsyncSession, *, tenant_id: str) -> list[dict[str, Any]]:
    delivered = Shipment.status == "delivered"
    on_time = and_(delivered, Shipment.eta.isnot(None), Shipment.delivered_at <= Shipment.eta)
    timed = and_(delivered, Shipment.eta.isnot(None))
    rows = (
        await session.execute(
            select(
                Carrier.id,
                Carrier.name,
                func.count(Shipment.id),
                func.count(case((delivered, 1))),
                func.count(case((on_time, 1))),
                func.count(case((timed, 1))),
                func.avg(case((delivered, func.extract("epoch", Shipment.delivered_at - Shipment.created_at) / 86400))),
                func.coalesce(func.sum(Shipment.freight_cost), 0),
                func.count(case((Shipment.exception_type.isnot(None), 1))),
            )
            .outerjoin(Shipment, and_(Shipment.carrier_id == Carrier.id, Shipment.tenant_id == tenant_id))
            .where(Carrier.tenant_id == tenant_id)
            .group_by(Carrier.id, Carrier.name).order_by(Carrier.id)
        )
    ).all()
    return [
        {
            "carrier_id": cid, "carrier": name, "shipments": int(total), "delivered": int(done),
            "on_time_percent": str(round(int(ontime) * 100 / int(timed_count), 1)) if timed_count else None,
            "average_transit_days": str(round(float(avg_days), 1)) if avg_days is not None else None,
            "freight_cost": str(Decimal(freight).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)),
            "exceptions": int(exceptions),
        }
        for cid, name, total, done, ontime, timed_count, avg_days, freight, exceptions in rows
    ]


async def dashboard(session: AsyncSession, *, tenant_id: str) -> dict[str, Any]:
    by_status = {status: int(count) for status, count in (await session.execute(
        select(Shipment.status, func.count()).where(Shipment.tenant_id == tenant_id).group_by(Shipment.status))).all()}
    delivered = Shipment.status == "delivered"
    on_time_count = await session.scalar(select(func.count()).select_from(Shipment).where(
        Shipment.tenant_id == tenant_id, delivered, Shipment.eta.isnot(None), Shipment.delivered_at <= Shipment.eta))
    timed_count = await session.scalar(select(func.count()).select_from(Shipment).where(
        Shipment.tenant_id == tenant_id, delivered, Shipment.eta.isnot(None)))
    avg_days = await session.scalar(select(func.avg(func.extract("epoch", Shipment.delivered_at - Shipment.created_at) / 86400)).where(
        Shipment.tenant_id == tenant_id, delivered))
    freight = await session.scalar(select(func.coalesce(func.sum(Shipment.freight_cost), 0)).where(Shipment.tenant_id == tenant_id))
    open_exceptions = await session.scalar(select(func.count()).select_from(Shipment).where(
        Shipment.tenant_id == tenant_id, Shipment.exception_type.isnot(None), Shipment.status.notin_(CLOSED)))
    return {
        "by_status": by_status,
        "active_shipments": sum(by_status.get(s, 0) for s in ("scheduled", "in_transit", "delayed")),
        "delayed_shipments": by_status.get("delayed", 0),
        "on_time_percent": str(round(int(on_time_count or 0) * 100 / int(timed_count), 1)) if timed_count else None,
        "average_transit_days": str(round(float(avg_days), 1)) if avg_days is not None else None,
        "freight_cost_total": str(Decimal(freight).quantize(Decimal("0.01"))),
        "open_exceptions": int(open_exceptions or 0),
    }
