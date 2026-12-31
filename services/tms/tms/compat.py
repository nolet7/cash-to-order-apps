"""/v1 compatibility routes reproducing the legacy transport simulator's shapes (contracts/legacy).

ETA is rendered in the legacy offset (-05:00) with seconds precision, as the simulator always did.
"""
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from tms import service
from tms.api import READ_ROLES, _session
from tms.models import Carrier, Shipment

router = APIRouter(prefix="/v1", tags=["legacy-v1"])
SessionDep = Annotated[AsyncSession, Depends(_session)]
UPDATE_ROLES = ("transportation_planner", "carrier_coordinator")


class LegacyShipmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "scheduled", "in_transit", "delayed", "delivered"]
    exception: str | None = None
    eta: str | None = None


def _legacy(shipment: Shipment, carrier_name: str) -> dict:
    return {
        "id": shipment.id,
        "order_id": shipment.order_id,
        "carrier": carrier_name,
        "status": shipment.status,
        "exception": shipment.exception,
        "eta": shipment.eta.astimezone(service.LEGACY_TZ).isoformat(timespec="seconds") if shipment.eta else None,
        "tracking_number": shipment.tracking_number,
    }


async def _carrier_name(session: AsyncSession, shipment: Shipment) -> str:
    return (await session.execute(select(Carrier.name).where(Carrier.id == shipment.carrier_id))).scalar_one()


@router.get("/shipments")
async def legacy_shipments(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    rows = list((await session.execute(select(Shipment).where(Shipment.tenant_id == principal.tenant_id).order_by(Shipment.id))).scalars())
    return [_legacy(s, await _carrier_name(session, s)) for s in rows]


@router.get("/shipments/order/{order_id}")
async def legacy_shipment_for_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    shipment = (
        await session.execute(select(Shipment).where(Shipment.tenant_id == principal.tenant_id, Shipment.order_id == order_id))
    ).scalar_one_or_none()
    if shipment is None:
        raise HTTPException(404, "Shipment not found")
    return _legacy(shipment, await _carrier_name(session, shipment))


@router.patch("/shipments/order/{order_id}")
async def legacy_update(order_id: str, payload: LegacyShipmentUpdate, request: Request,
                        principal: Annotated[Principal, Depends(require_roles(*UPDATE_ROLES))]) -> dict:
    eta = None
    if payload.eta:
        try:
            eta = datetime.fromisoformat(payload.eta)
        except ValueError as error:
            raise HTTPException(422, "eta must be an ISO 8601 timestamp") from error
        if eta.tzinfo is None:
            raise HTTPException(422, "eta must include a UTC offset")
    async with request.app.state.session_factory() as session, session.begin():
        try:
            shipment = await service.legacy_update(
                session, tenant_id=principal.tenant_id, order_id=order_id, status=payload.status, exception=payload.exception,
                eta=eta, actor=principal.username or principal.subject, correlation_id=current_correlation_id() or accept_correlation_id(None),
            )
        except service.DomainError as error:
            if error.code == "shipment_not_found":
                raise HTTPException(404, "Shipment not found") from error
            raise HTTPException(409, error.message) from error
        return _legacy(shipment, await _carrier_name(session, shipment))
