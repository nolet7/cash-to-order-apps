"""Idempotent seed of the controlled document library.

The three golden documents keep the legacy identifiers, titles, versions, roles and wording, so the portal's
policy answers are unchanged. The other documents describe the rules this system actually enforces (credit
terms, service levels, compensation limits, warehouse and transport procedures). They are fictional guidance
for the lab, not company policy.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

import hashlib

from knowledge.corpus import corpus
from knowledge.models import Document
from knowledge.originals import DOCX_TYPE, make_docx, make_pdf
from knowledge.service import create_document

GOLDEN = (
    ("POL-DELIVERY-003", "Delivery Compensation Policy", "policy", "3.0",
     ["customer_service_representative", "commercial_manager"],
     "Delivery exceptions must be validated against the signed customer contract. Compensation is never automatic and requires commercial manager approval. Notify priority customers promptly."),
    ("POL-REFUNDS-002", "Refund Approval SOP", "sop", "2.1",
     ["commercial_manager"],
     "Refund and credit requests require an authorized manager approval, transaction idempotency key, and audit record. Customer service staff cannot approve or execute credits."),
    ("POL-SHIPPING-001", "Shipping Exception Playbook", "playbook", "1.4",
     ["customer_service_representative", "warehouse_operator", "warehouse_manager", "transportation_planner", "commercial_manager"],
     "When a shipment is delayed, verify the carrier event with the transportation system and communicate the recorded ETA. If no ETA is available, escalate to logistics rather than fabricating one."),
)

GENERATED = (
    ("SOP-ORDER-001", "Sales Order Entry and Credit Check", "sop", "1.2",
     ["sales_representative", "commercial_manager"],
     "Create the order from a signed customer purchase order. The ERP checks the customer's credit limit when the order is created. Confirmed orders move to the warehouse for allocation. A cancelled order releases any stock it reserved."),
    ("SOP-PICK-002", "Warehouse Pick and Pack Accuracy", "sop", "1.1",
     ["warehouse_operator", "warehouse_manager"],
     "Pick only against the allocated quantity. Record each pick with its SKU and quantity. Packing confirms the picked quantity before dispatch. Dispatch is recorded once per order, and a repeated dispatch is refused."),
    ("SOP-STOCK-003", "Stock Adjustment Authority", "policy", "1.0",
     ["warehouse_manager"],
     "Only a warehouse manager can adjust on-hand stock. Every adjustment needs a reason and is written to the movement log. Stock never goes negative, and allocated stock cannot exceed on-hand stock."),
    ("SOP-TMS-004", "Carrier Exception Handling", "playbook", "1.3",
     ["transportation_planner", "carrier_coordinator", "customer_service_representative"],
     "Record each exception with its type. A carrier cancellation cancels the shipment and needs a new carrier. Other exceptions mark the shipment delayed. Update the ETA only from carrier information."),
    ("POL-PROOF-005", "Proof of Delivery Standard", "policy", "1.0",
     ["carrier_coordinator", "transportation_planner", "customer_service_representative"],
     "Delivery is recorded with the name of the person who received the goods. A partial delivery is recorded as partial. The on-time flag compares the delivery time with the ETA."),
    ("POL-CREDIT-006", "Customer Credit Limits and Terms", "policy", "2.0",
     ["commercial_manager", "finance_analyst", "finance_approver", "sales_representative"],
     "Each customer has a credit limit and payment terms, for example 30 or 45 days. Priority accounts are reviewed each quarter. Exceeding a credit limit needs a commercial manager decision."),
    ("SOP-AR-007", "Invoice Dispute Handling", "sop", "1.0",
     ["customer_service_representative", "finance_analyst", "commercial_manager"],
     "Log the dispute as a case with the invoice number. Finance confirms the invoice amount against the order. Credits are posted only after approval, never directly from the service desk."),
    ("POL-SLA-008", "Support Case Service Levels", "policy", "1.1",
     ["customer_service_representative", "commercial_manager", "executive_viewer"],
     "High priority cases are due in four hours, medium priority in 24 hours, and low priority in 72 hours. A case resolved after its due time counts as a breach. Escalation raises the case to high priority."),
    ("POL-COMP-009", "Compensation Approval Limits", "policy", "1.2",
     ["commercial_manager", "customer_service_representative"],
     "Compensation is never automatic. A customer service representative requests it with a policy reference. A commercial manager who did not make the request approves it. Requests above 10,000 dollars need a finance review outside the service desk."),
    ("SPEC-SUGAR-010", "Refined Sugar Product Sheet", "product", "1.0",
     ["sales_representative", "customer_service_representative", "warehouse_operator", "commercial_manager"],
     "Refined sugar is sold in 50 kilogram bags and by the kilogram. Store it in a dry, cool area. Report caking or odour on receipt as a quality exception."),
    ("SPEC-SUGAR-011", "Industrial Sugar Product Sheet", "product", "1.0",
     ["sales_representative", "warehouse_operator", "commercial_manager"],
     "Industrial sugar is sold in 50 kilogram sacks for bakery and beverage customers. Each lot carries a certificate of analysis on request."),
    ("EDI-GUIDE-012", "EDI Transaction Guide for Trading Partners", "sop", "1.0",
     ["finance_analyst", "enterprise_administrator", "data_engineer", "sales_representative"],
     "Purchase orders from trading partners arrive as X12 850 transactions. Order acknowledgements are sent as 855, advance ship notices as 856, invoices as 810, and inventory as 846. Each message carries the partner's control number, which is used to detect duplicates."),
    ("POL-DATA-013", "Customer Data Handling", "policy", "1.0",
     ["customer_service_representative", "commercial_manager", "finance_analyst", "executive_viewer"],
     "Customer contact details are used only for the order, service or billing purpose they were collected for. Do not copy contact details into free-text notes."),
    ("GUIDE-ANALYTICS-014", "Model Use Guidance", "policy", "1.0",
     ["executive_viewer", "data_engineer", "ml_engineer", "enterprise_administrator"],
     "Model scores are advisory. A delay-risk score does not change a shipment or an order. Each score shows the model version it came from, and a model is used only after it has been evaluated on held-out data."),
)


async def seed_knowledge(session: AsyncSession, tenant_id: str) -> dict[str, int]:
    existing = set((await session.execute(select(Document.id).where(Document.tenant_id == tenant_id))).scalars().all())
    added = 0
    for document_id, title, kind, version, roles, content in GOLDEN + GENERATED:
        if document_id in existing:
            continue
        await create_document(session, tenant_id=tenant_id, document_id=document_id, title=title, kind=kind, version=version,
                              allowed_roles=roles, content=content, actor="seed", status="published")
        added += 1
    documents = corpus()
    for item in documents:
        if item["id"] in existing:
            continue
        document = await create_document(
            session, tenant_id=tenant_id, document_id=item["id"], title=item["title"], kind=item["kind"], version=item["version"],
            allowed_roles=item["roles"], content=item["content"], actor="seed", status=item["status"], department=item["department"],
            effective_from=item["effective_from"], effective_until=item["effective_until"],
        )
        document.superseded_by = item.get("superseded_by")
        # Originals alternate between PDF and DOCX so both storage paths are exercised by the seed data.
        if added % 2:
            payload, content_type, extension = make_docx(item["title"], item["content"]), DOCX_TYPE, "docx"
        else:
            payload, content_type, extension = make_pdf(item["title"], item["content"]), "application/pdf", "pdf"
        document.original_filename = f"{item['id'].lower()}.{extension}"
        document.original_content_type = content_type
        document.original_size = len(payload)
        document.original_sha256 = hashlib.sha256(payload).hexdigest()
        document.original_bytes = payload
        await session.flush()
        added += 1
    return {"documents_added": added, "documents_total": len(GOLDEN) + len(GENERATED) + len(documents)}
