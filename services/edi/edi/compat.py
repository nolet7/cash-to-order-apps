"""/v1 read-only compatibility routes reproducing the legacy EDI simulator's list and detail shapes.

Two deliberate differences from the legacy simulator, both recorded in ADR 0004: an accepted purchase order is now
"validated" in the application, and the payload carries the full parsed purchase order (po_number is still present).
The legacy create route is replaced by POST /v2/inbound and POST /v2/outbound.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from edi.api import READ_ROLES, _session
from edi.models import EdiTransaction, TradingPartner

router = APIRouter(prefix="/v1", tags=["legacy-v1"])
SessionDep = Annotated[AsyncSession, Depends(_session)]
LEGACY_STATUS = {("850", "validated"): "accepted"}


async def _legacy(session: AsyncSession, row: EdiTransaction) -> dict:
    partner = await session.get(TradingPartner, row.partner_id) if row.partner_id else None
    return {"id": row.public_id, "document_type": row.doc_type, "partner": partner.name if partner else None,
            "order_id": row.order_id, "status": LEGACY_STATUS.get((row.doc_type, row.status), row.status), "payload": row.summary}


@router.get("/transactions")
async def legacy_transactions(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> list[dict]:
    rows = (await session.execute(select(EdiTransaction).where(EdiTransaction.tenant_id == principal.tenant_id)
                                  .order_by(EdiTransaction.id))).scalars().all()
    return [await _legacy(session, row) for row in rows if row.direction == "inbound" and row.doc_type in ("850", "855", "856", "810", "846")
            or row.direction == "outbound"]


@router.get("/transactions/{transaction_id}")
async def legacy_transaction(transaction_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    row = (await session.execute(select(EdiTransaction).where(EdiTransaction.tenant_id == principal.tenant_id,
                                                               EdiTransaction.public_id == transaction_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "EDI transaction not found")
    return await _legacy(session, row)
