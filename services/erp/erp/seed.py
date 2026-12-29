"""Idempotent seeding of the shared synthetic universe for one tenant (light profile).

Golden records are inserted first with their fixed identifiers; generated records follow in
non-overlapping ranges. Re-running the seed inserts nothing new.
"""
from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common import universe
from erp.models import Customer, Invoice, Product, SalesOrder, SalesOrderLine

CENT = Decimal("0.01")


async def seed_universe(session: AsyncSession, tenant_id: str) -> dict[str, int]:
    customers = universe.all_customers()
    products = universe.all_products()
    generated = universe.generated_orders(customers)
    orders = universe.GOLDEN_ORDERS + generated
    invoices = universe.GOLDEN_INVOICES + universe.generated_invoices(generated, customers)

    await session.execute(
        insert(Customer)
        .values([dict(tenant_id=tenant_id, id=c.id, name=c.name, segment=c.segment, tier=c.tier, region=c.region,
                      credit_limit=c.credit_limit, payment_terms_days=c.payment_terms_days) for c in customers])
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await session.execute(
        insert(Product)
        .values([dict(tenant_id=tenant_id, sku=p.sku, description=p.description, uom=p.uom, list_price=p.list_price,
                      category=p.category) for p in products])
        .on_conflict_do_nothing(index_elements=["sku"])
    )

    order_rows, line_rows = [], []
    for order in orders:
        lines = []
        for number, line in enumerate(order.lines, start=1):
            line_total = (Decimal(line.quantity) * line.unit_price).quantize(CENT)
            product = next(p for p in products if p.sku == line.product_sku)
            lines.append(dict(order_id=order.id, line_no=number, product_sku=line.product_sku, uom=product.uom,
                              quantity=line.quantity, unit_price=line.unit_price, line_total=line_total))
        total = sum((row["line_total"] for row in lines), Decimal("0")).quantize(CENT)
        created = datetime.combine(order.created_on, time(9, 0), tzinfo=timezone.utc)
        order_rows.append(dict(id=order.id, tenant_id=tenant_id, idempotency_key=None, customer_id=order.customer_id,
                               customer_po_ref=order.customer_po_ref, status=order.status, currency="USD",
                               requested_delivery=order.requested_delivery, subtotal_amount=total, total_amount=total,
                               created_at=created, updated_at=created))
        line_rows.extend(lines)

    await session.execute(insert(SalesOrder).values(order_rows).on_conflict_do_nothing(index_elements=["id"]))
    await session.execute(
        insert(SalesOrderLine).values(line_rows).on_conflict_do_nothing(index_elements=["order_id", "line_no"])
    )

    invoice_rows = [
        dict(id=i.id, tenant_id=tenant_id, order_id=i.order_id, customer_id=i.customer_id, amount=i.amount,
             paid_amount=i.paid_amount, currency="USD", status=i.status, issued_on=i.issued_on, due_date=i.due_date)
        for i in invoices
    ]
    await session.execute(insert(Invoice).values(invoice_rows).on_conflict_do_nothing(index_elements=["id"]))

    # Keep sequences ahead of every seeded number so new documents never collide with seed data.
    next_invoice = universe.GENERATED_INVOICE_START + len(universe.generated_invoices(generated, customers))
    await session.execute(text(f"SELECT setval('invoice_seq', GREATEST(nextval('invoice_seq') - 1, {next_invoice - 1}))"))
    return {"customers": len(customers), "products": len(products), "orders": len(orders),
            "order_lines": len(line_rows), "invoices": len(invoice_rows)}
