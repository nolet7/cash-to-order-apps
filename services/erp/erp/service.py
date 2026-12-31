"""Sales and finance business rules. Callers own the transaction and commit it.

Every query filters by tenant_id. Money is Decimal end to end; serialization to strings happens in
the API layer. Sort columns come from whitelists in schemas.py, never from raw request text.
"""
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from erp.commerce_models import PriceAgreement
from erp.models import Customer, Invoice, Product, SalesOrder, SalesOrderLine
from erp.schemas import SalesOrderCreate

CENT = Decimal("0.01")
PRICE_PLACES = Decimal("0.0001")
OPEN_STATUSES = ("draft", "confirmed", "processing", "partially_fulfilled")
BILLABLE_STATUSES = ("confirmed", "processing", "partially_fulfilled", "fulfilled")
# Largest discount a customer tier may receive without a separate authority. Anything above is refused.
DISCOUNT_LIMIT_BY_TIER = {"strategic": Decimal("20.00"), "priority": Decimal("10.00")}
DEFAULT_DISCOUNT_LIMIT = Decimal("5.00")
SEQUENCES = {
    "sales_order_seq": "ORD", "invoice_seq": "INV", "credit_note_seq": "CN", "payment_seq": "PAY", "refund_seq": "RFD",
    "supplier_seq": "SUP", "requisition_seq": "REQ", "purchase_order_seq": "PO", "goods_receipt_seq": "GR",
    "supplier_invoice_seq": "SINV", "quotation_seq": "QUO",
}


class DomainError(Exception):
    """A business rule refused the request. ``status`` is the HTTP status the API returns."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


async def price_line(session: AsyncSession, *, tenant_id: str, customer: Customer, product: Product, quantity: int,
                     requested_price: Decimal | None, discount_percent: Decimal | None, today: date) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (list unit price, net unit price, discount percent, line total).

    The base price is the requested price if one is given, else the customer's current price agreement, else the list
    price. The discount is capped by the customer tier. The net unit price is stored, so line total = quantity x net.
    """
    agreement = (
        await session.execute(
            select(PriceAgreement).where(
                PriceAgreement.tenant_id == tenant_id, PriceAgreement.customer_id == customer.id,
                PriceAgreement.product_sku == product.sku, PriceAgreement.valid_from <= today,
                or_(PriceAgreement.valid_until.is_(None), PriceAgreement.valid_until >= today),
            ).order_by(PriceAgreement.valid_from.desc()).limit(1)
        )
    ).scalar_one_or_none()
    list_unit = (agreement.unit_price if agreement else product.list_price).quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN)
    base = requested_price.quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN) if requested_price is not None else list_unit
    discount = (discount_percent if discount_percent is not None else Decimal("0")).quantize(Decimal("0.01"))
    limit = DISCOUNT_LIMIT_BY_TIER.get(customer.tier, DEFAULT_DISCOUNT_LIMIT)
    if discount < 0 or discount > limit:
        raise DomainError(422, "discount_exceeds_authority", f"A {discount}% discount is above the {limit}% allowed for this customer tier")
    net_unit = (base * (Decimal("100") - discount) / Decimal("100")).quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN)
    line_total = (Decimal(quantity) * net_unit).quantize(CENT, rounding=ROUND_HALF_EVEN)
    return list_unit, net_unit, discount, line_total


def money(value: Decimal | None) -> str:
    return str((value or Decimal("0")).quantize(CENT, rounding=ROUND_HALF_EVEN))


async def next_number(session: AsyncSession, sequence: str) -> int:
    if sequence not in SEQUENCES:
        raise ValueError("unknown sequence")
    return (await session.execute(text(f"SELECT nextval('{sequence}')"))).scalar_one()


def _order_event(order: SalesOrder, event_type: str, correlation_id: str, extra: dict[str, Any] | None = None) -> EventEnvelope:
    payload = {
        "id": order.id,
        "tenant_id": order.tenant_id,
        "customer_id": order.customer_id,
        "status": order.status,
        "total_amount": money(order.total_amount),
        "currency": order.currency,
        "lines": [
            {"line_no": line.line_no, "product_sku": line.product_sku, "quantity": line.quantity,
             "unit_price": str(line.unit_price), "line_total": money(line.line_total)}
            for line in order.lines
        ],
        **(extra or {}),
    }
    return EventEnvelope(
        event_type=event_type,
        correlation_id=correlation_id,
        idempotency_key=f"{event_type}:{order.id}:{order.status}",
        occurred_at=datetime.now(timezone.utc),
        source="erp",
        tenant_id=order.tenant_id,
        payload=payload,
    )


