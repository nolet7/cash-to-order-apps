"""Synthetic enterprise document corpus. Fictional guidance for the lab, not company policy.

Each of the eighteen topics the mandate lists yields six documents: four current versions covering different scopes,
one superseded version from an earlier period, and one expired document whose effective period has ended. The
superseded and expired documents are kept so that freshness and metadata filtering can be practised.
"""
from dataclasses import dataclass
from datetime import date

ROLE_SERVICE = "customer_service_representative"
ROLE_COMMERCIAL = "commercial_manager"
ROLE_SALES = "sales_representative"
ROLE_FINANCE = "finance_analyst"
ROLE_APPROVER = "finance_approver"
ROLE_ADMIN = "enterprise_administrator"
ROLE_WAREHOUSE = "warehouse_operator"
ROLE_WAREHOUSE_MGR = "warehouse_manager"
ROLE_TRANSPORT = "transportation_planner"
ROLE_CARRIER = "carrier_coordinator"
ROLE_EXEC = "executive_viewer"
ROLE_DATA = "data_engineer"
ROLE_ML = "ml_engineer"


@dataclass(frozen=True)
class Topic:
    code: str
    title: str
    kind: str
    department: str
    roles: tuple[str, ...]
    sentences: tuple[str, str, str, str]
    scopes: tuple[str, str, str, str]


