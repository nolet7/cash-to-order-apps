"""Idempotent seed of trading partners and EDI history.

The golden transactions keep the legacy identifiers (EDI-850-1001 for purchase order PO-55331, and EDI-856-1002 for
shipment SHP-45001), with their control numbers. Every seeded interchange is real X12 built by the same code the
service uses, so the seed is also a working sample for the upload screen and the tests. Nothing is fetched from other
applications: the seed reads the shared universe file only.
"""
from datetime import date, datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common import universe
from c2o_common.persistence import insert_rows
from edi import documents, x12
from edi.models import EdiTransaction, TradingPartner
from edi.service import FUNCTIONAL, SENDER

PARTNERS = (
    ("PTR-GULF", "Gulf Coast Foods (Fictional)", "GCFOODS", "CUST-2005"),
    ("PTR-EXAMPLE", "Example Market Group (Fictional)", "EXMARKET", "CUST-2006"),
)
SEED_NOON = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


async def _sequence(session: AsyncSession, name: str) -> int:
    return (await session.execute(text(f"SELECT nextval('{name}')"))).scalar_one()


async def seed_edi(session: AsyncSession, tenant_id: str, profile: str = "light") -> dict[str, int]:
    existing = (await session.execute(select(TradingPartner.id).where(TradingPartner.tenant_id == tenant_id))).scalars().all()
    if existing:
        return {"partners": 0, "transactions": 0}
    for partner_id, name, sender, customer in PARTNERS:
        session.add(TradingPartner(id=partner_id, tenant_id=tenant_id, name=name, sender_id=sender, customer_id=customer, active=True))
    await session.flush()

    po_control = "000001001"
    po_when = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    po_lines = [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 500, "uom": "EA", "unit_price": "30.00"}]
    po_segments = documents.build_850("PO-55331", date(2026, 12, 20), date(2026, 12, 29), "GULF COAST FOODS", "GCFOODS", po_lines, po_control)
    po_raw = x12.build("GCFOODS", SENDER, po_control, po_when, [(FUNCTIONAL["850"], po_control, [po_segments])])
    session.add(EdiTransaction(
        tenant_id=tenant_id, public_id="EDI-850-1001", direction="inbound", doc_type="850", partner_id="PTR-GULF",
        control_number=po_control, status="validated", order_id="PO-55331",
        summary={"po_number": "PO-55331", "po_date": "2026-12-20", "requested_delivery": "2026-12-29", "buyer_id": "GCFOODS",
                 "lines": po_lines, "group_functional": "PO", "group_control": po_control},
        raw=po_raw, created_at=po_when, updated_at=po_when,
    ))

    ship_control = "000001002"
    ship_when = datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)
    ship_segments = documents.build_856("SHP-45001", "DF-90001", ship_when, ship_control)
    ship_raw = x12.build(SENDER, "GCFOODS", ship_control, ship_when, [(FUNCTIONAL["856"], ship_control, [ship_segments])])
    session.add(EdiTransaction(
        tenant_id=tenant_id, public_id="EDI-856-1002", direction="outbound", doc_type="856", partner_id="PTR-GULF",
        control_number=ship_control, status="sent", order_id="PO-55331",
        summary={"shipment_id": "SHP-45001", "tracking_number": "DF-90001", "po_number": "PO-55331"},
        raw=ship_raw, created_at=ship_when, updated_at=ship_when,
    ))
    await session.flush()

    generated = [o for o in universe.generated_orders(universe.all_customers())
                 if o.customer_id in ("CUST-2005", "CUST-2006") and o.status in ("confirmed", "processing", "fulfilled")][:6]
    for order in generated:
        partner_id, sender = ("PTR-GULF", "GCFOODS") if order.customer_id == "CUST-2005" else ("PTR-EXAMPLE", "EXMARKET")
        control = f"{await _sequence(session, 'edi_control_seq'):09d}"
        public_id = f"EDI-855-{await _sequence(session, 'edi_public_seq')}"
        when = datetime.combine(order.created_on, datetime.min.time(), tzinfo=timezone.utc)
        lines = [{"line_no": n, "sku": line.product_sku, "quantity": line.quantity, "uom": "EA", "unit_price": str(line.unit_price)}
                 for n, line in enumerate(order.lines, start=1)]
        po_number = order.customer_po_ref or order.id
        segments = documents.build_855(po_number, sender, when, lines, control)
        raw = x12.build(SENDER, sender, control, when, [(FUNCTIONAL["855"], control, [segments])])
        session.add(EdiTransaction(
            tenant_id=tenant_id, public_id=public_id, direction="outbound", doc_type="855", partner_id=partner_id, control_number=control,
            status="sent", order_id=po_number, summary={"po_number": po_number, "order_status": order.status, "lines": len(lines)},
            raw=raw, created_at=when, updated_at=when,
        ))
    await session.flush()
    full_count = 0
    if profile == "full":
        from c2o_common import profile as full_profile

        customers = universe.all_customers(extra=universe.FULL_CUSTOMER_EXTRA)
        products = universe.all_products(full=True)
        generated_full = universe.generated_orders(customers, count=universe.FULL_ORDER_COUNT, products_list=products,
                                                   min_billable=4000 - len(universe.GOLDEN_INVOICES))
        order_ids = [o.id for o in universe.GOLDEN_ORDERS] + [o.id for o in generated_full]
        invoice_ids = [i.id for i in universe.GOLDEN_INVOICES] + [i.id for i in universe.generated_invoices(generated_full, customers)]
        rows = full_profile.edi_transactions(order_ids, invoice_ids, [p[0] for p in PARTNERS],
                                             count=10000 - (2 + len(generated)))
        await insert_rows(session, EdiTransaction, [dict(tenant_id=tenant_id, **row) for row in rows], on_conflict_index=["public_id"])
        full_count = len(rows)
    return {"partners": len(PARTNERS), "transactions": 2 + len(generated) + full_count}