async def _customer(session: AsyncSession, tenant_id: str, customer_id: str) -> Customer:
    customer = (
        await session.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if customer is None:
        raise DomainError(404, "customer_not_found", "Customer not found")
    return customer


async def open_exposure(session: AsyncSession, tenant_id: str, customer_id: str) -> Decimal:
    """Order value not yet closed plus unpaid invoice balances for one customer."""
    open_orders = await session.scalar(
        select(func.coalesce(func.sum(SalesOrder.total_amount), 0)).where(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.customer_id == customer_id,
            SalesOrder.status.in_(OPEN_STATUSES),
        )
    )
    unpaid = await session.scalar(
        select(func.coalesce(func.sum(Invoice.amount - Invoice.paid_amount), 0)).where(
            Invoice.tenant_id == tenant_id, Invoice.customer_id == customer_id, Invoice.status != "paid"
        )
    )
    return Decimal(open_orders) + Decimal(unpaid)


async def create_order(
    session: AsyncSession,
    *,
    tenant_id: str,
    idempotency_key: str,
    correlation_id: str,
    data: SalesOrderCreate,
) -> tuple[SalesOrder, bool]:
    """Create a draft order with lines, checking credit and product validity.

    A repeated idempotency key returns the original order and writes nothing new.
    """
    existing = (
        await session.execute(
            select(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    customer = await _customer(session, tenant_id, data.customer_id)
    skus = {line.product_sku for line in data.lines}
    products = {
        product.sku: product
        for product in (
            await session.execute(select(Product).where(Product.sku.in_(skus), Product.tenant_id == tenant_id))
        ).scalars()
    }
    missing = sorted(skus - products.keys())
    if missing:
        raise DomainError(422, "unknown_product", f"Unknown product: {missing[0]}")

    lines = []
    today = datetime.now(timezone.utc).date()
    for number, line in enumerate(data.lines, start=1):
        product = products[line.product_sku]
        list_unit, unit_price, discount, line_total = await price_line(
            session, tenant_id=tenant_id, customer=customer, product=product, quantity=line.quantity,
            requested_price=line.unit_price, discount_percent=line.discount_percent, today=today,
        )
        lines.append(
            SalesOrderLine(
                line_no=number, product_sku=product.sku, uom=product.uom, quantity=line.quantity,
                unit_price=unit_price, line_total=line_total, list_unit_price=list_unit,
                discount_percent=discount, shipped_quantity=0,
            )
        )
    total = sum((line.line_total for line in lines), Decimal("0")).quantize(CENT)

    exposure = await open_exposure(session, tenant_id, customer.id)
    if exposure + total > customer.credit_limit:
        raise DomainError(409, "credit_limit_exceeded", "Order would exceed the customer's credit limit")

    number = await next_number(session, "sales_order_seq")
    now = datetime.now(timezone.utc)
    order = SalesOrder(
        id=f"ORD-{number}",
        tenant_id=tenant_id,
        idempotency_key=idempotency_key,
        customer_id=customer.id,
        customer_po_ref=data.customer_po_ref,
        status="draft",
        currency="USD",
        requested_delivery=data.requested_delivery,
        subtotal_amount=total,
        total_amount=total,
        created_at=now,
        updated_at=now,
        lines=lines,
    )
    try:
        async with session.begin_nested():
            session.add(order)
            await session.flush()
            enqueue(session, _order_event(order, "sales_order.created", correlation_id))
            await session.flush()
    except IntegrityError:
        winner = (
            await session.execute(
                select(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.idempotency_key == idempotency_key)
            )
        ).scalar_one_or_none()
        if winner is None:
            raise
        return winner, False
    return order, True


async def get_order(session: AsyncSession, *, tenant_id: str, order_id: str) -> SalesOrder | None:
    """Tenant-scoped lookup. Another tenant's order looks exactly like a missing one."""
    return (
        await session.execute(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id))
    ).scalar_one_or_none()


async def approve_order(session: AsyncSession, *, tenant_id: str, order_id: str, approver: str, correlation_id: str) -> SalesOrder:
    order = await get_order(session, tenant_id=tenant_id, order_id=order_id)
    if order is None:
        raise DomainError(404, "order_not_found", "Sales order not found")
    if order.status != "draft":
        raise DomainError(409, "invalid_transition", f"Only draft orders can be approved (status is {order.status})")
    now = datetime.now(timezone.utc)
    order.status = "confirmed"
    order.approved_at = now
    order.approved_by = approver
    order.updated_at = now
    enqueue(session, _order_event(order, "sales_order.confirmed", correlation_id, {"approved_by": approver}))
    await session.flush()
    return order


async def cancel_order(session: AsyncSession, *, tenant_id: str, order_id: str, reason: str, correlation_id: str) -> SalesOrder:
    order = await get_order(session, tenant_id=tenant_id, order_id=order_id)
    if order is None:
        raise DomainError(404, "order_not_found", "Sales order not found")
    if order.status not in ("draft", "confirmed"):
        raise DomainError(409, "invalid_transition", f"Order cannot be cancelled from status {order.status}")
    now = datetime.now(timezone.utc)
    order.status = "cancelled"
    order.cancelled_at = now
    order.cancel_reason = reason
    order.updated_at = now
    enqueue(session, _order_event(order, "sales_order.cancelled", correlation_id, {"reason": reason}))
    await session.flush()
    return order


def _page_clause(page: int, page_size: int) -> tuple[int, int]:
    return (page - 1) * page_size, page_size


async def list_orders(
    session: AsyncSession,
    *,
    tenant_id: str,
    status: str | None,
    customer_id: str | None,
    search: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> tuple[list[tuple[SalesOrder, str]], int]:
    conditions = [SalesOrder.tenant_id == tenant_id]
    if status:
        conditions.append(SalesOrder.status == status)
    if customer_id:
        conditions.append(SalesOrder.customer_id == customer_id)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                SalesOrder.id.ilike(pattern),
                SalesOrder.customer_po_ref.ilike(pattern),
                SalesOrder.customer_id.ilike(pattern),
                Customer.name.ilike(pattern),
            )
        )
    sort_columns = {
        "id": SalesOrder.id,
        "created_at": SalesOrder.created_at,
        "total_amount": SalesOrder.total_amount,
        "status": SalesOrder.status,
        "requested_delivery": SalesOrder.requested_delivery,
        "customer_id": SalesOrder.customer_id,
    }
    order_by = sort_columns[sort].desc() if direction == "desc" else sort_columns[sort].asc()
    base = select(SalesOrder, Customer.name).join(Customer, Customer.id == SalesOrder.customer_id).where(and_(*conditions))
    total = await session.scalar(
        select(func.count()).select_from(SalesOrder).join(Customer, Customer.id == SalesOrder.customer_id).where(and_(*conditions))
    )
    offset, limit = _page_clause(page, page_size)
    rows = (await session.execute(base.order_by(order_by, SalesOrder.id).offset(offset).limit(limit))).all()
    return [(order, name) for order, name in rows], int(total or 0)


async def customer_name_for(session: AsyncSession, tenant_id: str, customer_id: str) -> str:
    return (
        await session.execute(select(Customer.name).where(Customer.id == customer_id, Customer.tenant_id == tenant_id))
    ).scalar_one()


async def product_descriptions(session: AsyncSession, tenant_id: str, skus: set[str]) -> dict[str, str]:
    if not skus:
        return {}
    rows = await session.execute(
        select(Product.sku, Product.description).where(Product.sku.in_(skus), Product.tenant_id == tenant_id)
    )
    return dict(rows.all())


async def list_customers(session: AsyncSession, *, tenant_id: str, search: str | None, sort: str, direction: str, page: int, page_size: int):
    conditions = [Customer.tenant_id == tenant_id]
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(or_(Customer.id.ilike(pattern), Customer.name.ilike(pattern), Customer.region.ilike(pattern)))
    columns = {"id": Customer.id, "name": Customer.name, "region": Customer.region, "credit_limit": Customer.credit_limit}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Customer).where(and_(*conditions)))
    offset, limit = _page_clause(page, page_size)
    rows = (await session.execute(select(Customer).where(and_(*conditions)).order_by(order_by, Customer.id).offset(offset).limit(limit))).scalars().all()
    return rows, int(total or 0)