TOPICS: tuple[Topic, ...] = (
    Topic("CMP", "Delivery Compensation Policy", "policy", "Customer Service",
          (ROLE_SERVICE, ROLE_COMMERCIAL, ROLE_EXEC),
          ("Compensation for a late or short delivery is set by the delivered value and the delay in days.",
           "A service representative records the policy reference when a compensation request is raised.",
           "Compensation is never paid automatically; a commercial manager who did not raise the request decides it.",
           "Requests above the threshold for the scope are referred to finance before any credit is issued."),
          ("North America accounts", "European accounts", "Latin American accounts", "Asia Pacific accounts")),
    Topic("REF", "Refund Approval Procedure", "sop", "Finance",
          (ROLE_FINANCE, ROLE_APPROVER, ROLE_ADMIN),
          ("A refund is requested from cash already received against an invoice, never from an open balance.",
           "The person who requests a refund cannot approve it; a different finance approver must decide.",
           "Once approved, the refund is paid out and recorded against the invoice with the payment reference.",
           "Refunds that would exceed the cash received on the invoice are refused by the system."),
          ("standard refunds", "credit-related refunds", "dispute refunds", "goodwill refunds")),
    Topic("CRD", "Customer Credit Policy", "policy", "Finance",
          (ROLE_FINANCE, ROLE_COMMERCIAL, ROLE_EXEC),
          ("Each customer has a credit limit set from its payment history and trading volume.",
           "An order that would take open exposure above the credit limit is refused until a decision is recorded.",
           "Credit limits are reviewed each quarter for priority accounts and each year for all others.",
           "A credit hold is lifted only after the outstanding balance is cleared or a limit is approved in writing."),
          ("standard accounts", "priority accounts", "strategic accounts", "new accounts")),
    Topic("SHX", "Shipping Exception Procedure", "sop", "Transportation",
          (ROLE_TRANSPORT, ROLE_CARRIER, ROLE_SERVICE),
          ("A shipping exception is raised as soon as a delay, damage or short delivery is known.",
           "The planner records the cause, the affected shipment and the revised delivery estimate.",
           "The customer is told the new estimate within the service level for the priority of the order.",
           "Exceptions are closed only when the shipment is delivered, returned or cancelled with a reason."),
          ("road freight", "rail freight", "container freight", "last-mile delivery")),
    Topic("SLA", "Customer Service SLA Policy", "policy", "Customer Service",
          (ROLE_SERVICE, ROLE_COMMERCIAL, ROLE_EXEC),
          ("High priority cases are due in four hours, medium priority in twenty-four hours, and low priority in seventy-two hours.",
           "A case resolved after its due time counts as a breach and appears on the service dashboard.",
           "Escalation raises a case to high priority and notifies the commercial manager on duty.",
           "Satisfaction is recorded on a one to five scale when a case is closed."),
          ("standard service", "priority service", "strategic service", "after-hours service")),
    Topic("WHS", "Warehouse Fulfilment SOP", "sop", "Warehouse",
          (ROLE_WAREHOUSE, ROLE_WAREHOUSE_MGR, ROLE_SALES),
          ("An order is reserved against available stock before picking tasks are created.",
           "Picking, packing and dispatch are confirmed one step at a time, and each step is recorded.",
           "A dispatch can happen only once; a repeated dispatch is refused and investigated.",
           "Stock may not be adjusted below the quantity already allocated to open orders."),
          ("Houston warehouse", "Chicago warehouse", "Rotterdam warehouse", "Singapore warehouse")),
    Topic("DMG", "Damaged Goods Procedure", "sop", "Warehouse",
          (ROLE_WAREHOUSE, ROLE_WAREHOUSE_MGR, ROLE_SERVICE),
          ("Damaged stock is reported with the lot, the quantity and the reason on the day it is found.",
           "Damaged stock is moved to the damage zone and is not available for allocation.",
           "Damage found on a delivered shipment is raised as a transport exception and a case if the customer is affected.",
           "Damaged stock is written off only after a manager has reviewed the report."),
          ("palletised sugar", "bagged sugar", "packaging stock", "food-grade ingredients")),
    Topic("RET", "Returns and Replacement Policy", "policy", "Warehouse",
          (ROLE_WAREHOUSE, ROLE_SERVICE, ROLE_COMMERCIAL),
          ("A return is received against the original order or as a stand-alone return with a reason.",
           "Returned stock is restocked only when its lot is intact and within its expiry date.",
           "Stock that cannot be restocked is held in the damage zone pending disposition.",
           "A replacement is issued only after the return is received, and it is priced at the original terms."),
          ("standard returns", "quality returns", "wrong-item returns", "expired-stock returns")),
    Topic("CAR", "Carrier Escalation Procedure", "sop", "Transportation",
          (ROLE_TRANSPORT, ROLE_CARRIER, ROLE_COMMERCIAL),
          ("A carrier that misses two pickups in a month is escalated to the carrier coordinator.",
           "The coordinator reviews the performance record and agrees a corrective plan with the carrier.",
           "If the plan is not met within thirty days, the lane is re-tendered to another carrier.",
           "Escalation decisions are recorded with the evidence used."),
          ("road carriers", "rail operators", "container lines", "last-mile partners")),
    Topic("CAN", "Sales Order Cancellation Policy", "policy", "Sales",
          (ROLE_SALES, ROLE_COMMERCIAL, ROLE_FINANCE),
          ("A draft order can be cancelled by the sales representative who created it.",
           "A confirmed order can be cancelled by a commercial manager before any stock is shipped.",
           "After shipment, cancellation is not possible; the customer is handled through a return.",
           "Every cancellation records the reason, which feeds the commercial review."),
          ("standard orders", "contract orders", "priority orders", "export orders")),
    Topic("PRI", "Priority Customer Handling Policy", "policy", "Sales",
          (ROLE_SALES, ROLE_SERVICE, ROLE_COMMERCIAL),
          ("Priority accounts have a named account manager and a response target of two hours.",
           "Priority orders are picked ahead of standard orders when stock is short, within the allocation rules.",
           "Priority accounts receive a quarterly service review led by the commercial manager.",
           "Changes to a priority account's terms are approved before they take effect."),
          ("priority distributors", "priority manufacturers", "priority retailers", "priority food service")),
    Topic("FAM", "Finance Authorisation Matrix", "policy", "Finance",
          (ROLE_APPROVER, ROLE_ADMIN),
          ("Credit notes, refunds and write-offs above the standard limit need a second finance approver.",
           "The matrix sets the limits by role and by amount, and it is reviewed every six months.",
           "No person may both request and approve a payment, credit or refund.",
           "The matrix itself is restricted to finance approvers and system administrators."),
          ("credit notes", "refunds", "write-offs", "supplier payments")),
    Topic("CON", "Customer Supply Contract", "contract", "Sales",
          (ROLE_SALES, ROLE_COMMERCIAL, ROLE_FINANCE),
          ("A supply contract sets the agreed unit prices, the volume commitment and the delivery windows.",
           "Delivery late against the window attracts compensation under the delivery compensation policy.",
           "A contract expires on its end date; orders after that date use list prices until renewed.",
           "Renewals are agreed by a commercial manager and signed before the new term starts."),
          ("annual supply", "framework supply", "spot supply", "multi-site supply")),
    Topic("PRD", "Product Specification", "spec", "Operations",
          (ROLE_SALES, ROLE_WAREHOUSE, ROLE_EXEC),
          ("Each product sheet states the grade, packaging, shelf life, storage and certificate of analysis.",
           "Quality exceptions on receipt are reported with a sample reference and photographs.",
           "Specifications are reissued when a supplier changes the process or the packaging.",
           "The sheet defines the unit of measure used on orders and invoices."),
          ("industrial sugar", "refined sugar", "raw sugar", "food-grade ingredients")),
    Topic("TSA", "Transportation Service Agreement", "contract", "Transportation",
          (ROLE_TRANSPORT, ROLE_CARRIER, ROLE_COMMERCIAL),
          ("A transportation service agreement defines the lanes, the rates per load and the service levels.",
           "Carriers report proof of delivery within one business day of each drop.",
           "Rate changes take effect only after a written amendment is signed.",
           "Breaches of the service level are measured monthly and reported to the carrier coordinator."),
          ("core lanes", "secondary lanes", "seasonal lanes", "backup carriers")),
    Topic("PRO", "Procurement Policy", "policy", "Procurement",
          (ROLE_FINANCE, ROLE_APPROVER, ROLE_COMMERCIAL),
          ("A purchase requisition is raised by the department, submitted for approval, then converted to a purchase order.",
           "The requester and the approver are different people; the system enforces this.",
           "Goods are received against a purchase order, and no supplier invoice is paid above the value received.",
           "Suppliers are added with payment terms agreed in writing and checked for duplicate records."),
          ("raw materials", "packaging", "services", "capital items")),
    Topic("SEC", "Enterprise Security Policy", "policy", "Information Security",
          (ROLE_ADMIN, ROLE_DATA),
          ("Every application uses its own accounts, and passwords are never shared between people or systems.",
           "Machine access uses scoped credentials that are read-only unless a write scope is justified.",
           "Access reviews are carried out each quarter and unused accounts are disabled.",
           "Security incidents are reported to the administrator within one hour of discovery."),
          ("application accounts", "machine credentials", "administrator access", "vendor access")),
    Topic("DGP", "Data Governance Policy", "policy", "Data Office",
          (ROLE_DATA, ROLE_ML, ROLE_ADMIN),
          ("Business data is owned by the system of record named in the data dictionary for each entity.",
           "Synthetic data is labelled as synthetic wherever it is shown or exported.",
           "Models are trained only on data that is documented, versioned and free of records that occur after the prediction time.",
           "Personal data is kept to the purpose it was collected for and removed on request."),
          ("customer data", "operational data", "financial data", "model data")),
)

