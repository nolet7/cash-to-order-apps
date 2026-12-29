# Application endpoints: GCP (tech-reliant.com)

Endpoints become live only after DNS, certificate and deployment are complete and the smoke test passes. Until then these are
the intended addresses, not working URLs.

| Application | Frontend and API | API documentation |
|---|---|---|
| ERP | https://erp.tech-reliant.com | https://erp.tech-reliant.com/docs |
| WMS | https://wms.tech-reliant.com | https://wms.tech-reliant.com/docs |
| TMS | https://tms.tech-reliant.com | https://tms.tech-reliant.com/docs |
| CRM | https://crm.tech-reliant.com | https://crm.tech-reliant.com/docs |
| Knowledge | https://knowledge.tech-reliant.com | https://knowledge.tech-reliant.com/docs |
| Analytics | https://analytics.tech-reliant.com | https://analytics.tech-reliant.com/docs |
| EDI | https://edi.tech-reliant.com | https://edi.tech-reliant.com/docs |

Business endpoints are listed in each application's OpenAPI document (`/openapi.json`) and in docs/api-contracts/. This page
does not list individual paths, so it cannot drift from the code.

Health and readiness on every host: `/healthz`, `/readyz`. Metrics: `/metrics`. Metrics and documentation are reachable from
the internet in this branch; see SECURITY.md.

## Authentication

`POST https://<host>/v2/auth/login` with `{"username": "...", "password": "..."}` returns a bearer token that lasts 900 seconds.
Each application has its own accounts. There is no shared sign-on.

## Reserved (not routed)

`portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer` under tech-reliant.com are reserved. They have no records, no
ingress and no certificate. Do not create them.
