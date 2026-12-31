"""Finance and procurement rules. Callers own the transaction and commit it.

Money is Decimal throughout. An invoice's balance is its amount less cash received, less refunds paid, less credit notes
posted against it. Every state change writes an outbox event for the application's webhooks.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from erp.finance_models import (GoodsReceipt, GoodsReceiptLine, Payment, PurchaseOrder, PurchaseOrderLine, RefundRequest,
                                Requisition, RequisitionLine, Supplier, SupplierInvoice)
from erp.models import CreditNote, Invoice, Product
from erp.service import DomainError, next_number

CENT = Decimal("0.01")
OPEN_REFUND_STATES = ("requested", "approved")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def _event(session: AsyncSession, tenant_id: str, event_type: str, payload: dict[str, Any], key: str) -> None:
    enqueue(session, EventEnvelope(
        event_type=event_type, correlation_id=f"erp-{key}".ljust(8, "0")[:100], idempotency_key=f"{event_type}:{key}",
        occurred_at=_now(), source="erp", tenant_id=tenant_id, payload=payload,
    ))


async def _invoice(session: AsyncSession, tenant_id: str, invoice_id: str) -> Invoice:
    invoice = (await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id))).scalar_one_or_none()
    if invoice is None:
        raise DomainError(404, "invoice_not_found", "Invoice not found")
    return invoice


async def credited(session: AsyncSession, tenant_id: str, invoice_id: str) -> Decimal:
    total = await session.scalar(select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
        CreditNote.tenant_id == tenant_id, CreditNote.invoice_id == invoice_id))
    return Decimal(total or 0)


async def balance(session: AsyncSession, tenant_id: str, invoice: Invoice) -> Decimal:
    return _money(invoice.amount - invoice.paid_amount - await credited(session, tenant_id, invoice.id))


def _status_for(invoice: Invoice, open_balance: Decimal) -> str:
    if open_balance <= 0:
        return "paid"
    return "partially_paid" if invoice.paid_amount > 0 else "open"


async def record_payment(session: AsyncSession, *, tenant_id: str, invoice_id: str, amount: Decimal, received_on: date, method: str,
                         reference: str | None, idempotency_key: str, actor: str) -> Payment:
    existing = (await session.execute(select(Payment).where(Payment.tenant_id == tenant_id, Payment.idempotency_key == idempotency_key))).scalar_one_or_none()
    if existing is not None:
        if existing.invoice_id != invoice_id or existing.amount != _money(amount):
            raise DomainError(409, "idempotency_conflict", "This Idempotency-Key was used for a different payment")
        return existing
    invoice = await _invoice(session, tenant_id, invoice_id)
    if invoice.status == "pending_approval":
        raise DomainError(409, "invoice_not_approved", "Payments cannot be recorded against an invoice awaiting approval")
    open_balance = await balance(session, tenant_id, invoice)
    if open_balance <= 0:
        raise DomainError(409, "already_settled", "This invoice has no balance to pay")
    if _money(amount) > open_balance:
        raise DomainError(422, "overpayment", f"Payment exceeds the open balance of {open_balance}")
    number = await next_number(session, "payment_seq")
    invoice.paid_amount = _money(invoice.paid_amount + amount)
    invoice.status = _status_for(invoice, open_balance - _money(amount))
    row = Payment(id=f"PAY-{number}", tenant_id=tenant_id, invoice_id=invoice_id, amount=_money(amount), received_on=received_on,
                  method=method, reference=reference, idempotency_key=idempotency_key, recorded_by=actor, created_at=_now())
    session.add(row)
    await session.flush()
    _event(session, tenant_id, "payment.received", {"payment_id": row.id, "invoice_id": invoice_id, "amount": str(row.amount)}, row.id)
    await session.flush()
    return row


async def request_refund(session: AsyncSession, *, tenant_id: str, invoice_id: str, amount: Decimal, reason: str, actor: str) -> RefundRequest:
    invoice = await _invoice(session, tenant_id, invoice_id)
    pending = await session.scalar(select(func.coalesce(func.sum(RefundRequest.amount), 0)).where(
        RefundRequest.tenant_id == tenant_id, RefundRequest.invoice_id == invoice_id, RefundRequest.status.in_(OPEN_REFUND_STATES)))
    refundable = _money(invoice.paid_amount - Decimal(pending or 0))
    if _money(amount) > refundable:
        raise DomainError(422, "above_refundable", f"Only {refundable} of cash received can be refunded")
    number = await next_number(session, "refund_seq")
    row = RefundRequest(id=f"RFD-{number}", tenant_id=tenant_id, invoice_id=invoice_id, customer_id=invoice.customer_id,
                        amount=_money(amount), reason=reason, status="requested", requested_by=actor, created_at=_now())
    session.add(row)
    await session.flush()
    _event(session, tenant_id, "refund.requested", {"refund_id": row.id, "invoice_id": invoice_id, "amount": str(row.amount)}, row.id)
    await session.flush()
    return row


async def _refund(session: AsyncSession, tenant_id: str, refund_id: str) -> RefundRequest:
    row = (await session.execute(select(RefundRequest).where(RefundRequest.tenant_id == tenant_id, RefundRequest.id == refund_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "refund_not_found", "Refund request not found")
    return row


async def decide_refund(session: AsyncSession, *, tenant_id: str, refund_id: str, approve: bool, note: str | None, actor: str) -> RefundRequest:
    row = await _refund(session, tenant_id, refund_id)
    if row.status != "requested":
        raise DomainError(409, "invalid_transition", f"Only requested refunds can be decided (status is {row.status})")
    if row.requested_by == actor:
        raise DomainError(403, "segregation_of_duties", "The person who requested the refund cannot approve it")
    row.status = "approved" if approve else "rejected"
    row.decided_by, row.decided_at, row.decision_note = actor, _now(), note
    await session.flush()
    _event(session, tenant_id, "refund.approved" if approve else "refund.rejected", {"refund_id": row.id, "amount": str(row.amount)}, row.id)
    await session.flush()
    return row


async def mark_refund_paid(session: AsyncSession, *, tenant_id: str, refund_id: str) -> RefundRequest:
    row = await _refund(session, tenant_id, refund_id)
    if row.status != "approved":
        raise DomainError(409, "invalid_transition", "Only approved refunds can be paid")
    invoice = await _invoice(session, tenant_id, row.invoice_id)
    invoice.paid_amount = _money(invoice.paid_amount - row.amount)
    open_balance = await balance(session, tenant_id, invoice)
    invoice.status = _status_for(invoice, open_balance)
    row.status, row.paid_at = "paid", _now()
    await session.flush()
    _event(session, tenant_id, "refund.paid", {"refund_id": row.id, "amount": str(row.amount)}, row.id)
    await session.flush()
    return row


async def ar_aging(session: AsyncSession, *, tenant_id: str, as_of: date) -> dict[str, Any]:
    invoices = (await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id).order_by(Invoice.id))).scalars().all()
    buckets = {"current": Decimal("0"), "days_1_30": Decimal("0"), "days_31_60": Decimal("0"), "days_61_90": Decimal("0"), "days_over_90": Decimal("0")}
    by_customer: dict[str, Decimal] = {}
    for invoice in invoices:
        open_balance = await balance(session, tenant_id, invoice)
        if open_balance <= 0:
            continue
        overdue = (as_of - invoice.due_date).days
        key = ("current" if overdue <= 0 else "days_1_30" if overdue <= 30 else "days_31_60" if overdue <= 60
               else "days_61_90" if overdue <= 90 else "days_over_90")
        buckets[key] += open_balance
        by_customer[invoice.customer_id] = by_customer.get(invoice.customer_id, Decimal("0")) + open_balance
    total = sum(buckets.values(), Decimal("0"))
    top = sorted(by_customer.items(), key=lambda item: item[1], reverse=True)[:20]
    return {"as_of": as_of, "total_outstanding": str(_money(total)), "buckets": {k: str(_money(v)) for k, v in buckets.items()},
            "top_customers": [{"customer_id": cid, "outstanding": str(_money(amount))} for cid, amount in top]}


async def create_supplier(session: AsyncSession, *, tenant_id: str, name: str, email: str, payment_terms_days: int) -> Supplier:
    number = await next_number(session, "supplier_seq")
    row = Supplier(id=f"SUP-{number}", tenant_id=tenant_id, name=name, email=email, payment_terms_days=payment_terms_days, active=True)
    session.add(row)
    await session.flush()
    return row


async def create_requisition(session: AsyncSession, *, tenant_id: str, department: str, lines: list[dict], actor: str) -> Requisition:
    skus = [line["product_sku"] for line in lines]
    if len(set(skus)) != len(skus):
        raise DomainError(422, "duplicate_sku", "Each product may appear once per requisition")
    for sku in skus:
        if await session.get(Product, sku) is None:
            raise DomainError(422, "unknown_product", f"Unknown product: {sku}")
    number = await next_number(session, "requisition_seq")
    row = Requisition(id=f"REQ-{number}", tenant_id=tenant_id, department=department, status="draft", requested_by=actor, created_at=_now())
    session.add(row)
    await session.flush()
    for index, line in enumerate(lines, start=1):
        session.add(RequisitionLine(tenant_id=tenant_id, requisition_id=row.id, line_no=index, product_sku=line["product_sku"],
                                    quantity=line["quantity"], estimated_unit_cost=line["estimated_unit_cost"]))
    await session.flush()
    return row


async def _requisition(session: AsyncSession, tenant_id: str, requisition_id: str) -> Requisition:
    row = (await session.execute(select(Requisition).where(Requisition.tenant_id == tenant_id, Requisition.id == requisition_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "requisition_not_found", "Requisition not found")
    return row


async def submit_requisition(session: AsyncSession, *, tenant_id: str, requisition_id: str, actor: str) -> Requisition:
    row = await _requisition(session, tenant_id, requisition_id)
    if row.status != "draft":
        raise DomainError(409, "invalid_transition", "Only draft requisitions can be submitted")
    if row.requested_by != actor:
        raise DomainError(403, "not_requester", "Only the requester can submit this requisition")
    row.status = "submitted"
    await session.flush()
    _event(session, tenant_id, "requisition.submitted", {"requisition_id": row.id}, row.id)
    await session.flush()
    return row


async def decide_requisition(session: AsyncSession, *, tenant_id: str, requisition_id: str, approve: bool, note: str | None, actor: str) -> Requisition:
    row = await _requisition(session, tenant_id, requisition_id)
    if row.status != "submitted":
        raise DomainError(409, "invalid_transition", "Only submitted requisitions can be decided")
    if row.requested_by == actor:
        raise DomainError(403, "segregation_of_duties", "The requester cannot approve their own requisition")
    row.status = "approved" if approve else "rejected"
    row.decided_by, row.decided_at = actor, _now()
    await session.flush()
    _event(session, tenant_id, "requisition.approved" if approve else "requisition.rejected", {"requisition_id": row.id, "note": note}, row.id)
    await session.flush()
    return row


async def requisition_lines(session: AsyncSession, tenant_id: str, requisition_id: str) -> list[RequisitionLine]:
    return list((await session.execute(select(RequisitionLine).where(RequisitionLine.tenant_id == tenant_id, RequisitionLine.requisition_id == requisition_id)
                                       .order_by(RequisitionLine.line_no))).scalars())


async def create_purchase_order(session: AsyncSession, *, tenant_id: str, requisition_id: str, supplier_id: str, actor: str) -> PurchaseOrder:
    row = await _requisition(session, tenant_id, requisition_id)
    if row.status != "approved":
        raise DomainError(409, "requisition_not_approved", "Only approved requisitions become purchase orders")
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None or supplier.tenant_id != tenant_id or not supplier.active:
        raise DomainError(404, "supplier_not_found", "Supplier not found or inactive")
    lines = await requisition_lines(session, tenant_id, requisition_id)
    total = sum((line.estimated_unit_cost * line.quantity for line in lines), Decimal("0"))
    number = await next_number(session, "purchase_order_seq")
    order = PurchaseOrder(id=f"PO-{number}", tenant_id=tenant_id, supplier_id=supplier_id, status="open", total=_money(total),
                          created_by=actor, created_at=_now())
    session.add(order)
    await session.flush()
    for line in lines:
        session.add(PurchaseOrderLine(tenant_id=tenant_id, purchase_order_id=order.id, line_no=line.line_no, product_sku=line.product_sku,
                                      quantity=line.quantity, unit_cost=line.estimated_unit_cost, received_quantity=0))
    row.status, row.purchase_order_id = "converted", order.id
    await session.flush()
    _event(session, tenant_id, "purchase_order.created", {"purchase_order_id": order.id, "supplier_id": supplier_id, "total": str(order.total)}, order.id)
    await session.flush()
    return order


async def _purchase_order(session: AsyncSession, tenant_id: str, po_id: str) -> PurchaseOrder:
    row = (await session.execute(select(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == po_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "purchase_order_not_found", "Purchase order not found")
    return row


async def post_goods_receipt(session: AsyncSession, *, tenant_id: str, po_id: str, lines: list[dict], received_on: date, actor: str) -> GoodsReceipt:
    order = await _purchase_order(session, tenant_id, po_id)
    if order.status == "closed":
        raise DomainError(409, "invalid_transition", "A closed purchase order cannot receive goods")
    po_lines = {line.line_no: line for line in (await session.execute(select(PurchaseOrderLine).where(
        PurchaseOrderLine.purchase_order_id == po_id, PurchaseOrderLine.tenant_id == tenant_id))).scalars()}
    for item in lines:
        target = po_lines.get(item["line_no"])
        if target is None:
            raise DomainError(422, "unknown_line", f"Purchase order has no line {item['line_no']}")
        if target.received_quantity + item["quantity"] > target.quantity:
            raise DomainError(422, "over_receipt", f"Line {item['line_no']} would receive more than ordered")
    number = await next_number(session, "goods_receipt_seq")
    receipt = GoodsReceipt(id=f"GR-{number}", tenant_id=tenant_id, purchase_order_id=po_id, received_by=actor, received_on=received_on, created_at=_now())
    session.add(receipt)
    await session.flush()
    for item in lines:
        target = po_lines[item["line_no"]]
        target.received_quantity += item["quantity"]
        session.add(GoodsReceiptLine(tenant_id=tenant_id, goods_receipt_id=receipt.id, purchase_order_line_id=target.id, quantity=item["quantity"]))
    if all(line.received_quantity == line.quantity for line in po_lines.values()):
        order.status = "received"
    await session.flush()
    _event(session, tenant_id, "goods_receipt.posted", {"goods_receipt_id": receipt.id, "purchase_order_id": po_id}, receipt.id)
    await session.flush()
    return receipt


async def received_value(session: AsyncSession, tenant_id: str, po_id: str) -> Decimal:
    lines = (await session.execute(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po_id, PurchaseOrderLine.tenant_id == tenant_id))).scalars()
    return sum((line.unit_cost * line.received_quantity for line in lines), Decimal("0"))


async def record_supplier_invoice(session: AsyncSession, *, tenant_id: str, po_id: str, supplier_reference: str, amount: Decimal,
                                  issued_on: date, actor: str) -> SupplierInvoice:
    order = await _purchase_order(session, tenant_id, po_id)
    existing = (await session.execute(select(SupplierInvoice).where(SupplierInvoice.tenant_id == tenant_id,
                                                                    SupplierInvoice.supplier_id == order.supplier_id,
                                                                    SupplierInvoice.supplier_reference == supplier_reference))).scalar_one_or_none()
    if existing is not None:
        if existing.purchase_order_id != po_id or existing.amount != _money(amount):
            raise DomainError(409, "duplicate_invoice", "This supplier invoice reference was recorded with different details")
        return existing
    value = await received_value(session, tenant_id, po_id)
    if _money(amount) > _money(value):
        raise DomainError(422, "exceeds_received_value", f"The invoice exceeds the value received ({_money(value)})")
    supplier = await session.get(Supplier, order.supplier_id)
    number = await next_number(session, "supplier_invoice_seq")
    row = SupplierInvoice(id=f"SINV-{number}", tenant_id=tenant_id, supplier_id=order.supplier_id, purchase_order_id=po_id,
                          supplier_reference=supplier_reference, amount=_money(amount), issued_on=issued_on,
                          due_date=issued_on + timedelta(days=supplier.payment_terms_days), created_by=actor, created_at=_now())
    session.add(row)
    await session.flush()
    _event(session, tenant_id, "supplier_invoice.recorded", {"supplier_invoice_id": row.id, "purchase_order_id": po_id, "amount": str(row.amount)}, row.id)
    await session.flush()
    return row
