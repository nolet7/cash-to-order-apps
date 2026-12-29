"""/v2 CRM endpoints and the legacy-shaped /v1 routes. Authorization comes from the bearer token only."""
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from crm import service

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("customer_service_representative", "commercial_manager", "finance_analyst", "executive_viewer", "enterprise_administrator")
CASE_ROLES = ("customer_service_representative", "commercial_manager")
REQUEST_ROLES = ("customer_service_representative",)
DECIDE_ROLES = ("commercial_manager",)
PageSize = Annotated[int, Query(ge=1, le=100)]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
SortOrder = Literal["asc", "desc"]


class CaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=3, max_length=64)
    order_id: str = Field(min_length=3, max_length=40)
    subject: str = Field(min_length=4, max_length=300)
    priority: Literal["low", "medium", "high"] = "medium"


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "in_progress", "resolved"]
    resolution: str | None = Field(default=None, max_length=500)


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assignee: str = Field(min_length=2, max_length=120)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=300)


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(min_length=2, max_length=500)


class SatisfactionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=300)


class InteractionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: Literal["phone", "email", "chat", "portal", "visit"]
    summary: str = Field(min_length=3, max_length=500)


class CompensationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reason: str = Field(min_length=10, max_length=500)
    policy_reference: str = Field(min_length=3, max_length=60)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=300)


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


def _case_out(c) -> dict:
    return {
        "id": c.id, "customer_id": c.customer_id, "order_id": c.order_id, "subject": c.subject, "priority": c.priority,
        "status": c.status, "escalated": c.escalated, "assigned_to": c.assigned_to, "opened_at": c.opened_at,
        "sla_due_at": c.sla_due_at, "sla_breached": (c.status != "resolved" and c.sla_due_at < datetime.now(c.sla_due_at.tzinfo))
        or (c.status == "resolved" and c.resolved_at is not None and c.resolved_at > c.sla_due_at),
        "resolved_at": c.resolved_at, "resolution": c.resolution, "satisfaction": c.satisfaction,
        "satisfaction_comment": c.satisfaction_comment, "created_by": c.created_by,
    }


def _comp_out(c) -> dict:
    return {
        "id": c.id, "case_id": c.case_id, "customer_id": c.customer_id, "order_id": c.order_id, "amount": str(c.amount),
        "reason": c.reason, "policy_reference": c.policy_reference, "status": c.status, "requested_by": c.requested_by,
        "decided_by": c.decided_by, "decided_at": c.decided_at, "decision_note": c.decision_note,
        "credit_note_id": c.credit_note_id, "executed_at": c.executed_at, "created_at": c.created_at,
    }


def _customer_out(c) -> dict:
    return {"id": c.id, "name": c.name, "segment": c.segment, "tier": c.tier, "region": c.region,
            "contact_email": c.contact_email, "account_manager": c.account_manager}


