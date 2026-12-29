"""Completely fictional commercial data for a realistic order-to-cash exercise."""

SEED = {
    "tms": {
        "shipments": [
            {"id": "SHP-45001", "order_id": "ORD-10245", "carrier": "Demo Freight", "status": "delayed", "exception": "Carrier mechanical issue", "eta": "2026-12-29T14:00:00-05:00", "tracking_number": "DF-90001"},
            {"id": "SHP-45002", "order_id": "ORD-10246", "carrier": "Example Logistics", "status": "scheduled", "exception": None, "eta": "2026-12-30T12:00:00-05:00", "tracking_number": "EL-90002"},
            {"id": "SHP-45003", "order_id": "ORD-10247", "carrier": "Demo Freight", "status": "pending", "exception": None, "eta": None, "tracking_number": "DF-90003"}
        ]
    },
    "crm": {
        "customers": [
            {"id": "CUST-2005", "name": "Gulf Coast Foods (Fictional)", "tier": "priority", "contact": "operations@example.invalid", "region": "Southeast"},
            {"id": "CUST-2006", "name": "Example Market Group (Fictional)", "tier": "standard", "contact": "support@example.invalid", "region": "Northeast"}
        ],
        "cases": [
            {"id": "CASE-7001", "customer_id": "CUST-2005", "order_id": "ORD-10245", "subject": "Delivery exception follow-up", "status": "open", "priority": "high"}
        ]
    },
    "knowledge": {
        "documents": [
            {"id": "POL-DELIVERY-003", "title": "Delivery Compensation Policy", "version": "3.0", "roles": ["customer_service", "commercial_manager"], "content": "Delivery exceptions must be validated against the signed customer contract. Compensation is never automatic and requires commercial manager approval. Notify priority customers promptly."},
            {"id": "POL-REFUNDS-002", "title": "Refund Approval SOP", "version": "2.1", "roles": ["commercial_manager"], "content": "Refund and credit requests require an authorized manager approval, transaction idempotency key, and audit record. Customer service staff cannot approve or execute credits."},
            {"id": "POL-SHIPPING-001", "title": "Shipping Exception Playbook", "version": "1.4", "roles": ["customer_service", "operations", "commercial_manager"], "content": "When a shipment is delayed, verify the carrier event with the transportation system and communicate the recorded ETA. If no ETA is available, escalate to logistics rather than fabricating one."}
        ]
    },
    "edi": {
        "transactions": [
            {"id": "EDI-850-1001", "document_type": "850", "partner": "Gulf Coast Foods", "order_id": "ORD-10245", "status": "accepted", "payload": {"po_number": "PO-55331", "quantity": 500}},
            {"id": "EDI-856-1002", "document_type": "856", "partner": "Gulf Coast Foods", "order_id": "ORD-10245", "status": "sent", "payload": {"shipment_id": "SHP-45001"}}
        ]
    }
}
