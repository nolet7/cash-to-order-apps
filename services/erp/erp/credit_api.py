"""Read-only credit note list for finance. Credit notes are posted by the CRM approval flow, never by hand."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from erp.api import READ_ROLES, _session
from erp.models import CreditNote

router = APIRouter(prefix="/v2", tags=["v2"])
SessionDep = Annotated[AsyncSession, Depends(_session)]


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
    return {
        "items": [
            {"id": n.id, "invoice_id": n.invoice_id, "order_id": n.order_id, "customer_id": n.customer_id,
             "compensation_request_id": n.compensation_request_id, "amount": str(n.amount), "reason": n.reason,
             "posted_by": n.posted_by, "posted_at": n.posted_at}
            for n in rows
        ],
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
    }
