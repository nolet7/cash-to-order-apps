# Integration guide for enterprise-order-to-cash-ai

Use this project as a **stand-in for enterprise systems**. These APIs are local teaching simulators, not vendor-compatible SDKs.

| Function | In Docker Compose | From host |
|---|---|---|
| ERP order | GET http://erp:8000/v1/orders/ORD-10245 | http://localhost:8101/v1/orders/ORD-10245 |
| WMS order | GET http://wms:8000/v1/warehouse/orders/ORD-10245 | http://localhost:8102/v1/warehouse/orders/ORD-10245 |
| TMS shipment | GET http://tms:8000/v1/shipments/order/ORD-10245 | http://localhost:8103/v1/shipments/order/ORD-10245 |
| CRM customer | GET http://crm:8000/v1/customers/CUST-2005 | http://localhost:8104/v1/customers/CUST-2005 |
| Policy | POST http://knowledge:8000/v1/search | http://localhost:8105/v1/search |
| Delay scoring | POST http://analytics:8000/v1/predictions/delivery-delay | http://localhost:8106/v1/predictions/delivery-delay |
| EDI transactions | GET http://edi:8000/v1/transactions | http://localhost:8107/v1/transactions |

Policy request body: {"query":"delivery delay compensation","role":"customer_service"}

Prediction request body: {"order_id":"ORD-10245","carrier_exception":true,"dispatched":true,"days_overdue":1}

## Suggested agent workflow

1. Parse the order ID and authorize access in the AI service.
2. Call ERP / WMS / TMS concurrently with a shared request deadline.
3. Use CRM to resolve customer account and service case context.
4. Call policy search with a role derived from the validated identity (not model text).
5. Optionally call the rules-based delay scoring endpoint.
6. Give the LLM only the verified tool results and citations; abstain on missing data.
7. Require explicit approved workflow before any financial writes.

## Important

The original LangGraph scaffold uses hardcoded local fixtures. It will **not automatically call these containers** until its integration adapters are updated. Likewise, the portal in this repository does not currently call the LangGraph service. No actual SSO, multi-tenant access enforcement, or trained ML exists in these simulators.
