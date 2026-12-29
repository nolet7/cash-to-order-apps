"""Idempotent seed of customers, contacts, cases, interactions and compensation requests (light profile).

Golden records keep the legacy identifiers and values: CUST-2005 and CUST-2006 with their contact
addresses, and CASE-7001 open, high priority, on order ORD-10245. Generated cases follow the shared
universe's billable orders. Case and compensation IDs are explicit, so the seed is deterministic.
"""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import random

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common import universe
from c2o_common.persistence import insert_rows
from crm.models import Case, CaseEvent, CompensationRequest, Contact, Customer, Interaction

GOLDEN_CONTACTS = {"CUST-2005": "operations@example.invalid", "CUST-2006": "support@example.invalid"}
ACCOUNT_MANAGERS = ("mia.manager", "Mia Manager", "Olu Accounts", "Dana Accounts")
CASE_SUBJECTS = (
    ("Late delivery follow-up", "delivery"), ("Short shipment on line item", "fulfilment"),
    ("Damaged bags on arrival", "damage"), ("Invoice amount query", "billing"),
    ("Change of delivery address", "logistics"), ("Quality question on refined sugar", "quality"),
)
SLA_HOURS = {"high": 4, "medium": 24, "low": 72}
PRIORITIES = ("low", "medium", "high")


