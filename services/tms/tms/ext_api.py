"""/v2 exception history and resolution, rescheduling, drivers and vehicles, proof of delivery, tracking, and freight cost."""
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from tms import ext
from tms.api import PLANNER_ROLES, READ_ROLES
from tms.service import DomainError, get_shipment

router = APIRouter(prefix="/v2", tags=["v2"])


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution: str = Field(min_length=5, max_length=300)


class RescheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    eta: datetime
    appointment_at: datetime | None = None
    reason: str = Field(min_length=5, max_length=200)


class DriverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    driver_id: str = Field(min_length=2, max_length=32)


class VehicleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Z0-9-]{3,32}$")
    carrier_id: str = Field(min_length=2, max_length=32)
    kind: Literal["box_truck", "tractor_trailer", "tanker", "van"]
    capacity_kg: int = Field(gt=0, le=60_000)


class DriverCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Z0-9-]{3,32}$")
    carrier_id: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=3, max_length=120)
    license_class: str = Field(pattern=r"^[A-Z0-9-]{1,8}$")


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _fail(error: DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


async def _read(request: Request, action):
    async with request.app.state.session_factory() as session:
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


def _exception_out(row) -> dict:
    return {"id": row.id, "shipment_id": row.shipment_id, "exception_type": row.exception_type, "detail": row.detail,
            "status": row.status, "reported_by": row.reported_by, "reported_at": row.reported_at, "resolution": row.resolution,
            "resolved_by": row.resolved_by, "resolved_at": row.resolved_at}


@router.get("/shipments/by-order/{order_id}", summary="Shipments created for a sales order")
async def shipments_by_order(order_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        rows = await ext.shipments_for_order(session, tenant_id=principal.tenant_id, order_id=order_id)
        return {"items": [{"id": s.id, "status": s.status, "carrier_id": s.carrier_id, "tracking_number": s.tracking_number, "eta": s.eta} for s in rows]}
    return await _read(request, action)


@router.get("/shipments/{shipment_id}/exceptions", summary="Exception history for a shipment, newest last")
async def exception_history(shipment_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        if await get_shipment(session, tenant_id=principal.tenant_id, shipment_id=shipment_id) is None:
            raise DomainError(404, "shipment_not_found", "Shipment not found")
        rows = await ext.exceptions_for(session, tenant_id=principal.tenant_id, shipment_id=shipment_id)
        return {"items": [_exception_out(r) for r in rows]}
    return await _read(request, action)


@router.post("/shipments/{shipment_id}/exceptions/{exception_id}/resolve", summary="Resolve an open exception with a recorded resolution")
async def resolve_exception(shipment_id: str, exception_id: int, payload: ResolveIn, request: Request,
                            principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async def action(session):
        row = await ext.resolve_exception(session, tenant_id=principal.tenant_id, shipment_id=shipment_id, exception_id=exception_id,
                                          resolution=payload.resolution, actor=_actor(principal), correlation_id=_correlation())
        return _exception_out(row)
    return await _write(request, action)


@router.post("/shipments/{shipment_id}/reschedule", summary="Reschedule delivery: new ETA and, optionally, a delivery appointment")
async def reschedule(shipment_id: str, payload: RescheduleIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async def action(session):
        shipment = await ext.reschedule(session, tenant_id=principal.tenant_id, shipment_id=shipment_id, eta=payload.eta,
                                        appointment_at=payload.appointment_at, reason=payload.reason, actor=_actor(principal),
                                        correlation_id=_correlation())
        return {"id": shipment.id, "status": shipment.status, "eta": shipment.eta, "appointment_at": shipment.appointment_at}
    return await _write(request, action)


@router.post("/shipments/{shipment_id}/driver", summary="Assign a driver who works for the shipment's carrier")
async def assign_driver(shipment_id: str, payload: DriverIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async def action(session):
        shipment = await ext.assign_driver(session, tenant_id=principal.tenant_id, shipment_id=shipment_id, driver_id=payload.driver_id,
                                           actor=_actor(principal), correlation_id=_correlation())
        return {"id": shipment.id, "driver_id": shipment.driver_id}
    return await _write(request, action)


@router.get("/shipments/{shipment_id}/proof-of-delivery", summary="Proof of delivery: recipient, time, partial flag, on-time flag and events")
async def proof_of_delivery(shipment_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return await ext.proof_of_delivery(session, tenant_id=principal.tenant_id, shipment_id=shipment_id)
    return await _read(request, action)


@router.get("/shipments/{shipment_id}/tracking", summary="Tracking history. Positions are synthetic and labelled as such in every response.")
async def tracking(shipment_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return await ext.tracking(session, tenant_id=principal.tenant_id, shipment_id=shipment_id)
    return await _read(request, action)


@router.get("/freight-costs", summary="Freight cost by carrier, with each carrier's share of the total")
async def freight_costs(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return {"items": await ext.freight_costs(session, tenant_id=principal.tenant_id)}
    return await _read(request, action)


@router.get("/vehicles", summary="Fleet vehicles")
async def list_vehicles(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        rows = await ext.list_vehicles(session, tenant_id=principal.tenant_id)
        return {"items": [{"id": v.id, "carrier_id": v.carrier_id, "kind": v.kind, "capacity_kg": v.capacity_kg, "active": v.active} for v in rows]}
    return await _read(request, action)


@router.post("/vehicles", status_code=201, summary="Add a vehicle to a carrier's fleet")
async def create_vehicle(payload: VehicleIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async def action(session):
        v = await ext.create_vehicle(session, tenant_id=principal.tenant_id, vehicle_id=payload.id, carrier_id=payload.carrier_id,
                                     kind=payload.kind, capacity_kg=payload.capacity_kg)
        return {"id": v.id, "carrier_id": v.carrier_id, "kind": v.kind, "capacity_kg": v.capacity_kg, "active": v.active}
    return await _write(request, action)


@router.get("/drivers", summary="Drivers")
async def list_drivers(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        rows = await ext.list_drivers(session, tenant_id=principal.tenant_id)
        return {"items": [{"id": d.id, "carrier_id": d.carrier_id, "name": d.name, "license_class": d.license_class} for d in rows]}
    return await _read(request, action)


@router.post("/drivers", status_code=201, summary="Add a driver to a carrier")
async def create_driver(payload: DriverCreateIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async def action(session):
        d = await ext.create_driver(session, tenant_id=principal.tenant_id, driver_id=payload.id, carrier_id=payload.carrier_id,
                                    name=payload.name, license_class=payload.license_class)
        return {"id": d.id, "carrier_id": d.carrier_id, "name": d.name, "license_class": d.license_class}
    return await _write(request, action)