CURRENT_START = date(2026, 1, 1)
SUPERSEDED_PERIOD = (date(2024, 1, 1), date(2025, 12, 31))
EXPIRED_PERIOD = (date(2023, 1, 1), date(2025, 6, 30))


def _body(topic: Topic, scope: str, previous: bool) -> str:
    lead = (f"This previous version of the {topic.title.lower()} applies to {scope} and is superseded."
            if previous else f"This {topic.title.lower()} applies to {scope}.")
    return " ".join([lead, *topic.sentences])


def corpus() -> list[dict]:
    """Return one dict per document. Keys map directly onto create_document and the attached-file step."""
    documents: list[dict] = []
    for topic in TOPICS:
        for index, scope in enumerate(topic.scopes, start=1):
            documents.append({
                "id": f"KB-{topic.code}-{index:02d}", "title": f"{topic.title} - {scope.title()}", "kind": topic.kind,
                "version": f"2.{index}", "department": topic.department, "roles": list(topic.roles),
                "content": _body(topic, scope, previous=False), "status": "published",
                "effective_from": CURRENT_START, "effective_until": None,
            })
        documents.append({
            "id": f"KB-{topic.code}-05", "title": f"{topic.title} - Previous Version", "kind": topic.kind, "version": "1.0",
            "department": topic.department, "roles": list(topic.roles), "content": _body(topic, "all accounts", previous=True),
            "status": "archived", "effective_from": SUPERSEDED_PERIOD[0], "effective_until": SUPERSEDED_PERIOD[1],
            "superseded_by": f"KB-{topic.code}-01",
        })
        documents.append({
            "id": f"KB-{topic.code}-06", "title": f"{topic.title} - Expired Pilot", "kind": topic.kind, "version": "0.9",
            "department": topic.department, "roles": list(topic.roles),
            "content": _body(topic, "the pilot sites", previous=False), "status": "published",
            "effective_from": EXPIRED_PERIOD[0], "effective_until": EXPIRED_PERIOD[1],
        })
    return documents
