"""/v1 compatibility routes reproducing the legacy CRM simulator's shapes (contracts/legacy/crm_*.json).

The portal uses these routes. They are read-only except case creation, which keeps the legacy request body.
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from crm import service
from crm.api import READ_ROLES, CASE_ROLES, _session
from crm.models import Case, Contact, Customer

router = APIRouter(prefix="/v1", tags=["legacy-v1"])
SessionDep = Annotated[AsyncSession, Depends(_session)]


class LegacyCaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=3, max_length=80)
    order_id: str = Field(min_length=3, max_length=80)
    subject: str = Field(min_length=4, max_length=300)
    priority: Literal["low", "medium", "high"] = "medium"


def _legacy_customer(c: Customer) -> dict:
    return {"id": c.id, "name": c.name, "tier": c.tier, "contact": c.contact_email, "region": c.region}


def _legacy_case(c: Case) -> dict:
    return {"id": c.id, "customer_id": c.customer_id, "order_id": c.order_id, "subject": c.subject,
            "status": c.status, "priority": c.priority}


@router.get("/customers")
async def legacy_customers(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    rows = (await session.execute(select(Customer).where(Customer.tenant_id == principal.tenant_id).order_by(Customer.id))).scalars().all()
    return [_legacy_customer(c) for c in rows]


@router.get("/customers/{customer_id}")
async def legacy_customer(customer_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    row = (await session.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == principal.tenant_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Customer not found")
    return _legacy_customer(row)


@router.get("/cases")
async def legacy_cases(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    rows = (await session.execute(select(Case).where(Case.tenant_id == principal.tenant_id).order_by(Case.id))).scalars().all()
    return [_legacy_case(c) for c in rows]


@router.post("/cases", status_code=201)
async def legacy_case_create(payload: LegacyCaseIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            row = await service.create_case(
                session, tenant_id=principal.tenant_id, customer_id=payload.customer_id, order_id=payload.order_id,
                subject=payload.subject, priority=payload.priority, actor=principal.username or principal.subject,
                correlation_id=current_correlation_id() or accept_correlation_id(None),
            )
        except service.DomainError as error:
            raise HTTPException(error.status, error.message) from error
        return _legacy_case(row)