async def seed_service_universe(session: AsyncSession, tenant_id: str, profile: str = "light") -> dict[str, int]:
    rng = random.Random(universe.SEED + 4)
    customers = universe.all_customers(extra=universe.FULL_CUSTOMER_EXTRA) if profile == "full" else universe.all_customers()
    as_of = datetime.combine(universe.AS_OF, time(12, 0), tzinfo=timezone.utc)
    billable = [o for o in universe.generated_orders(customers) if o.status in ("confirmed", "processing", "fulfilled")]

    customer_rows = []
    for index, c in enumerate(customers):
        email = GOLDEN_CONTACTS.get(c.id, f"ops@{c.id.lower()}.example.com")
        customer_rows.append(dict(id=c.id, tenant_id=tenant_id, name=c.name, segment=c.segment, tier=c.tier, region=c.region,
                                  contact_email=email, account_manager=ACCOUNT_MANAGERS[index % len(ACCOUNT_MANAGERS)]))
    await session.execute(insert(Customer).values(customer_rows).on_conflict_do_nothing(index_elements=["id"]))

    contact_rows = []
    for c in customers:
        for n, role in enumerate(("Purchasing", "Receiving"), start=1):
            contact_rows.append(dict(id=f"CON-{c.id[5:]}-{n}", tenant_id=tenant_id, customer_id=c.id,
                                     name=f"{role} contact {n}", email=f"{role.lower()}{n}@{c.id.lower()}.example.com",
                                     phone=f"555-01{n}{c.id[-2:]}", role=role))
    await session.execute(insert(Contact).values(contact_rows).on_conflict_do_nothing(index_elements=["id"]))

    case_rows, event_rows = [], []

    def case_row(cid, customer_id, order_id, subject, priority, status, opened, resolved=None, resolution=None,
                 satisfaction=None, assigned=None, escalated=False):
        return dict(id=cid, tenant_id=tenant_id, customer_id=customer_id, order_id=order_id, subject=subject,
                    priority=priority, status=status, escalated=escalated, assigned_to=assigned, opened_at=opened,
                    sla_due_at=opened + timedelta(hours=SLA_HOURS[priority]), resolved_at=resolved,
                    resolution=resolution, satisfaction=satisfaction, satisfaction_comment=None, created_by="seed")

    def case_event(cid, etype, when, detail=None, actor="seed"):
        return dict(tenant_id=tenant_id, case_id=cid, event_type=etype, detail=detail, actor=actor,
                    correlation_id="seed-crm", created_at=when)

    golden_opened = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    case_rows.append(case_row("CASE-7001", "CUST-2005", "ORD-10245", "Delivery exception follow-up", "high", "open",
                              golden_opened, assigned="chris.service"))
    event_rows += [case_event("CASE-7001", "case_created", golden_opened, "Opened from the delivery exception"),
                   case_event("CASE-7001", "assigned", golden_opened + timedelta(hours=1), "chris.service")]

    number = 7002
    compensation_rows = []
    for order in billable:
        if number > 7041:
            break
        cid = f"CASE-{number}"
        needs_compensation = number in (7002, 7003)  # two open cases carry the seeded requests
        number += 1
        subject, _ = CASE_SUBJECTS[rng.randrange(len(CASE_SUBJECTS))]
        priority = PRIORITIES[rng.randrange(3)]
        opened = datetime.combine(order.created_on, time(15, 0), tzinfo=timezone.utc) + timedelta(days=rng.randint(1, 5))
        if opened > as_of:
            opened = as_of - timedelta(hours=2)
        resolved_flag = (as_of - opened).days > 3 and rng.random() < 0.7 and not needs_compensation
        if resolved_flag:
            resolved_at = opened + timedelta(hours=rng.randint(2, 72))
            score = rng.randint(2, 5)
            case_rows.append(case_row(cid, order.customer_id, order.id, subject, priority, "resolved", opened,
                                      resolved=resolved_at, resolution="Resolved with the customer", satisfaction=score,
                                      assigned="chris.service"))
            event_rows += [case_event(cid, "case_created", opened), case_event(cid, "resolved", resolved_at, "Resolved with the customer")]
        else:
            case_rows.append(case_row(cid, order.customer_id, order.id, subject, priority, "open", opened))
            event_rows.append(case_event(cid, "case_created", opened))
        if needs_compensation:
            comp_status = "requested" if cid == "CASE-7002" else "rejected"
            compensation_rows.append(dict(id=f"COMP-900{1 if cid == 'CASE-7002' else 2}", tenant_id=tenant_id, case_id=cid,
                                          customer_id=order.customer_id, order_id=order.id, amount=Decimal("250.00"),
                                          reason="Late delivery beyond the committed window", policy_reference="POL-DELIVERY-003",
                                          status=comp_status, requested_by="chris.service",
                                          decided_by="mia.manager" if comp_status == "rejected" else None,
                                          decided_at=opened + timedelta(days=1) if comp_status == "rejected" else None,
                                          decision_note="Outside the contract window" if comp_status == "rejected" else None,
                                          idempotency_key=f"seed-{cid}"))
    await session.execute(insert(Case).values(case_rows).on_conflict_do_nothing(index_elements=["id"]))
    existing = await session.scalar(text("SELECT COUNT(*) FROM case_events WHERE tenant_id = :t"), {"t": tenant_id})
    if not existing:
        await session.execute(insert(CaseEvent).values(event_rows))
    if compensation_rows:
        await session.execute(insert(CompensationRequest).values(compensation_rows).on_conflict_do_nothing(index_elements=["id"]))

    interaction_rows = [dict(tenant_id=tenant_id, customer_id="CUST-2005", channel="phone",
                             summary="Customer asked about the delayed delivery on ORD-10245", actor="chris.service",
                             created_at=datetime(2026, 12, 27, 11, 0, tzinfo=timezone.utc))]
    interaction_rows += [dict(tenant_id=tenant_id, customer_id=c.id, channel="email",
                              summary="Quarterly account review scheduled", actor=ACCOUNT_MANAGERS[0],
                              created_at=as_of - timedelta(days=20)) for c in customers[2:6]]
    existing_i = await session.scalar(text("SELECT COUNT(*) FROM interactions WHERE tenant_id = :t"), {"t": tenant_id})
    if not existing_i:
        await session.execute(insert(Interaction).values(interaction_rows))

    if profile == "full":
        from c2o_common import profile as full_profile

        full_orders = universe.GOLDEN_ORDERS + universe.generated_orders(
            customers, count=universe.FULL_ORDER_COUNT, products_list=universe.all_products(full=True),
            min_billable=4000 - len(universe.GOLDEN_INVOICES))
        orders_by_customer: dict[str, list[str]] = {}
        for order in full_orders:
            orders_by_customer.setdefault(order.customer_id, []).append(order.id)
        full_contacts = full_profile.contacts([c.id for c in customers])
        await insert_rows(session, Contact, [dict(tenant_id=tenant_id, **row) for row in full_contacts], on_conflict_index=["id"])
        full_cases = full_profile.cases([c.id for c in customers], orders_by_customer)
        await insert_rows(session, Case, [dict(tenant_id=tenant_id, **row) for row in full_cases], on_conflict_index=["id"])
        full_events = [dict(tenant_id=tenant_id, case_id=row["id"], event_type="opened", detail=row["subject"], actor="seed",
                            correlation_id="seed-cases", created_at=row["opened_at"]) for row in full_cases]
        await insert_rows(session, CaseEvent, full_events)

    await session.execute(text("SELECT setval('case_seq', GREATEST(nextval('case_seq') - 1, 7100))"))
    return {"customers": len(customer_rows), "contacts": len(contact_rows), "cases": len(case_rows),
            "case_events": len(event_rows), "compensation_requests": len(compensation_rows),
            "interactions": len(interaction_rows)}
