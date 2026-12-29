"""Credit notes: a finance approver posts one against an invoice, and finance lists them.

Posting is a deliberate, authorised action with an Idempotency-Key. The ERP never posts a credit note on its own,
and it never reads an approval held in another system. external_reference is recorded as text for audit only.
"""
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from erp.api import READ_ROLES, _session
from erp.credit_notes import post_credit_note
from erp.models import CreditNote
from erp.service import DomainError

router = APIRouter(prefix="/v2", tags=["v2"])
SessionDep = Annotated[AsyncSession, Depends(_session)]
POST_ROLES = ("finance_approver",)


class CreditNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=10, max_length=500)
    external_reference: str | None = Field(default=None, max_length=120)


def _out(note: CreditNote) -> dict:
    return {"id": note.id, "invoice_id": note.invoice_id, "order_id": note.order_id, "customer_id": note.customer_id,
            "amount": str(note.amount), "reason": note.reason, "external_reference": note.external_reference,
            "posted_by": note.posted_by, "posted_at": note.posted_at}


@router.post("/invoices/{invoice_id}/credit-notes", status_code=201, summary="Post a credit note (finance approver, idempotent)")
async def create_credit_note(invoice_id: str, payload: CreditNoteIn, request: Request,
                             principal: Annotated[Principal, Depends(require_roles(*POST_ROLES))],
                             idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=4, max_length=200)]) -> dict:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            note = await post_credit_note(
                session, tenant_id=principal.tenant_id, invoice_id=invoice_id, amount=payload.amount, reason=payload.reason,
                external_reference=payload.external_reference, idempotency_key=idempotency_key,
                actor=principal.username or principal.subject,
                correlation_id=current_correlation_id() or accept_correlation_id(str(uuid.uuid4())),
            )
        except DomainError as error:
            raise HTTPException(error.status, {"code": error.code, "message": error.message}) from error
        return _out(note)


@router.get("/credit-notes")
async def list_credit_notes(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    order_id: str | None = Query(default=None, max_length=40),
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    conditions = [CreditNote.tenant_id == principal.tenant_id]
    if order_id:
        conditions.append(CreditNote.order_id == order_id)
    total = await session.scalar(select(func.count()).select_from(CreditNote).where(*conditions))
    rows = (await session.execute(select(CreditNote).where(*conditions).order_by(CreditNote.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [_out(n) for n in rows], "total": int(total or 0), "page": page, "page_size": page_size}