async def get_customer(session: AsyncSession, *, tenant_id: str, customer_id: str) -> Customer | None:
    return (
        await session.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == tenant_id))
    ).scalar_one_or_none()


async def list_products(session: AsyncSession, *, tenant_id: str, search: str | None, sort: str, direction: str, page: int, page_size: int):
    conditions = [Product.tenant_id == tenant_id]
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(or_(Product.sku.ilike(pattern), Product.description.ilike(pattern), Product.category.ilike(pattern)))
    columns = {"sku": Product.sku, "description": Product.description, "list_price": Product.list_price, "category": Product.category}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Product).where(and_(*conditions)))
    offset, limit = _page_clause(page, page_size)
    rows = (await session.execute(select(Product).where(and_(*conditions)).order_by(order_by, Product.sku).offset(offset).limit(limit))).scalars().all()
    return rows, int(total or 0)


async def list_invoices(session: AsyncSession, *, tenant_id: str, status: str | None, order_id: str | None, sort: str, direction: str, page: int, page_size: int):
    conditions = [Invoice.tenant_id == tenant_id]
    if status:
        conditions.append(Invoice.status == status)
    if order_id:
        conditions.append(Invoice.order_id == order_id)
    columns = {"id": Invoice.id, "amount": Invoice.amount, "status": Invoice.status, "due_date": Invoice.due_date, "issued_on": Invoice.issued_on}
    order_by = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    total = await session.scalar(select(func.count()).select_from(Invoice).where(and_(*conditions)))
    offset, limit = _page_clause(page, page_size)
    rows = (await session.execute(select(Invoice).where(and_(*conditions)).order_by(order_by, Invoice.id).offset(offset).limit(limit))).scalars().all()
    return rows, int(total or 0)