async def _run_write(request: Request, principal: Principal, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except service.DomainError as error:
            raise _fail(error) from error


@router.get("/customers")
async def list_customers(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                         q: str | None = Query(default=None, max_length=80), sort: Literal["id", "name", "region", "tier"] = "name",
                         direction: SortOrder = "asc", page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.list_customers(session, tenant_id=principal.tenant_id, q=q, sort=sort, direction=direction, page=page, page_size=page_size)
    return {"items": [_customer_out(c) for c in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/customers/{customer_id}", summary="Customer 360: account, contacts, cases and recent interactions")
async def customer_360(customer_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    try:
        data = await service.customer_360(session, tenant_id=principal.tenant_id, customer_id=customer_id)
    except service.DomainError as error:
        raise _fail(error) from error
    return {
        "customer": _customer_out(data["customer"]),
        "contacts": [{"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "role": c.role} for c in data["contacts"]],
        "cases": [_case_out(c) for c in data["cases"]],
        "interactions": [{"id": i.id, "channel": i.channel, "summary": i.summary, "actor": i.actor, "created_at": i.created_at} for i in data["interactions"]],
    }


@router.post("/customers/{customer_id}/interactions", status_code=201)
async def add_interaction(customer_id: str, payload: InteractionIn, request: Request,
                          principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        row = await service.add_interaction(session, tenant_id=principal.tenant_id, customer_id=customer_id, channel=payload.channel,
                                            summary=payload.summary, actor=_actor(principal))
        return {"id": row.id, "channel": row.channel, "summary": row.summary, "actor": row.actor, "created_at": row.created_at}
    return await _run_write(request, principal, action)


@router.get("/cases")
async def list_cases(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                     status: Literal["open", "in_progress", "resolved"] | None = None,
                     priority: Literal["low", "medium", "high"] | None = None,
                     customer_id: str | None = Query(default=None, max_length=64), q: str | None = Query(default=None, max_length=80),
                     sort: Literal["id", "opened_at", "sla_due_at", "priority", "status"] = "opened_at", direction: SortOrder = "desc",
                     page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.list_cases(session, tenant_id=principal.tenant_id, status=status, priority=priority, customer_id=customer_id,
                                           q=q, sort=sort, direction=direction, page=page, page_size=page_size)
    return {"items": [_case_out(c) for c in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/cases", status_code=201)
async def create_case(payload: CaseIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        row = await service.create_case(session, tenant_id=principal.tenant_id, customer_id=payload.customer_id, order_id=payload.order_id,
                                        subject=payload.subject, priority=payload.priority, actor=_actor(principal), correlation_id=_correlation())
        return _case_out(row)
    return await _run_write(request, principal, action)


@router.get("/cases/{case_id}")
async def read_case(case_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    try:
        data = await service.case_detail(session, tenant_id=principal.tenant_id, case_id=case_id)
    except service.DomainError as error:
        raise _fail(error) from error
    return {"case": _case_out(data["case"]),
            "events": [{"id": e.id, "event_type": e.event_type, "detail": e.detail, "actor": e.actor, "created_at": e.created_at} for e in data["events"]],
            "compensation": [_comp_out(c) for c in data["compensation"]]}


@router.post("/cases/{case_id}/status")
async def case_status(case_id: str, payload: StatusIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        return _case_out(await service.change_status(session, tenant_id=principal.tenant_id, case_id=case_id, status=payload.status,
                                                     resolution=payload.resolution, actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.post("/cases/{case_id}/assign")
async def case_assign(case_id: str, payload: AssignIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        return _case_out(await service.assign(session, tenant_id=principal.tenant_id, case_id=case_id, assignee=payload.assignee,
                                              actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.post("/cases/{case_id}/escalate")
async def case_escalate(case_id: str, payload: ReasonIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        return _case_out(await service.escalate(session, tenant_id=principal.tenant_id, case_id=case_id, reason=payload.reason,
                                                actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.post("/cases/{case_id}/notes", status_code=201)
async def case_note(case_id: str, payload: NoteIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        await service.add_note(session, tenant_id=principal.tenant_id, case_id=case_id, note=payload.note, actor=_actor(principal), correlation_id=_correlation())
        return {"case_id": case_id, "note": payload.note}
    return await _run_write(request, principal, action)


@router.post("/cases/{case_id}/satisfaction")
async def case_satisfaction(case_id: str, payload: SatisfactionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*CASE_ROLES))]) -> dict:
    async def action(session):
        return _case_out(await service.record_satisfaction(session, tenant_id=principal.tenant_id, case_id=case_id, score=payload.score,
                                                           comment=payload.comment, actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.post("/cases/{case_id}/compensation-requests", status_code=201, summary="Request compensation (never automatic)")
async def request_compensation(case_id: str, payload: CompensationIn, request: Request,
                               principal: Annotated[Principal, Depends(require_roles(*REQUEST_ROLES))],
                               idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=4, max_length=120)]) -> dict:
    async def action(session):
        return _comp_out(await service.request_compensation(session, tenant_id=principal.tenant_id, case_id=case_id, amount=payload.amount,
                                                            reason=payload.reason, policy_reference=payload.policy_reference,
                                                            actor=_actor(principal), correlation_id=_correlation(), idempotency_key=idempotency_key))
    return await _run_write(request, principal, action)


@router.get("/compensation-requests")
async def list_compensation(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                            status: Literal["requested", "approved", "rejected", "executed"] | None = None,
                            page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    rows, total = await service.list_compensation(session, tenant_id=principal.tenant_id, status=status, page=page, page_size=page_size)
    return {"items": [_comp_out(c) for c in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/compensation-requests/{comp_id}")
async def read_compensation(comp_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    comp = await service.compensation(session, tenant_id=principal.tenant_id, comp_id=comp_id)
    if comp is None:
        raise HTTPException(404, {"code": "compensation_not_found", "message": "Compensation request not found"})
    return _comp_out(comp)


@router.post("/compensation-requests/{comp_id}/approve")
async def approve_compensation(comp_id: str, payload: DecisionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*DECIDE_ROLES))]) -> dict:
    async def action(session):
        return _comp_out(await service.approve(session, tenant_id=principal.tenant_id, comp_id=comp_id, note=payload.note,
                                               actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.post("/compensation-requests/{comp_id}/reject")
async def reject_compensation(comp_id: str, payload: DecisionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*DECIDE_ROLES))]) -> dict:
    async def action(session):
        return _comp_out(await service.reject(session, tenant_id=principal.tenant_id, comp_id=comp_id, note=payload.note,
                                              actor=_actor(principal), correlation_id=_correlation()))
    return await _run_write(request, principal, action)


@router.get("/dashboard")
async def dashboard(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        return await service.dashboard(session, tenant_id=principal.tenant_id, as_of=_as_of_instant(request))


def _as_of_instant(request: Request) -> datetime:
    return datetime.combine(request.app.state.settings.as_of, time(12, 0), tzinfo=timezone.utc)
