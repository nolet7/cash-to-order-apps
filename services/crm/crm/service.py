"""Customer and case business rules. Callers own the transaction and commit it.

Compensation is never automatic: a customer service representative requests it, a commercial manager
who is not the requester decides it, and only an executed credit note from the ERP (consumed as a
compensation.executed event) closes it. Every state change adds a case timeline event.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from crm.models import Case, CaseEvent, CompensationRequest, Contact, Customer, Interaction

PRIORITY_HOURS = {"high": 4, "medium": 24, "low": 72}
CASE_STATUSES = ("open", "in_progress", "resolved")
COMPENSATION_CAP = Decimal("10000.00")


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event(session: AsyncSession, case_row: Case, event_type: str, actor: str, correlation_id: str, detail: str | None = None) -> None:
    session.add(CaseEvent(tenant_id=case_row.tenant_id, case_id=case_row.id, event_type=event_type, detail=detail,
                          actor=actor, correlation_id=correlation_id, created_at=_now()))


def _fact(event_type: str, tenant_id: str, correlation_id: str, payload: dict[str, Any]) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        correlation_id=correlation_id,
        idempotency_key=f"{event_type}:{payload.get('id', payload.get('case_id'))}:{uuid.uuid4().hex}",
        occurred_at=_now(),
        source="crm",
        tenant_id=tenant_id,
        payload=payload,
    )


async def _case(session: AsyncSession, tenant_id: str, case_id: str) -> Case:
    row = (await session.execute(select(Case).where(Case.id == case_id, Case.tenant_id == tenant_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "case_not_found", "Case not found")
    return row


async def _customer(session: AsyncSession, tenant_id: str, customer_id: str) -> Customer:
    row = (await session.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == tenant_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "customer_not_found", "Customer not found")
    return row


async def create_case(session: AsyncSession, *, tenant_id: str, customer_id: str, order_id: str, subject: str, priority: str,
                      actor: str, correlation_id: str) -> Case:
    await _customer(session, tenant_id, customer_id)
    number = (await session.execute(text("SELECT nextval('case_seq')"))).scalar_one()
    now = _now()
    row = Case(id=f"CASE-{number}", tenant_id=tenant_id, customer_id=customer_id, order_id=order_id, subject=subject,
               priority=priority, status="open", escalated=False, opened_at=now,
               sla_due_at=now + timedelta(hours=PRIORITY_HOURS[priority]), created_by=actor)
    session.add(row)
    await session.flush()
    _event(session, row, "case_created", actor, correlation_id, subject)
    enqueue(session, _fact("support_case.created", tenant_id, correlation_id, {"case_id": row.id, "customer_id": customer_id, "order_id": order_id, "priority": priority}))
    await session.flush()
    return row


async def change_status(session: AsyncSession, *, tenant_id: str, case_id: str, status: str, resolution: str | None,
                        actor: str, correlation_id: str) -> Case:
    row = await _case(session, tenant_id, case_id)
    if status not in CASE_STATUSES:
        raise DomainError(422, "unknown_status", "Unknown status")
    if row.status == "resolved" and status != "resolved":
        raise DomainError(409, "invalid_transition", "A resolved case cannot be reopened; open a new case")
    if status == "resolved":
        if not resolution or len(resolution.strip()) < 5:
            raise DomainError(422, "resolution_required", "A resolution of at least five characters is required")
        row.resolved_at = _now()
        row.resolution = resolution.strip()[:500]
    row.status = status
    _event(session, row, "resolved" if status == "resolved" else "status_changed", actor, correlation_id, status)
    await session.flush()
    return row


async def assign(session: AsyncSession, *, tenant_id: str, case_id: str, assignee: str, actor: str, correlation_id: str) -> Case:
    row = await _case(session, tenant_id, case_id)
    if row.status == "resolved":
        raise DomainError(409, "invalid_transition", "A resolved case cannot be reassigned")
    row.assigned_to = assignee
    _event(session, row, "assigned", actor, correlation_id, assignee)
    await session.flush()
    return row


async def escalate(session: AsyncSession, *, tenant_id: str, case_id: str, reason: str, actor: str, correlation_id: str) -> Case:
    row = await _case(session, tenant_id, case_id)
    if row.status == "resolved":
        raise DomainError(409, "invalid_transition", "A resolved case cannot be escalated")
    row.escalated = True
    row.priority = "high"
    _event(session, row, "escalated", actor, correlation_id, reason)
    enqueue(session, _fact("support_case.escalated", tenant_id, correlation_id, {"case_id": row.id, "reason": reason}))
    await session.flush()
    return row


async def add_note(session: AsyncSession, *, tenant_id: str, case_id: str, note: str, actor: str, correlation_id: str) -> Case:
    row = await _case(session, tenant_id, case_id)
    _event(session, row, "note_added", actor, correlation_id, note)
    await session.flush()
    return row


async def record_satisfaction(session: AsyncSession, *, tenant_id: str, case_id: str, score: int, comment: str | None,
                              actor: str, correlation_id: str) -> Case:
    row = await _case(session, tenant_id, case_id)
    if row.status != "resolved":
        raise DomainError(409, "invalid_transition", "Satisfaction is recorded after resolution")
    row.satisfaction = score
    row.satisfaction_comment = comment
    _event(session, row, "satisfaction_recorded", actor, correlation_id, f"{score}/5")
    await session.flush()
    return row


async def add_interaction(session: AsyncSession, *, tenant_id: str, customer_id: str, channel: str, summary: str, actor: str) -> Interaction:
    await _customer(session, tenant_id, customer_id)
    row = Interaction(tenant_id=tenant_id, customer_id=customer_id, channel=channel, summary=summary, actor=actor, created_at=_now())
    session.add(row)
    await session.flush()
    return row


async def request_compensation(session: AsyncSession, *, tenant_id: str, case_id: str, amount: Decimal, reason: str,
                               policy_reference: str, actor: str, correlation_id: str, idempotency_key: str) -> CompensationRequest:
    existing = (await session.execute(select(CompensationRequest).where(
        CompensationRequest.tenant_id == tenant_id, CompensationRequest.case_id == case_id,
        CompensationRequest.idempotency_key == idempotency_key))).scalar_one_or_none()
    if existing is not None:
        return existing
    row = await _case(session, tenant_id, case_id)
    if row.status == "resolved":
        raise DomainError(409, "invalid_transition", "Compensation is requested on an open case")
    if amount > COMPENSATION_CAP:
        raise DomainError(422, "above_cap", f"Requests above {COMPENSATION_CAP} need a finance review outside this service")
    pending = await session.scalar(select(func.count()).select_from(CompensationRequest).where(
        CompensationRequest.case_id == case_id, CompensationRequest.status.in_(("requested", "approved"))))
    if pending:
        raise DomainError(409, "already_pending", "This case already has a compensation request in progress")
    number = (await session.execute(text("SELECT nextval('compensation_seq')"))).scalar_one()
    comp = CompensationRequest(
        id=f"COMP-{number}", tenant_id=tenant_id, case_id=case_id, customer_id=row.customer_id, order_id=row.order_id,
        amount=amount.quantize(Decimal("0.01")), reason=reason, policy_reference=policy_reference, status="requested",
        requested_by=actor, idempotency_key=idempotency_key, created_at=_now(),
    )
    session.add(comp)
    await session.flush()
    _event(session, row, "compensation_requested", actor, correlation_id, f"{comp.id} {comp.amount}")
    enqueue(session, _fact("compensation.requested", tenant_id, correlation_id, {"id": comp.id, "case_id": case_id, "amount": str(comp.amount), "order_id": row.order_id}))
    await session.flush()
    return comp


async def _decide(session: AsyncSession, *, tenant_id: str, comp_id: str, approve: bool, note: str | None, actor: str,
                  correlation_id: str) -> CompensationRequest:
    comp = (await session.execute(select(CompensationRequest).where(CompensationRequest.id == comp_id, CompensationRequest.tenant_id == tenant_id))).scalar_one_or_none()
    if comp is None:
        raise DomainError(404, "compensation_not_found", "Compensation request not found")
    if comp.status != "requested":
        raise DomainError(409, "invalid_transition", f"Only requested compensation can be decided (status is {comp.status})")
    if comp.requested_by == actor:
        raise DomainError(403, "segregation_of_duties", "The person who requested compensation cannot approve it")
    comp.status = "approved" if approve else "rejected"
    comp.decided_by = actor
    comp.decided_at = _now()
    comp.decision_note = note
    case_row = await _case(session, tenant_id, comp.case_id)
    _event(session, case_row, "compensation_approved" if approve else "compensation_rejected", actor, correlation_id, note or comp.id)
    enqueue(session, _fact("compensation.approved" if approve else "compensation.rejected", tenant_id, correlation_id,
                           {"id": comp.id, "case_id": comp.case_id, "amount": str(comp.amount), "order_id": comp.order_id}))
    await session.flush()
    return comp


async def approve(session: AsyncSession, **kwargs) -> CompensationRequest:
    return await _decide(session, approve=True, **kwargs)


async def reject(session: AsyncSession, **kwargs) -> CompensationRequest:
    return await _decide(session, approve=False, **kwargs)


async def mark_executed(session: AsyncSession, *, tenant_id: str, comp_id: str, credit_note_id: str, amount: Decimal) -> CompensationRequest:
    """Called when the ERP reports an executed credit note. Idempotent for the same credit note."""
    comp = (await session.execute(select(CompensationRequest).where(CompensationRequest.id == comp_id, CompensationRequest.tenant_id == tenant_id))).scalar_one_or_none()
    if comp is None:
        raise DomainError(404, "compensation_not_found", "Compensation request not found")
    if comp.status == "executed":
        return comp
    if comp.status != "approved":
        raise DomainError(409, "invalid_transition", "Only approved compensation can be executed")
    if amount != comp.amount:
        raise DomainError(409, "amount_mismatch", "Credit note amount does not match the approved amount")
    comp.status = "executed"
    comp.credit_note_id = credit_note_id
    comp.executed_at = _now()
    case_row = await _case(session, tenant_id, comp.case_id)
    _event(session, case_row, "compensation_executed", "erp", "erp-credit-note", credit_note_id)
    await session.flush()
    return comp


async def compensation(session: AsyncSession, *, tenant_id: str, comp_id: str) -> CompensationRequest | None:
    return (await session.execute(select(CompensationRequest).where(CompensationRequest.id == comp_id, CompensationRequest.tenant_id == tenant_id))).scalar_one_or_none()


async def list_customers(session: AsyncSession, *, tenant_id: str, q: str | None, sort: str, direction: str, page: int, page_size: int):
    conditions = [Customer.tenant_id == tenant_id]
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(Customer.id.ilike(pattern), Customer.name.ilike(pattern), Customer.region.ilike(pattern)))
    columns = {"id": Customer.id, "name": Customer.name, "region": Customer.region, "tier": Customer.tier}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Customer).where(and_(*conditions)))
    rows = (await session.execute(select(Customer).where(and_(*conditions)).order_by(order_by, Customer.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return rows, int(total or 0)


async def customer_360(session: AsyncSession, *, tenant_id: str, customer_id: str) -> dict[str, Any]:
    customer = await _customer(session, tenant_id, customer_id)
    contacts = list((await session.execute(select(Contact).where(Contact.customer_id == customer_id, Contact.tenant_id == tenant_id).order_by(Contact.id))).scalars())
    cases = list((await session.execute(select(Case).where(Case.customer_id == customer_id, Case.tenant_id == tenant_id).order_by(Case.id))).scalars())
    interactions = list((await session.execute(select(Interaction).where(Interaction.customer_id == customer_id, Interaction.tenant_id == tenant_id).order_by(Interaction.id.desc()).limit(20))).scalars())
    return {"customer": customer, "contacts": contacts, "cases": cases, "interactions": interactions}


async def list_cases(session: AsyncSession, *, tenant_id: str, status: str | None, priority: str | None, customer_id: str | None,
                     q: str | None, sort: str, direction: str, page: int, page_size: int):
    conditions = [Case.tenant_id == tenant_id]
    if status:
        conditions.append(Case.status == status)
    if priority:
        conditions.append(Case.priority == priority)
    if customer_id:
        conditions.append(Case.customer_id == customer_id)
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(Case.id.ilike(pattern), Case.subject.ilike(pattern), Case.order_id.ilike(pattern)))
    columns = {"id": Case.id, "opened_at": Case.opened_at, "sla_due_at": Case.sla_due_at, "priority": Case.priority, "status": Case.status}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Case).where(and_(*conditions)))
    rows = (await session.execute(select(Case).where(and_(*conditions)).order_by(order_by, Case.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return rows, int(total or 0)


async def case_detail(session: AsyncSession, *, tenant_id: str, case_id: str) -> dict[str, Any]:
    row = await _case(session, tenant_id, case_id)
    events = list((await session.execute(select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.id))).scalars())
    comps = list((await session.execute(select(CompensationRequest).where(CompensationRequest.case_id == case_id).order_by(CompensationRequest.id))).scalars())
    return {"case": row, "events": events, "compensation": comps}


async def list_compensation(session: AsyncSession, *, tenant_id: str, status: str | None, page: int, page_size: int):
    conditions = [CompensationRequest.tenant_id == tenant_id]
    if status:
        conditions.append(CompensationRequest.status == status)
    total = await session.scalar(select(func.count()).select_from(CompensationRequest).where(and_(*conditions)))
    rows = (await session.execute(select(CompensationRequest).where(and_(*conditions)).order_by(CompensationRequest.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return rows, int(total or 0)


async def dashboard(session: AsyncSession, *, tenant_id: str, as_of: datetime) -> dict[str, Any]:
    open_cases = await session.scalar(select(func.count()).select_from(Case).where(Case.tenant_id == tenant_id, Case.status != "resolved"))
    by_priority = {p: int(n) for p, n in (await session.execute(select(Case.priority, func.count()).where(
        Case.tenant_id == tenant_id, Case.status != "resolved").group_by(Case.priority))).all()}
    breaches = await session.scalar(select(func.count()).select_from(Case).where(
        Case.tenant_id == tenant_id,
        or_(and_(Case.status != "resolved", Case.sla_due_at < as_of),
            and_(Case.status == "resolved", Case.resolved_at > Case.sla_due_at))))
    resolved = Case.status == "resolved"
    avg_hours = await session.scalar(select(func.avg(func.extract("epoch", Case.resolved_at - Case.opened_at) / 3600)).where(
        Case.tenant_id == tenant_id, resolved))
    avg_csat = await session.scalar(select(func.avg(Case.satisfaction)).where(Case.tenant_id == tenant_id, Case.satisfaction.isnot(None)))
    escalated = await session.scalar(select(func.count()).select_from(Case).where(Case.tenant_id == tenant_id, Case.escalated.is_(True), Case.status != "resolved"))
    pending = await session.scalar(select(func.count()).select_from(CompensationRequest).where(
        CompensationRequest.tenant_id == tenant_id, CompensationRequest.status == "requested"))
    repeat_rows = (await session.execute(select(Case.customer_id, func.count()).where(Case.tenant_id == tenant_id)
                                         .group_by(Case.customer_id).having(func.count() >= 2).order_by(func.count().desc()))).all()
    return {
        "open_cases": int(open_cases or 0),
        "open_by_priority": by_priority,
        "sla_breaches": int(breaches or 0),
        "average_resolution_hours": str(round(float(avg_hours), 1)) if avg_hours is not None else None,
        "average_satisfaction": str(round(float(avg_csat), 2)) if avg_csat is not None else None,
        "escalated_open": int(escalated or 0),
        "pending_compensation_approvals": int(pending or 0),
        "repeat_complainers": [{"customer_id": cid, "cases": int(n)} for cid, n in repeat_rows],
    }
