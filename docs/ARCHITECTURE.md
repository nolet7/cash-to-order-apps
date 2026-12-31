# Architecture

\`\`\`mermaid
flowchart TD
  User[Operator browser] --> Web[React SPA via nginx :8080]
  Web -- /api same-origin --> Portal[Portal API / BFF :8000 internal]
  Portal --> ERP[ERP / orders + invoices :8101]
  Portal --> WMS[WMS / picking + dispatch :8102]
  Portal --> TMS[TMS / tracking + exceptions :8103]
  Portal --> CRM[CRM / customers + support cases :8104]
  Portal --> Knowledge[Knowledge / role-filtered policy search :8105]
  Portal --> Analytics[Analytics / deterministic delay scoring :8106]
  Portal --> EDI[EDI / 850 855 856 810 :8107]
  ERP --> DB1[(Own SQLite)]
  WMS --> DB2[(Own SQLite)]
  TMS --> DB3[(Own SQLite)]
  CRM --> DB4[(Own SQLite)]
  Knowledge --> DB5[(Own SQLite)]
  EDI --> DB6[(Own SQLite)]
  Agent[Separate LangGraph AI platform] -. future HTTP integrations .-> ERP
  Agent -. future HTTP integrations .-> Knowledge
\`\`\`

Each application is a distinct container, independently routable with OpenAPI endpoints. The portal aggregates their responses with bounded HTTP timeouts and marks unavailable services rather than fabricating results. Every write creates a local event record.

**Non-goals:** proprietary vendor replication, production authentication (the portal has demo sign-in only), durable event bus, payment execution, enterprise-scale database, trained ML, vector search. Those belong in subsequent hardening phases.
