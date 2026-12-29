"""/v2 endpoints and the legacy-shaped /v1 routes. Authorization comes from the bearer token; tenant is never a parameter."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from tms import service
from tms.models import Carrier, Shipment
from tms.schemas import (
    AssignIn,
    CancelIn,
    CarrierOut,
    CarrierPerformanceOut,
    DashboardOut,
    DeliverIn,
    EtaIn,
    EventOut,
    ExceptionIn,
    Page,
    ShipmentDetailOut,
    ShipmentOut,
    ShipmentSort,
    ShipmentSummary,
    SortOrder,
)

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("transportation_planner", "carrier_coordinator", "executive_viewer", "enterprise_administrator")
PLANNER_ROLES = ("transportation_planner",)
COORDINATOR_ROLES = ("carrier_coordinator",)
PageSize = Annotated[int, Query(ge=1, le=100)]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


def _on_time(shipment: Shipment) -> bool | None:
    if shipment.status != "delivered" or shipment.eta is None or shipment.delivered_at is None:
        return None
    return shipment.delivered_at <= shipment.eta


def _out(shipment: Shipment, carrier_name: str) -> ShipmentOut:
    return ShipmentOut(
        id=shipment.id, order_id=shipment.order_id, warehouse_id=shipment.warehouse_id, carrier_id=shipment.carrier_id,
        carrier=carrier_name, vehicle_id=shipment.vehicle_id, driver_id=shipment.driver_id, status=shipment.status,
        tracking_number=shipment.tracking_number, eta=shipment.eta, exception=shipment.exception,
        exception_type=shipment.exception_type, pickup_at=shipment.pickup_at, delivered_at=shipment.delivered_at,
        recipient=shipment.recipient, partial=shipment.partial, freight_cost=str(shipment.freight_cost),
        on_time=_on_time(shipment), created_at=shipment.created_at,
    )


async def _detail(session: AsyncSession, shipment: Shipment) -> ShipmentDetailOut:
    carrier_name = await service.shipment_with_carrier(session, shipment.tenant_id, shipment)
    events = await service.events_for(session, shipment.id)
    base = _out(shipment, carrier_name).model_dump()
    return ShipmentDetailOut(**base, events=[EventOut(id=e.id, event_type=e.event_type, status=e.status, detail=e.detail,
                                                       eta=e.eta, actor=e.actor, created_at=e.created_at) for e in events])


async def _run(request: Request, principal: Principal, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            shipment = await action(session)
        except service.DomainError as error:
            raise _fail(error) from error
        return await _detail(session, shipment)


@router.get("/carriers", response_model=list[CarrierOut])
async def list_carriers(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[CarrierOut]:
    rows = (await session.execute(select(Carrier).where(Carrier.tenant_id == principal.tenant_id).order_by(Carrier.id))).scalars()
    return [CarrierOut(id=c.id, name=c.name, scac=c.scac, active=c.active) for c in rows]


@router.get("/carrier-performance", response_model=list[CarrierPerformanceOut], summary="On-time, transit time, freight and exceptions per carrier")
async def carrier_performance(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[CarrierPerformanceOut]:
    return [CarrierPerformanceOut(**row) for row in await service.carrier_performance(session, tenant_id=principal.tenant_id)]


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> DashboardOut:
    return DashboardOut(**await service.dashboard(session, tenant_id=principal.tenant_id))


@router.get("/shipments", response_model=Page[ShipmentSummary])
async def list_shipments(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    status: Literal["pending", "scheduled", "in_transit", "delayed", "delivered", "cancelled"] | None = None,
    carrier_id: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=80),
    sort: ShipmentSort = "created_at",
    direction: SortOrder = "desc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[ShipmentSummary]:
    rows, total = await service.list_shipments(session, tenant_id=principal.tenant_id, status=status, carrier_id=carrier_id,
                                               q=q, sort=sort, direction=direction, page=page, page_size=page_size)
    items = [ShipmentSummary(id=s.id, order_id=s.order_id, carrier=name, status=s.status, eta=s.eta,
                             exception_type=s.exception_type, tracking_number=s.tracking_number) for s, name in rows]
    return Page[ShipmentSummary](items=items, total=total, page=page, page_size=page_size)


@router.get("/shipments/{shipment_id}", response_model=ShipmentDetailOut, summary="Shipment with its full event timeline")
async def read_shipment(shipment_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> ShipmentDetailOut:
    shipment = await service.get_shipment(session, tenant_id=principal.tenant_id, shipment_id=shipment_id)
    if shipment is None:
        raise HTTPException(404, {"code": "shipment_not_found", "message": "Shipment not found"})
    return await _detail(session, shipment)


@router.post("/shipments/{shipment_id}/assign", response_model=ShipmentDetailOut, summary="Assign carrier, vehicle and driver")
async def assign(shipment_id: str, payload: AssignIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.assign(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, carrier_id=payload.carrier_id, vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id, actor=_actor(principal), correlation_id=_correlation()))


@router.post("/shipments/{shipment_id}/pickup", response_model=ShipmentDetailOut, summary="Confirm pickup from the warehouse")
async def pickup(shipment_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*COORDINATOR_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.pickup(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, actor=_actor(principal), correlation_id=_correlation()))


@router.post("/shipments/{shipment_id}/exceptions", response_model=ShipmentDetailOut, summary="Report a shipment exception")
async def report_exception(shipment_id: str, payload: ExceptionIn, request: Request,
                           principal: Annotated[Principal, Depends(require_roles(*COORDINATOR_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.report_exception(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, exception_type=payload.exception_type, detail=payload.detail,
        actor=_actor(principal), correlation_id=_correlation()))


@router.post("/shipments/{shipment_id}/eta", response_model=ShipmentDetailOut, summary="Update the estimated arrival time")
async def update_eta(shipment_id: str, payload: EtaIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.update_eta(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, eta=payload.eta, reason=payload.reason,
        actor=_actor(principal), correlation_id=_correlation()))


@router.post("/shipments/{shipment_id}/deliver", response_model=ShipmentDetailOut, summary="Record delivery and proof of delivery")
async def deliver(shipment_id: str, payload: DeliverIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*COORDINATOR_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.deliver(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, recipient=payload.recipient, partial=payload.partial,
        actor=_actor(principal), correlation_id=_correlation()))


@router.post("/shipments/{shipment_id}/cancel", response_model=ShipmentDetailOut, summary="Cancel a shipment not yet picked up")
async def cancel(shipment_id: str, payload: CancelIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> ShipmentDetailOut:
    return await _run(request, principal, lambda s: service.cancel(
        s, tenant_id=principal.tenant_id, shipment_id=shipment_id, reason=payload.reason, actor=_actor(principal),
        correlation_id=_correlation()))


class ShipmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(min_length=3, max_length=40)
    warehouse_id: str = Field(min_length=3, max_length=32)


@router.post("/shipments", status_code=201, summary="Create a shipment for an order (a repeat returns the original)")
async def create_shipment(payload: ShipmentIn, request: Request, response: Response,
                          principal: Annotated[Principal, Depends(require_roles(*PLANNER_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            shipment, created = await service.create_shipment(session, tenant_id=principal.tenant_id, order_id=payload.order_id,
                                                              warehouse_id=payload.warehouse_id, correlation_id=_correlation())
        except service.DomainError as error:
            raise _fail(error) from error
        out = {"id": shipment.id, "order_id": shipment.order_id, "status": shipment.status,
               "tracking_number": shipment.tracking_number, "warehouse_id": shipment.warehouse_id}
    response.status_code = 201 if created else 200
    return out
