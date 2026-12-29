"""Quotations, price agreements, fulfilment, backorders, invoice creation and approval, and customer financial history.

Callers own the transaction and commit it. Every query filters by tenant_id. Money is Decimal throughout.
The ERP does not move stock: fulfilment quantities are what the operator reports, and the WMS is not called.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from erp.commerce_models import PriceAgreement, Quotation, QuotationLine
from erp.finance import balance as invoice_balance
from erp.finance_models import Payment, RefundRequest
from erp.models import CreditNote, Customer, Invoice, Product, SalesOrder, SalesOrderLine
from erp.schemas import LineIn, SalesOrderCreate
from erp.service import BILLABLE_STATUSES, CENT, PRICE_PLACES, DomainError, create_order, money, next_number, price_line

FULFILLABLE_STATUSES = ("confirmed", "partially_fulfilled")
QUOTE_OPEN_STATES = ("draft", "sent")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event(event_type: str, tenant_id: str, key: str, correlation_id: str, payload: dict[str, Any]) -> EventEnvelope:
    """Each emission is its own event, so the key only has to be unique per emission."""
    return EventEnvelope(
        event_type=event_type, correlation_id=correlation_id, idempotency_key=f"{event_type}:{key}:{uuid.uuid4().hex}",
        occurred_at=_now(), source="erp", tenant_id=tenant_id, payload=payload,
    )


# ---------- price agreements ----------

async def create_price_agreement(session: AsyncSession, *, tenant_id: str, customer_id: str, product_sku: str, unit_price: Decimal,
                                 valid_from: date, valid_until: date | None, actor: str) -> PriceAgreement:
    customer = await session.get(Customer, customer_id)
    if customer is None or customer.tenant_id != tenant_id:
        raise DomainError(404, "customer_not_found", "Customer not found")
    product = await session.get(Product, product_sku)
    if product is None or product.tenant_id != tenant_id:
        raise DomainError(422, "unknown_product", f"Unknown product: {product_sku}")
    if valid_until is not None and valid_until < valid_from:
        raise DomainError(422, "invalid_period", "valid_until is before valid_from")
    row = PriceAgreement(tenant_id=tenant_id, customer_id=customer_id, product_sku=product_sku,
                         unit_price=unit_price.quantize(PRICE_PLACES), valid_from=valid_from, valid_until=valid_until, created_by=actor)
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as error:  # the unique period constraint is the only expected conflict here
        raise DomainError(409, "agreement_exists", "A price agreement already starts on this date for this customer and SKU") from error
    return row


async def list_price_agreements(session: AsyncSession, *, tenant_id: str, customer_id: str | None) -> list[PriceAgreement]:
    query = select(PriceAgreement).where(PriceAgreement.tenant_id == tenant_id)
    if customer_id:
        query = query.where(PriceAgreement.customer_id == customer_id)
    return list((await session.execute(query.order_by(PriceAgreement.customer_id, PriceAgreement.product_sku, PriceAgreement.valid_from))).scalars())


# ---------- quotations ----------

async def _quotation(session: AsyncSession, tenant_id: str, quotation_id: str) -> Quotation:
    quote = (await session.execute(select(Quotation).where(Quotation.id == quotation_id, Quotation.tenant_id == tenant_id))).scalar_one_or_none()
    if quote is None:
        raise DomainError(404, "quotation_not_found", "Quotation not found")
    return quote


async def create_quotation(session: AsyncSession, *, tenant_id: str, customer_id: str, lines: list[LineIn], valid_until: date,
                           customer_po_ref: str | None, requested_delivery: date | None, actor: str, correlation_id: str) -> Quotation:
    customer = await session.get(Customer, customer_id)
    if customer is None or customer.tenant_id != tenant_id:
        raise DomainError(404, "customer_not_found", "Customer not found")
    if valid_until < date.today():
        raise DomainError(422, "invalid_validity", "A quotation must be valid until a date in the future")
    products = {p.sku: p for p in (await session.execute(select(Product).where(Product.tenant_id == tenant_id,
                                                                              Product.sku.in_({l.product_sku for l in lines})))).scalars()}
    missing = sorted({l.product_sku for l in lines} - products.keys())
    if missing:
        raise DomainError(422, "unknown_product", f"Unknown product: {missing[0]}")
    today = _now().date()
    priced = []
    for number, line in enumerate(lines, start=1):
        product = products[line.product_sku]
        list_unit, unit, discount, total = await price_line(
            session, tenant_id=tenant_id, customer=customer, product=product, quantity=line.quantity,
            requested_price=line.unit_price, discount_percent=line.discount_percent, today=today,
        )
        priced.append(QuotationLine(line_no=number, product_sku=product.sku, uom=product.uom, quantity=line.quantity,
                                    list_unit_price=list_unit, unit_price=unit, discount_percent=discount, line_total=total))
    total = sum((l.line_total for l in priced), Decimal("0")).quantize(CENT)
    number = await next_number(session, "quotation_seq")
    quote = Quotation(id=f"QUO-{number}", tenant_id=tenant_id, customer_id=customer_id, customer_po_ref=customer_po_ref,
                      requested_delivery=requested_delivery, status="draft", valid_until=valid_until,
                      subtotal_amount=total, total_amount=total, created_by=actor, created_at=_now(), lines=priced)
    session.add(quote)
    await session.flush()
    enqueue(session, _event("quotation.created", tenant_id, quote.id, correlation_id, {"id": quote.id, "customer_id": customer_id,
                                                                                       "total_amount": money(total)}))
    await session.flush()
    return quote


async def get_quotation(session: AsyncSession, *, tenant_id: str, quotation_id: str) -> Quotation:
    return await _quotation(session, tenant_id, quotation_id)


async def list_quotations(session: AsyncSession, *, tenant_id: str, customer_id: str | None, status: str | None) -> list[Quotation]:
    query = select(Quotation).where(Quotation.tenant_id == tenant_id)
    if customer_id:
        query = query.where(Quotation.customer_id == customer_id)
    if status:
        query = query.where(Quotation.status == status)
    return list((await session.execute(query.order_by(Quotation.created_at.desc()).limit(200))).scalars())


async def _move_quote(session: AsyncSession, quote: Quotation, *, allowed_from: tuple[str, ...], to: str, correlation_id: str,
                      event: str) -> Quotation:
    if quote.status not in allowed_from:
        raise DomainError(409, "invalid_transition", f"A {quote.status} quotation cannot move to {to}")
    quote.status = to
    if to == "sent":
        quote.sent_at = _now()
    else:
        quote.decided_at = _now()
    enqueue(session, _event(event, quote.tenant_id, quote.id, correlation_id, {"id": quote.id, "status": to}))
    await session.flush()
    return quote


async def send_quotation(session: AsyncSession, *, tenant_id: str, quotation_id: str, correlation_id: str) -> Quotation:
    quote = await _quotation(session, tenant_id, quotation_id)
    if quote.valid_until < date.today():
        raise DomainError(409, "quotation_expired", "This quotation has passed its validity date")
    return await _move_quote(session, quote, allowed_from=("draft",), to="sent", correlation_id=correlation_id, event="quotation.sent")


async def accept_quotation(session: AsyncSession, *, tenant_id: str, quotation_id: str, correlation_id: str) -> Quotation:
    quote = await _quotation(session, tenant_id, quotation_id)
    if quote.status == "sent" and quote.valid_until < date.today():
        raise DomainError(409, "quotation_expired", "This quotation has expired and cannot be accepted")
    return await _move_quote(session, quote, allowed_from=("sent",), to="accepted", correlation_id=correlation_id, event="quotation.accepted")


async def reject_quotation(session: AsyncSession, *, tenant_id: str, quotation_id: str, correlation_id: str) -> Quotation:
    quote = await _quotation(session, tenant_id, quotation_id)
    return await _move_quote(session, quote, allowed_from=QUOTE_OPEN_STATES, to="rejected", correlation_id=correlation_id, event="quotation.rejected")


async def convert_quotation(session: AsyncSession, *, tenant_id: str, quotation_id: str, actor: str, correlation_id: str) -> SalesOrder:
    """Turn an accepted quotation into a draft sales order at the quoted prices. Converting twice is refused."""
    quote = await _quotation(session, tenant_id, quotation_id)
    if quote.status != "accepted":
        raise DomainError(409, "invalid_transition", f"Only accepted quotations can be converted (status is {quote.status})")
    if quote.valid_until < date.today():
        raise DomainError(409, "quotation_expired", "This quotation has expired")
    data = SalesOrderCreate(
        customer_id=quote.customer_id, customer_po_ref=quote.customer_po_ref, requested_delivery=quote.requested_delivery,
        lines=[LineIn(product_sku=l.product_sku, quantity=l.quantity, unit_price=l.list_unit_price, discount_percent=l.discount_percent)
               for l in quote.lines],
    )
    order, _created = await create_order(session, tenant_id=tenant_id, idempotency_key=f"quotation:{quote.id}",
                                         correlation_id=correlation_id, data=data)
    quote.status = "converted"
    quote.converted_order_id = order.id
    quote.decided_at = quote.decided_at or _now()
    enqueue(session, _event("quotation.converted", tenant_id, quote.id, correlation_id,
                            {"id": quote.id, "order_id": order.id, "converted_by": actor}))
    await session.flush()
    return order


# ---------- fulfilment and backorders ----------

async def record_fulfilment(session: AsyncSession, *, tenant_id: str, order_id: str, shipped: dict[int, int], actor: str,
                            correlation_id: str) -> SalesOrder:
    """Record the cumulative shipped quantity per order line. Quantities may not fall or exceed what was ordered."""
    order = (await session.execute(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id)
                                   .with_for_update())).scalar_one_or_none()
    if order is None:
        raise DomainError(404, "order_not_found", "Sales order not found")
    if order.status not in FULFILLABLE_STATUSES:
        raise DomainError(409, "invalid_transition", f"Fulfilment cannot be recorded for a {order.status} order")
    by_number = {line.line_no: line for line in order.lines}
    unknown = sorted(set(shipped) - by_number.keys())
    if unknown:
        raise DomainError(422, "unknown_line", f"Order has no line {unknown[0]}")
    for number, quantity in shipped.items():
        line = by_number[number]
        if quantity < line.shipped_quantity:
            raise DomainError(422, "shipped_decreased", f"Line {number} shipped quantity cannot fall below {line.shipped_quantity}")
        if quantity > line.quantity:
            raise DomainError(422, "over_shipment", f"Line {number} cannot ship more than the {line.quantity} ordered")
    for number, quantity in shipped.items():
        by_number[number].shipped_quantity = quantity
    if all(l.shipped_quantity == l.quantity for l in order.lines):
        order.status = "fulfilled"
    elif any(l.shipped_quantity > 0 for l in order.lines):
        order.status = "partially_fulfilled"
    order.updated_at = _now()
    enqueue(session, _event("sales_order.fulfilment_updated", tenant_id, order.id, correlation_id,
                            {"id": order.id, "status": order.status, "updated_by": actor,
                             "lines": [{"line_no": l.line_no, "quantity": l.quantity, "shipped_quantity": l.shipped_quantity} for l in order.lines]}))
    await session.flush()
    return order


async def backorders(session: AsyncSession, *, tenant_id: str) -> list[dict[str, Any]]:
    rows = (await session.execute(
        select(SalesOrder, SalesOrderLine).join(SalesOrderLine, SalesOrderLine.order_id == SalesOrder.id)
        .where(SalesOrder.tenant_id == tenant_id, SalesOrder.status.in_(FULFILLABLE_STATUSES), SalesOrderLine.shipped_quantity < SalesOrderLine.quantity)
        .order_by(SalesOrder.id, SalesOrderLine.line_no).limit(500)
    )).all()
    return [
        {"order_id": order.id, "customer_id": order.customer_id, "line_no": line.line_no, "product_sku": line.product_sku,
         "ordered_quantity": line.quantity, "shipped_quantity": line.shipped_quantity,
         "backordered_quantity": line.quantity - line.shipped_quantity, "backordered_value": money(line.unit_price * (line.quantity - line.shipped_quantity))}
        for order, line in rows
    ]


# ---------- invoices ----------

async def create_invoice(session: AsyncSession, *, tenant_id: str, order_id: str, amount: Decimal | None, actor: str,
                         correlation_id: str) -> Invoice:
    """Invoice the value shipped so far, less anything already invoiced. Created as pending approval."""
    order = (await session.execute(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id))).scalar_one_or_none()
    if order is None:
        raise DomainError(404, "order_not_found", "Sales order not found")
    if order.status not in BILLABLE_STATUSES:
        raise DomainError(409, "invalid_transition", f"A {order.status} order cannot be invoiced")
    shipped_value = sum((l.unit_price * l.shipped_quantity for l in order.lines), Decimal("0")).quantize(CENT, rounding=ROUND_HALF_EVEN)
    already = await session.scalar(select(func.coalesce(func.sum(Invoice.amount), 0)).where(
        Invoice.tenant_id == tenant_id, Invoice.order_id == order_id))
    available = shipped_value - Decimal(already or 0)
    if amount is None:
        amount = available
    if amount <= 0:
        raise DomainError(409, "nothing_to_invoice", "No shipped value is left to invoice on this order")
    if amount > available:
        raise DomainError(422, "over_invoicing", f"Only {money(available)} of shipped value is left to invoice")
    customer = await session.get(Customer, order.customer_id)
    today = _now().date()
    number = await next_number(session, "invoice_seq")
    invoice = Invoice(id=f"INV-{number}", tenant_id=tenant_id, order_id=order_id, customer_id=order.customer_id,
                      amount=amount.quantize(CENT), paid_amount=Decimal("0.00"), currency="USD", status="pending_approval",
                      issued_on=today, due_date=today + timedelta(days=customer.payment_terms_days), created_by=actor)
    session.add(invoice)
    await session.flush()
    enqueue(session, _event("invoice.created", tenant_id, invoice.id, correlation_id,
                            {"id": invoice.id, "order_id": order_id, "amount": money(invoice.amount), "created_by": actor}))
    await session.flush()
    return invoice


async def approve_invoice(session: AsyncSession, *, tenant_id: str, invoice_id: str, approver: str, correlation_id: str) -> Invoice:
    invoice = (await session.execute(select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id)
                                     .with_for_update())).scalar_one_or_none()
    if invoice is None:
        raise DomainError(404, "invoice_not_found", "Invoice not found")
    if invoice.status != "pending_approval":
        raise DomainError(409, "invalid_transition", f"Only pending invoices can be approved (status is {invoice.status})")
    if invoice.created_by == approver:
        raise DomainError(403, "segregation_of_duties", "The person who created an invoice cannot approve it")
    invoice.status = "open"
    invoice.approved_by = approver
    invoice.approved_at = _now()
    enqueue(session, _event("invoice.approved", tenant_id, invoice.id, correlation_id, {"id": invoice.id, "approved_by": approver}))
    await session.flush()
    return invoice


# ---------- customer financial history ----------

async def customer_financial_history(session: AsyncSession, *, tenant_id: str, customer_id: str) -> dict[str, Any]:
    customer = await session.get(Customer, customer_id)
    if customer is None or customer.tenant_id != tenant_id:
        raise DomainError(404, "customer_not_found", "Customer not found")
    invoices = list((await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.customer_id == customer_id)
                                           .order_by(Invoice.issued_on.desc(), Invoice.id.desc()))).scalars())
    open_invoices = [i for i in invoices if i.status in ("open", "partially_paid")]
    invoiced = sum((i.amount for i in invoices if i.status != "pending_approval"), Decimal("0"))
    balances = Decimal("0")
    for invoice in open_invoices:
        balances += await invoice_balance(session, tenant_id, invoice)
    credited = await session.scalar(select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
        CreditNote.tenant_id == tenant_id, CreditNote.customer_id == customer_id))
    refunded = await session.scalar(select(func.coalesce(func.sum(RefundRequest.amount), 0)).where(
        RefundRequest.tenant_id == tenant_id, RefundRequest.customer_id == customer_id, RefundRequest.status == "paid"))
    paid = await session.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).join(
        Invoice, Invoice.id == Payment.invoice_id).where(Invoice.tenant_id == tenant_id, Invoice.customer_id == customer_id))
    orders = await session.scalar(select(func.count()).select_from(SalesOrder).where(
        SalesOrder.tenant_id == tenant_id, SalesOrder.customer_id == customer_id, SalesOrder.status != "cancelled"))
    return {
        "customer_id": customer_id, "customer_name": customer.name, "credit_limit": money(customer.credit_limit),
        "orders": int(orders or 0), "invoiced": money(invoiced), "cash_received": money(Decimal(paid or 0)),
        "credit_notes": money(Decimal(credited or 0)), "refunds_paid": money(Decimal(refunded or 0)),
        "open_balance": money(balances), "invoices": [
            {"id": i.id, "status": i.status, "amount": money(i.amount), "paid_amount": money(i.paid_amount),
             "issued_on": i.issued_on, "due_date": i.due_date}
            for i in invoices[:50]
        ],
    }
