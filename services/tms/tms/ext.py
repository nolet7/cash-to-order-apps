"""Exception history and resolution, rescheduling and appointments, drivers and vehicles, proof of delivery, freight cost
summaries, and tracking history. Callers own the transaction. Every query is tenant-scoped.

Tracking positions are synthetic. The tracking view says so in every response; no real vehicle is located.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base
from tms.models import Carrier, Driver, Shipment, ShipmentEvent, Vehicle
from tms.service import CLOSED, DomainError, _shipment_event, events_for, get_shipment

SYNTHETIC_LABEL = "Synthetic tracking data for demonstration. No real vehicle or location is represented."
KINDS = ("box_truck", "tractor_trailer", "tanker", "van")


class ShipmentException(Base):
    __tablename__ = "shipment_exceptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    shipment_id: Mapped[str] = mapped_column(String(20), ForeignKey("shipments.id"), index=True)
    exception_type: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(300))
    reported_by: Mapped[str] = mapped_column(String(120))
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(12))
    resolution: Mapped[str | None] = mapped_column(String(300), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


EXT_TABLES = (ShipmentException,)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def record_exception(session: AsyncSession, shipment: Shipment, exception_type: str, detail: str, actor: str) -> ShipmentException:
    row = ShipmentException(tenant_id=shipment.tenant_id, shipment_id=shipment.id, exception_type=exception_type, detail=detail,
                            reported_by=actor, reported_at=_now(), status="open")
    session.add(row)
    await session.flush()
    return row


async def backfill_exception_history(session: AsyncSession, tenant_id: str) -> int:
    """Shipments whose exception was recorded before the history table existed get one history row. Idempotent.

    A shipment that has already been delivered or cancelled has nothing left to resolve, so its row is closed.
    """
    shipments = (await session.execute(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.exception_type.is_not(None)))).scalars().all()
    created = 0
    for shipment in shipments:
        already = await session.scalar(select(func.count()).select_from(ShipmentException).where(ShipmentException.shipment_id == shipment.id))
        if already:
            continue
        closed = shipment.status in ("delivered", "cancelled")
        session.add(ShipmentException(
            tenant_id=tenant_id, shipment_id=shipment.id, exception_type=shipment.exception_type, detail=(shipment.exception or shipment.exception_type)[:300],
            reported_by="seed", reported_at=shipment.updated_at or _now(), status="resolved" if closed else "open",
            resolution="Closed when the shipment was delivered or cancelled." if closed else None,
            resolved_by="seed" if closed else None, resolved_at=(shipment.updated_at or _now()) if closed else None,
        ))
        created += 1
    await session.flush()
    return created


async def exceptions_for(session: AsyncSession, *, tenant_id: str, shipment_id: str) -> list[ShipmentException]:
    return list((await session.execute(select(ShipmentException).where(ShipmentException.tenant_id == tenant_id,
                                                                      ShipmentException.shipment_id == shipment_id)
                                       .order_by(ShipmentException.id))).scalars())


async def resolve_exception(session: AsyncSession, *, tenant_id: str, shipment_id: str, exception_id: int, resolution: str,
                            actor: str, correlation_id: str) -> ShipmentException:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    row = (await session.execute(select(ShipmentException).where(ShipmentException.id == exception_id,
                                                                 ShipmentException.tenant_id == tenant_id,
                                                                 ShipmentException.shipment_id == shipment_id).with_for_update())).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "exception_not_found", "Exception not found on this shipment")
    if row.status != "open":
        raise DomainError(409, "invalid_transition", "This exception is already resolved")
    if shipment.status == "cancelled":
        raise DomainError(409, "invalid_transition", "A cancelled shipment's exceptions cannot be resolved")
    row.status, row.resolution, row.resolved_by, row.resolved_at = "resolved", resolution[:300], actor, _now()
    await session.flush()
    still_open = await session.scalar(select(func.count()).select_from(ShipmentException).where(
        ShipmentException.shipment_id == shipment_id, ShipmentException.status == "open"))
    if shipment.status == "delayed" and not still_open:
        shipment.status = "in_transit" if shipment.pickup_at else "scheduled"
        shipment.updated_at = _now()
    _shipment_event(session, shipment, "exception_resolved", actor, correlation_id, resolution[:300])
    await session.flush()
    return row


async def reschedule(session: AsyncSession, *, tenant_id: str, shipment_id: str, eta: datetime, appointment_at: datetime | None,
                     reason: str, actor: str, correlation_id: str) -> Shipment:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    if shipment.status in CLOSED:
        raise DomainError(409, "invalid_transition", f"A {shipment.status} shipment cannot be rescheduled")
    if eta.tzinfo is None or (appointment_at is not None and appointment_at.tzinfo is None):
        raise DomainError(422, "timezone_required", "Times must include a timezone offset")
    shipment.eta = eta
    shipment.appointment_at = appointment_at
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "rescheduled", actor, correlation_id,
                    f"{reason[:200]} | ETA {eta.isoformat()}" + (f" | appointment {appointment_at.isoformat()}" if appointment_at else ""))
    await session.flush()
    return shipment


async def assign_driver(session: AsyncSession, *, tenant_id: str, shipment_id: str, driver_id: str, actor: str,
                        correlation_id: str) -> Shipment:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    if shipment.status in CLOSED:
        raise DomainError(409, "invalid_transition", f"A {shipment.status} shipment cannot take a driver")
    driver = await session.get(Driver, driver_id)
    if driver is None or driver.tenant_id != tenant_id:
        raise DomainError(404, "driver_not_found", "Driver not found")
    if driver.carrier_id != shipment.carrier_id:
        raise DomainError(422, "driver_carrier_mismatch", "The driver works for a different carrier than the shipment")
    shipment.driver_id = driver_id
    shipment.updated_at = _now()
    _shipment_event(session, shipment, "driver_assigned", actor, correlation_id, driver.name)
    await session.flush()
    return shipment


async def proof_of_delivery(session: AsyncSession, *, tenant_id: str, shipment_id: str) -> dict[str, Any]:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    if shipment.status != "delivered":
        raise DomainError(409, "not_delivered", "Proof of delivery exists only for delivered shipments")
    on_time = shipment.eta is not None and shipment.delivered_at is not None and shipment.delivered_at <= shipment.eta
    return {"shipment_id": shipment.id, "order_id": shipment.order_id, "tracking_number": shipment.tracking_number,
            "recipient": shipment.recipient, "delivered_at": shipment.delivered_at, "partial": shipment.partial,
            "on_time": on_time, "eta": shipment.eta, "exception": shipment.exception,
            "events": [{"event_type": e.event_type, "detail": e.detail, "created_at": e.created_at} for e in await events_for(session, shipment.id)]}


async def tracking(session: AsyncSession, *, tenant_id: str, shipment_id: str) -> dict[str, Any]:
    shipment = await get_shipment(session, tenant_id=tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise DomainError(404, "shipment_not_found", "Shipment not found")
    events = await events_for(session, shipment.id)
    return {"synthetic": True, "label": SYNTHETIC_LABEL, "shipment_id": shipment.id, "status": shipment.status,
            "eta": shipment.eta, "appointment_at": shipment.appointment_at,
            "events": [{"event_type": e.event_type, "status": e.status, "detail": e.detail, "eta": e.eta, "created_at": e.created_at}
                       for e in events]}


async def freight_costs(session: AsyncSession, *, tenant_id: str) -> list[dict[str, Any]]:
    rows = (await session.execute(
        select(Carrier.id, Carrier.name, func.count(Shipment.id), func.coalesce(func.sum(Shipment.freight_cost), 0))
        .join(Shipment, Shipment.carrier_id == Carrier.id).where(Shipment.tenant_id == tenant_id, Shipment.status != "cancelled")
        .group_by(Carrier.id, Carrier.name).order_by(Carrier.name)
    )).all()
    total = sum((Decimal(total_cost) for *_rest, total_cost in rows), Decimal("0"))
    return [{"carrier_id": cid, "carrier": name, "shipments": int(count), "freight_cost": str(Decimal(cost).quantize(Decimal("0.01"))),
             "share_percent": str((Decimal(cost) * 100 / total).quantize(Decimal("0.1"))) if total else "0.0"}
            for cid, name, count, cost in rows]


async def shipments_for_order(session: AsyncSession, *, tenant_id: str, order_id: str) -> list[Shipment]:
    return list((await session.execute(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.order_id == order_id)
                                       .order_by(Shipment.created_at))).scalars())


async def create_vehicle(session: AsyncSession, *, tenant_id: str, vehicle_id: str, carrier_id: str, kind: str, capacity_kg: int) -> Vehicle:
    if await session.get(Vehicle, vehicle_id) is not None:
        raise DomainError(409, "vehicle_exists", "A vehicle with this ID already exists")
    carrier = await session.get(Carrier, carrier_id)
    if carrier is None or carrier.tenant_id != tenant_id:
        raise DomainError(404, "carrier_not_found", "Carrier not found")
    row = Vehicle(id=vehicle_id, tenant_id=tenant_id, carrier_id=carrier_id, kind=kind, capacity_kg=capacity_kg, active=True)
    session.add(row)
    await session.flush()
    return row


async def create_driver(session: AsyncSession, *, tenant_id: str, driver_id: str, carrier_id: str, name: str, license_class: str) -> Driver:
    if await session.get(Driver, driver_id) is not None:
        raise DomainError(409, "driver_exists", "A driver with this ID already exists")
    carrier = await session.get(Carrier, carrier_id)
    if carrier is None or carrier.tenant_id != tenant_id:
        raise DomainError(404, "carrier_not_found", "Carrier not found")
    row = Driver(id=driver_id, tenant_id=tenant_id, carrier_id=carrier_id, name=name, license_class=license_class)
    session.add(row)
    await session.flush()
    return row


async def list_vehicles(session: AsyncSession, *, tenant_id: str) -> list[Vehicle]:
    return list((await session.execute(select(Vehicle).where(Vehicle.tenant_id == tenant_id).order_by(Vehicle.id))).scalars())


async def list_drivers(session: AsyncSession, *, tenant_id: str) -> list[Driver]:
    return list((await session.execute(select(Driver).where(Driver.tenant_id == tenant_id).order_by(Driver.id))).scalars())
