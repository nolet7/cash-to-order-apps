# Application endpoints: AWS (rtellus-maint.com)

Endpoints become live only after DNS, certificate and deployment are complete and the smoke test passes. Until then these
are the intended addresses, not working URLs.

| Application | Frontend and API | API documentation |
|---|---|---|
| ERP | https://erp.rtellus-maint.com | https://erp.rtellus-maint.com/docs |
| WMS | https://wms.rtellus-maint.com | https://wms.rtellus-maint.com/docs |
| TMS | https://tms.rtellus-maint.com | https://tms.rtellus-maint.com/docs |
| CRM | https://crm.rtellus-maint.com | https://crm.rtellus-maint.com/docs |
| Knowledge | https://knowledge.rtellus-maint.com | https://knowledge.rtellus-maint.com/docs |
| Analytics | https://analytics.rtellus-maint.com | https://analytics.rtellus-maint.com/docs |
| EDI | https://edi.rtellus-maint.com | https://edi.rtellus-maint.com/docs |

Business endpoints are listed in each application's OpenAPI document (`/openapi.json`) and in
docs/api-contracts/. This page does not list individual paths, so it cannot drift from the code.

Health and readiness on every host: `/healthz`, `/readyz`. Metrics: `/metrics`. Metrics and documentation are reachable
from the internet in this branch; see SECURITY.md.

## Authentication

`POST https://<host>/v2/auth/login` with `{"username": "...", "password": "..."}` returns a bearer token that lasts 900
seconds. Each application has its own accounts. There is no shared sign-on.

## Reserved (not routed)

`portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer` under rtellus-maint.com are reserved. They have no records,
no ingress and no certificate. Do not create them.
