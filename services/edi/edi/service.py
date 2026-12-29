"""EDI business rules. Callers own the transaction and commit it.

Inbound: an interchange is parsed, each transaction is validated and recorded once (duplicates are recognised by partner,
document type and control number), and a functional acknowledgement (997) is generated. A purchase order that validates
is available through the API for the customer's own systems to act on. Nothing here creates orders elsewhere.

Outbound: an operator supplies the business data for an acknowledgement (855), invoice (810), ship notice (856) or
inventory advice (846). The service builds the X12 transaction, assigns control numbers from one sequence, and records it.
Transmission to the trading partner is simulated: the transaction is marked sent in this application only.

Failures that cannot be parsed, or interchanges from unknown partners, become dead letters with the raw text, so an
operator can replay them after the cause is fixed. Validation failures are failed transactions, replayable by re-validation.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from edi import documents, x12
from edi.models import DeadLetter, EdiTransaction, TradingPartner

SENDER = "LSKGLOBAL"
FUNCTIONAL = {"850": "PO", "855": "PR", "810": "IN", "856": "SH", "846": "IB", "997": "FA"}


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass
class Received:
    transaction_id: int | None
    public_id: str | None
    doc_type: str
    control: str
    status: str
    error_code: str | None = None
    dead_letter_id: int | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _next(session: AsyncSession, sequence: str) -> int:
    return (await session.execute(text(f"SELECT nextval('{sequence}')"))).scalar_one()


def _raw_of(transaction: x12.Transaction) -> str:
    return "\n".join(f"{s.name}*{'*'.join(s.elements)}~" for s in transaction.segments) + "\n"


def _emit(session: AsyncSession, tenant_id: str, event_type: str, row: EdiTransaction) -> None:
    enqueue(session, EventEnvelope(
        event_type=event_type, correlation_id=f"edi-{row.public_id}".ljust(8, "0")[:100],
        idempotency_key=f"{event_type}:{row.public_id}:{row.status}", occurred_at=_now(), source="edi", tenant_id=tenant_id,
        payload={"transaction_id": row.public_id, "doc_type": row.doc_type, "direction": row.direction, "status": row.status,
                 "partner_id": row.partner_id, "error_code": row.error_code},
    ))


async def _partner(session: AsyncSession, tenant_id: str, sender_id: str) -> TradingPartner | None:
    return (await session.execute(select(TradingPartner).where(
        TradingPartner.tenant_id == tenant_id, TradingPartner.sender_id == sender_id, TradingPartner.active.is_(True)))).scalar_one_or_none()


async def _record(session: AsyncSession, tenant_id: str, partner: TradingPartner | None, direction: str, doc_type: str, control: str,
                  status: str, summary: dict, raw: str, error_code: str | None = None, error: str | None = None,
                  order_reference: str | None = None) -> EdiTransaction:
    when = _now()
    row = EdiTransaction(
        tenant_id=tenant_id, public_id=f"EDI-{doc_type}-{await _next(session, 'edi_public_seq')}", direction=direction, doc_type=doc_type,
        partner_id=partner.id if partner else None, control_number=control, status=status, order_id=order_reference, summary=summary,
        raw=raw, error_code=error_code, error=error[:500] if error else None, created_at=when, updated_at=when,
    )
    session.add(row)
    await session.flush()
    return row


async def _acknowledge(session: AsyncSession, *, tenant_id: str, partner: TradingPartner, doc_type: str, control: str,
                       accepted: bool, group_functional: str, group_control: str) -> EdiTransaction:
    """Outbound 997 for one inbound transaction. Control numbers come from one sequence, so they never repeat."""
    number = f"{await _next(session, 'edi_control_seq'):09d}"
    when = _now()
    segments = documents.build_997(doc_type, control, accepted, number, group_functional, group_control)
    raw = x12.build(SENDER, partner.sender_id, number, when, [(FUNCTIONAL["997"], number, [segments])])
    return await _record(session, tenant_id, partner, "outbound", "997", number, "sent",
                         {"acknowledged_doc_type": doc_type, "acknowledged_control": control, "accepted": accepted}, raw)


async def _reconcile(session: AsyncSession, tenant_id: str, partner: TradingPartner, ack: dict, row: EdiTransaction) -> None:
    outbound = (await session.execute(select(EdiTransaction).where(
        EdiTransaction.tenant_id == tenant_id, EdiTransaction.direction == "outbound", EdiTransaction.partner_id == partner.id,
        EdiTransaction.doc_type == ack["acknowledged_doc_type"], EdiTransaction.control_number == ack["acknowledged_control"]))).scalar_one_or_none()
    if outbound is None:
        row.status = "unmatched"
        row.error_code = "no_matching_transaction"
        row.error = "The acknowledged control number was not sent to this partner"
        return
    outbound.status = "acknowledged" if ack["accepted"] else "rejected_by_partner"
    outbound.updated_at = _now()
    row.status = "reconciled"


async def _dead_letter(session: AsyncSession, tenant_id: str, raw: str, reason_code: str, detail: str,
                       reuse: DeadLetter | None) -> DeadLetter:
    """A replay that still fails updates the letter it replayed, so the queue does not fill with copies."""
    if reuse is not None:
        reuse.reason_code = reason_code
        reuse.detail = detail[:500]
        await session.flush()
        return reuse
    letter = DeadLetter(tenant_id=tenant_id, transaction_id=None, raw=raw, reason_code=reason_code, detail=detail[:500], attempts=1, created_at=_now())
    session.add(letter)
    await session.flush()
    return letter


async def receive(session: AsyncSession, *, tenant_id: str, raw: str, reuse_letter: DeadLetter | None = None) -> list[Received]:
    """Parse one interchange and record each of its transactions once. Unparseable interchanges and interchanges from
    unknown partners become dead letters that keep the raw text."""
    try:
        interchange = x12.parse(raw)
    except x12.X12Error as error:
        letter = await _dead_letter(session, tenant_id, raw, error.code, error.message, reuse_letter)
        return [Received(None, None, "?", "", "dead_lettered", error.code, letter.id)]
    partner = await _partner(session, tenant_id, interchange.sender)
    if partner is None:
        letter = await _dead_letter(session, tenant_id, raw, "unknown_partner",
                                    f"No active trading partner with sender ID {interchange.sender}", reuse_letter)
        return [Received(None, None, "?", "", "dead_lettered", "unknown_partner", letter.id)]
    results = []
    for group in interchange.groups:
        for transaction in group.transactions:
            results.append(await _receive_one(session, tenant_id, partner, group, transaction))
    return results


async def _receive_one(session: AsyncSession, tenant_id: str, partner: TradingPartner, group: x12.Group, transaction: x12.Transaction) -> Received:
    doc_type, control = transaction.doc_type, transaction.control
    group_info = {"group_functional": group.functional, "group_control": group.control}
    raw = _raw_of(transaction)
    if doc_type not in documents.SUPPORTED_INBOUND:
        row = await _record(session, tenant_id, partner, "inbound", doc_type, control, "rejected", group_info, raw,
                            "unsupported_doc", f"Document type {doc_type} is not accepted inbound")
        _emit(session, tenant_id, "transaction.failed", row)
        return Received(row.id, row.public_id, doc_type, control, "rejected", "unsupported_doc")
    duplicate = (await session.execute(select(EdiTransaction).where(
        EdiTransaction.tenant_id == tenant_id, EdiTransaction.direction == "inbound", EdiTransaction.partner_id == partner.id,
        EdiTransaction.doc_type == doc_type, EdiTransaction.control_number == control))).scalar_one_or_none()
    if duplicate is not None:
        return Received(duplicate.id, duplicate.public_id, doc_type, control, "duplicate")
    try:
        parsed = documents.parse_850(transaction) if doc_type == "850" else documents.parse_997(transaction)
    except documents.DocumentError as error:
        row = await _record(session, tenant_id, partner, "inbound", doc_type, control, "rejected", group_info, raw, error.code, error.message)
        _emit(session, tenant_id, "transaction.failed", row)
        if doc_type == "850":
            await _acknowledge(session, tenant_id=tenant_id, partner=partner, doc_type=doc_type, control=control, accepted=False,
                               group_functional=group.functional, group_control=group.control)
        return Received(row.id, row.public_id, doc_type, control, "rejected", error.code)
    summary = {**parsed, **group_info}
    if doc_type == "997":
        row = await _record(session, tenant_id, partner, "inbound", doc_type, control, "received", summary, raw)
        await _reconcile(session, tenant_id, partner, parsed, row)
        await session.flush()
        return Received(row.id, row.public_id, doc_type, control, row.status)
    row = await _record(session, tenant_id, partner, "inbound", doc_type, control, "validated", summary, raw,
                        order_reference=parsed["po_number"])
    _emit(session, tenant_id, "transaction.received", row)
    _emit(session, tenant_id, "transaction.validated", row)
    await _acknowledge(session, tenant_id=tenant_id, partner=partner, doc_type=doc_type, control=control, accepted=True,
                       group_functional=group.functional, group_control=group.control)
    return Received(row.id, row.public_id, doc_type, control, "validated")


async def replay_transaction(session: AsyncSession, *, tenant_id: str, public_id: str) -> EdiTransaction:
    """Re-validate a failed inbound transaction from its stored text, after the validation rules or the partner set-up changed."""
    row = (await session.execute(select(EdiTransaction).where(EdiTransaction.tenant_id == tenant_id, EdiTransaction.public_id == public_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "transaction_not_found", "Transaction not found")
    if row.direction != "inbound" or row.status != "rejected":
        raise DomainError(409, "not_replayable", "Only rejected inbound transactions can be replayed")
    partner = await session.get(TradingPartner, row.partner_id) if row.partner_id else None
    if partner is None:
        raise DomainError(409, "unknown_partner", "The sending partner is not set up")
    segments = []
    for line in row.raw.strip().split(chr(10)):
        parts = line.rstrip("~").split("*")
        segments.append(x12.Segment(parts[0], tuple(parts[1:])))
    transaction = x12.Transaction(doc_type=row.doc_type, control=row.control_number, segments=tuple(segments))
    try:
        parsed = documents.parse_850(transaction) if row.doc_type == "850" else documents.parse_997(transaction)
    except documents.DocumentError as error:
        row.error_code = error.code
        row.error = error.message[:500]
        row.updated_at = _now()
        await session.flush()
        return row
    row.status = "validated"
    row.error_code = None
    row.error = None
    row.summary = {**parsed, **{k: v for k, v in row.summary.items() if k.startswith("group_")}}
    row.updated_at = _now()
    _emit(session, tenant_id, "transaction.validated", row)
    await session.flush()
    return row


async def create_outbound(session: AsyncSession, *, tenant_id: str, doc_type: str, partner: TradingPartner, payload: dict[str, Any]) -> EdiTransaction:
    """Build an outbound transaction from the business data the operator supplied. Nothing is fetched from other systems."""
    if doc_type not in documents.SUPPORTED_OUTBOUND:
        raise DomainError(422, "unsupported_doc", f"Document type {doc_type} cannot be sent outbound")
    control = f"{await _next(session, 'edi_control_seq'):09d}"
    when = _now()
    if doc_type == "855":
        lines = payload["lines"]
        segments = documents.build_855(payload["po_number"], partner.sender_id, when, lines, control)
        summary: dict[str, Any] = {"po_number": payload["po_number"], "order_status": payload.get("order_status", "accepted"), "lines": len(lines)}
        reference = payload["po_number"]
    elif doc_type == "810":
        lines = payload["lines"]
        segments = documents.build_810(payload["invoice_id"], payload["po_number"], date.fromisoformat(payload["issued_on"]),
                                       Decimal(payload["total"]), lines, control)
        summary = {"invoice_id": payload["invoice_id"], "total": payload["total"], "po_number": payload["po_number"]}
        reference = payload["invoice_id"]
    elif doc_type == "856":
        segments = documents.build_856(payload["shipment_id"], payload.get("tracking_number"), datetime.fromisoformat(payload["shipped_at"]), control)
        summary = {"shipment_id": payload["shipment_id"], "tracking_number": payload.get("tracking_number"), "po_number": payload.get("po_number")}
        reference = payload.get("po_number")
    else:
        rows = payload["rows"]
        segments = documents.build_846(rows, when, control)
        summary = {"skus": len(rows)}
        reference = None
    raw = x12.build(SENDER, partner.sender_id, control, when, [(FUNCTIONAL[doc_type], control, [segments])])
    row = await _record(session, tenant_id, partner, "outbound", doc_type, control, "sent", summary, raw, order_reference=reference)
    _emit(session, tenant_id, "transaction.sent", row)
    await session.flush()
    return row


async def list_transactions(session: AsyncSession, *, tenant_id: str, direction: str | None, doc_type: str | None, status: str | None,
                            partner_id: str | None, q: str | None, sort: str, descending: bool, page: int, page_size: int):
    conditions: list[Any] = [EdiTransaction.tenant_id == tenant_id]
    if direction:
        conditions.append(EdiTransaction.direction == direction)
    if doc_type:
        conditions.append(EdiTransaction.doc_type == doc_type)
    if status:
        conditions.append(EdiTransaction.status == status)
    if partner_id:
        conditions.append(EdiTransaction.partner_id == partner_id)
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(EdiTransaction.public_id.ilike(pattern), EdiTransaction.order_id.ilike(pattern)))
    columns = {"created_at": EdiTransaction.created_at, "doc_type": EdiTransaction.doc_type, "status": EdiTransaction.status}
    order_by = columns[sort].desc() if descending else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(EdiTransaction).where(and_(*conditions)))
    rows = (await session.execute(select(EdiTransaction).where(and_(*conditions)).order_by(order_by, EdiTransaction.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), int(total or 0)


async def dashboard(session: AsyncSession, *, tenant_id: str) -> dict[str, Any]:
    by_status = {f"{d}:{s}": int(n) for d, s, n in (await session.execute(
        select(EdiTransaction.direction, EdiTransaction.status, func.count()).where(EdiTransaction.tenant_id == tenant_id)
        .group_by(EdiTransaction.direction, EdiTransaction.status))).all()}
    open_letters = await session.scalar(select(func.count()).select_from(DeadLetter).where(
        DeadLetter.tenant_id == tenant_id, DeadLetter.resolved_at.is_(None)))
    sent = await session.scalar(select(func.count()).select_from(EdiTransaction).where(
        EdiTransaction.tenant_id == tenant_id, EdiTransaction.direction == "outbound", EdiTransaction.doc_type != "997"))
    acknowledged = await session.scalar(select(func.count()).select_from(EdiTransaction).where(
        EdiTransaction.tenant_id == tenant_id, EdiTransaction.direction == "outbound", EdiTransaction.status == "acknowledged"))
    return {
        "by_status": by_status,
        "open_dead_letters": int(open_letters or 0),
        "outbound_acknowledged_percent": round(100 * int(acknowledged or 0) / int(sent), 1) if sent else None,
        "validated_purchase_orders": by_status.get("inbound:validated", 0),
    }