async def invoices_for_order(session: AsyncSession, *, tenant_id: str, order_id: str) -> list[Invoice]:
    return list(
        (await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.order_id == order_id).order_by(Invoice.id))).scalars()
    )


async def dashboard(session: AsyncSession, *, tenant_id: str, as_of: date) -> dict[str, Any]:
    """Aggregates computed in SQL with Decimal arithmetic. Every query is tenant-scoped."""
    billable_total = await session.scalar(
        select(func.coalesce(func.sum(SalesOrder.total_amount), 0)).where(
            SalesOrder.tenant_id == tenant_id, SalesOrder.status.in_(BILLABLE_STATUSES)
        )
    )
    status_rows = (
        await session.execute(
            select(SalesOrder.status, func.count()).where(SalesOrder.tenant_id == tenant_id).group_by(SalesOrder.status)
        )
    ).all()
    by_status = {status: int(count) for status, count in status_rows}
    open_orders = sum(by_status.get(status, 0) for status in OPEN_STATUSES)
    fulfilled = by_status.get("fulfilled", 0)
    billable_count = sum(by_status.get(status, 0) for status in BILLABLE_STATUSES)
    fulfilment = (Decimal(fulfilled) * 100 / Decimal(billable_count)).quantize(Decimal("0.1")) if billable_count else Decimal("0.0")

    outstanding_expr = Invoice.amount - Invoice.paid_amount
    outstanding = await session.scalar(
        select(func.coalesce(func.sum(outstanding_expr), 0)).where(Invoice.tenant_id == tenant_id, Invoice.status != "paid")
    )
    overdue = await session.scalar(
        select(func.coalesce(func.sum(outstanding_expr), 0)).where(
            Invoice.tenant_id == tenant_id, Invoice.status != "paid", Invoice.due_date < as_of
        )
    )
    cycle = (
        await session.execute(
            text(
                "SELECT AVG(i.issued_on - CAST(o.created_at AS date)) FROM invoices i "
                "JOIN sales_orders o ON o.id = i.order_id WHERE i.tenant_id = :tenant"
            ),
            {"tenant": tenant_id},
        )
    ).scalar()

    not_cancelled = SalesOrder.status != "cancelled"
    by_customer = (
        await session.execute(
            select(Customer.id, Customer.name, func.sum(SalesOrder.total_amount))
            .join(SalesOrder, SalesOrder.customer_id == Customer.id)
            .where(SalesOrder.tenant_id == tenant_id, not_cancelled)
            .group_by(Customer.id, Customer.name)
            .order_by(func.sum(SalesOrder.total_amount).desc())
            .limit(10)
        )
    ).all()
    by_product = (
        await session.execute(
            select(Product.sku, Product.description, func.sum(SalesOrderLine.line_total))
            .join(SalesOrderLine, SalesOrderLine.product_sku == Product.sku)
            .join(SalesOrder, SalesOrder.id == SalesOrderLine.order_id)
            .where(SalesOrder.tenant_id == tenant_id, not_cancelled)
            .group_by(Product.sku, Product.description)
            .order_by(func.sum(SalesOrderLine.line_total).desc())
            .limit(10)
        )
    ).all()
    return {
        "as_of": as_of,
        "total_sales": money(Decimal(billable_total)),
        "open_orders": open_orders,
        "order_fulfilment_rate_percent": str(fulfilment),
        "outstanding_invoices": money(Decimal(outstanding)),
        "overdue_receivables": money(Decimal(overdue)),
        "order_to_cash_cycle_days": None if cycle is None else str(Decimal(cycle).quantize(Decimal("0.1"))),
        "orders_by_status": by_status,
        "revenue_by_customer": [{"key": key, "label": label, "revenue": money(Decimal(total))} for key, label, total in by_customer],
        "revenue_by_product": [{"key": key, "label": label, "revenue": money(Decimal(total))} for key, label, total in by_product],
    }
