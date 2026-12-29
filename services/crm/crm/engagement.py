"""Opportunities, case attachments, segment summaries and contacts.

Callers own the transaction. Every query is tenant-scoped. An opportunity moves through open stages in any order and
ends at won or lost, which never change again.
"""
import hashlib
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from crm.engagement_models import CaseAttachment, Opportunity
from crm.models import Case, Contact, Customer
from crm.service import DomainError

OPEN_STAGES = ("prospecting", "qualification", "proposal", "negotiation")
TERMINAL_STAGES = ("won", "lost")
STAGE_PROBABILITY = {"prospecting": 10, "qualification": 25, "proposal": 50, "negotiation": 75, "won": 100, "lost": 0}
MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"application/pdf", "image/png", "image/jpeg", "text/plain", "text/csv"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(5).upper()}"


async def _customer(session: AsyncSession, tenant_id: str, customer_id: str) -> Customer:
    customer = (await session.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == tenant_id))).scalar_one_or_none()
    if customer is None:
        raise DomainError(404, "customer_not_found", "Customer not found")
    return customer


async def create_opportunity(session: AsyncSession, *, tenant_id: str, customer_id: str, name: str, amount: Decimal,
                             expected_close: date, owner: str) -> Opportunity:
    await _customer(session, tenant_id, customer_id)
    if amount <= 0:
        raise DomainError(422, "invalid_amount", "The opportunity amount must be greater than zero")
    if expected_close < _now().date():
        raise DomainError(422, "invalid_close_date", "Expected close must not be in the past")
    now = _now()
    row = Opportunity(id=_new_id("OPP"), tenant_id=tenant_id, customer_id=customer_id, name=name, stage="prospecting",
                      amount=amount.quantize(Decimal("0.01")), probability=STAGE_PROBABILITY["prospecting"],
                      expected_close=expected_close, owner=owner, created_at=now, updated_at=now)
    session.add(row)
    await session.flush()
    return row


async def move_opportunity(session: AsyncSession, *, tenant_id: str, opportunity_id: str, stage: str) -> Opportunity:
    row = (await session.execute(select(Opportunity).where(Opportunity.id == opportunity_id, Opportunity.tenant_id == tenant_id)
                                 .with_for_update())).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "opportunity_not_found", "Opportunity not found")
    if row.stage in TERMINAL_STAGES:
        raise DomainError(409, "invalid_transition", f"A {row.stage} opportunity cannot change stage")
    if stage == row.stage:
        raise DomainError(409, "invalid_transition", f"The opportunity is already in {stage}")
    row.stage = stage
    row.probability = STAGE_PROBABILITY[stage]
    row.updated_at = _now()
    await session.flush()
    return row


async def list_opportunities(session: AsyncSession, *, tenant_id: str, customer_id: str | None, stage: str | None,
                             page: int, page_size: int) -> tuple[list[Opportunity], int]:
    conditions = [Opportunity.tenant_id == tenant_id]
    if customer_id:
        conditions.append(Opportunity.customer_id == customer_id)
    if stage:
        conditions.append(Opportunity.stage == stage)
    total = await session.scalar(select(func.count()).select_from(Opportunity).where(*conditions))
    rows = (await session.execute(select(Opportunity).where(*conditions).order_by(Opportunity.expected_close, Opportunity.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)


async def get_opportunity(session: AsyncSession, *, tenant_id: str, opportunity_id: str) -> Opportunity:
    row = (await session.execute(select(Opportunity).where(Opportunity.id == opportunity_id, Opportunity.tenant_id == tenant_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "opportunity_not_found", "Opportunity not found")
    return row


async def add_attachment(session: AsyncSession, *, tenant_id: str, case_id: str, filename: str, content_type: str,
                         content: bytes, uploaded_by: str) -> CaseAttachment:
    case = (await session.execute(select(Case).where(Case.id == case_id, Case.tenant_id == tenant_id))).scalar_one_or_none()
    if case is None:
        raise DomainError(404, "case_not_found", "Case not found")
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise DomainError(422, "unsupported_type", f"Content type {content_type} is not accepted")
    if not content:
        raise DomainError(422, "empty_attachment", "The attachment is empty")
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise DomainError(422, "attachment_too_large", "Attachments are limited to 2 MB")
    row = CaseAttachment(id=_new_id("ATT"), tenant_id=tenant_id, case_id=case_id, filename=filename, content_type=content_type,
                         size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), content=content,
                         uploaded_by=uploaded_by, created_at=_now())
    session.add(row)
    await session.flush()
    return row


async def list_attachments(session: AsyncSession, *, tenant_id: str, case_id: str) -> list[CaseAttachment]:
    return list((await session.execute(select(CaseAttachment).where(CaseAttachment.tenant_id == tenant_id, CaseAttachment.case_id == case_id)
                                       .order_by(CaseAttachment.created_at))).scalars())


async def get_attachment(session: AsyncSession, *, tenant_id: str, attachment_id: str) -> CaseAttachment:
    row = (await session.execute(select(CaseAttachment).where(CaseAttachment.id == attachment_id, CaseAttachment.tenant_id == tenant_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "attachment_not_found", "Attachment not found")
    return row


async def segments(session: AsyncSession, *, tenant_id: str) -> list[dict[str, Any]]:
    """Customers, open cases and open pipeline value for each segment and tier."""
    customers = (await session.execute(
        select(Customer.segment, Customer.tier, func.count()).where(Customer.tenant_id == tenant_id).group_by(Customer.segment, Customer.tier)
        .order_by(Customer.segment, Customer.tier))).all()
    open_cases = dict(((seg, tier), int(n)) for seg, tier, n in (await session.execute(
        select(Customer.segment, Customer.tier, func.count()).join(Case, Case.customer_id == Customer.id)
        .where(Customer.tenant_id == tenant_id, Case.status.in_(("open", "in_progress")))
        .group_by(Customer.segment, Customer.tier))).all())
    pipeline = dict(((seg, tier), Decimal(v)) for seg, tier, v in (await session.execute(
        select(Customer.segment, Customer.tier, func.coalesce(func.sum(Opportunity.amount * Opportunity.probability / 100), 0))
        .join(Opportunity, Opportunity.customer_id == Customer.id)
        .where(Customer.tenant_id == tenant_id, Opportunity.stage.in_(OPEN_STAGES))
        .group_by(Customer.segment, Customer.tier))).all())
    return [{"segment": seg, "tier": tier, "customers": int(n), "open_cases": open_cases.get((seg, tier), 0),
             "weighted_pipeline": str(pipeline.get((seg, tier), Decimal("0")).quantize(Decimal("0.01")))}
            for seg, tier, n in customers]


async def contacts_for(session: AsyncSession, *, tenant_id: str, customer_id: str | None, q: str | None,
                       page: int, page_size: int) -> tuple[list[Contact], int]:
    conditions = [Contact.tenant_id == tenant_id]
    if customer_id:
        conditions.append(Contact.customer_id == customer_id)
    if q:
        like = f"%{q}%"
        conditions.append(or_(Contact.name.ilike(like), Contact.email.ilike(like)))
    total = await session.scalar(select(func.count()).select_from(Contact).where(*conditions))
    rows = (await session.execute(select(Contact).where(*conditions).order_by(Contact.name, Contact.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)


async def get_contact(session: AsyncSession, *, tenant_id: str, contact_id: str) -> Contact:
    row = (await session.execute(select(Contact).where(Contact.id == contact_id, Contact.tenant_id == tenant_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "contact_not_found", "Contact not found")
    return row
