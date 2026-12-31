# Cash-to-Order Enterprise Applications Lab

Original, runnable **simulation applications** for an end-to-end order-to-cash AI / Forward Deployed Engineering demo. **Not copies of proprietary SAP, Manhattan, Oracle, Salesforce, SharePoint, or Databricks software.** The services offer realistic domain APIs, seeded fictional data, persistence, and a unified operator interface.

## Project layout

```text
backend/            FastAPI services: seven domain simulators + the portal API (backend-for-frontend)
  app.py            one app per APP_KIND (erp, wms, tms, crm, knowledge, analytics, edi, portal)
  auth.py           demo accounts, scrypt password hashing, in-memory sessions
  storage.py        SQLite persistence per service
  fixtures.py       fictional seed data
  tests/            pytest suite (portal tests stub upstream services)
frontend/           React + TypeScript single-page app (Vite), served by nginx
  src/              app shell, login, operations views
  nginx.conf        serves the SPA and proxies /api to the portal
docs/               architecture and AI integration notes
docker-compose.yml  runs all nine containers
```

## Start the whole lab

```bash
git clone https://github.com/nolet7/cash-to-order-apps.git
cd cash-to-order-apps
docker compose up --build -d
```

Then open **http://localhost:8080** and sign in with a demo account (below).

| Service | Local URL | Business role |
|---|---|---|
| Operations portal (React UI) | http://localhost:8080 | Sign in, view orders across systems, perform sample operations |
| ERP (sales, customers, products, invoices) | http://localhost:8101 | Real ERP app. Sign in with Keycloak (see below). API docs at /docs |
| Warehouse (WMS: stock, picking, dispatch) | http://localhost:8102 | Real WMS app. Sign in with Keycloak. API docs at /docs |
| Transportation (TMS: carriers, shipments, exceptions, proof of delivery) | http://localhost:8103 | Real TMS app. Sign in with Keycloak. API docs at /docs |
| CRM (customers, support cases with SLA, compensation approval) | http://localhost:8104 | Real CRM app. Sign in with Keycloak. API docs at /docs |
| Knowledge (controlled documents, answers with citations, audit) | http://localhost:8105 | Real knowledge app. Sign in with Keycloak. API docs at /docs |
| Analytics/Databricks simulator | http://localhost:8106/docs | Deterministic delivery-risk scoring |
| EDI simulator | http://localhost:8107/docs | Purchase order, ASN and invoice messages |

Sample order **ORD-10245** is the starting point; it has a delayed shipment and a dispatched warehouse order.

## Demo sign-in

All accounts are fictional and share one password: **`demo-password`** (override with the `DEMO_PASSWORD` environment variable for the portal).

| Email | Role | Can |
|---|---|---|
| `csr@demo.invalid` | Customer service | View orders, create service cases, search policies |
| `manager@demo.invalid` | Commercial manager | Everything above, plus dispatch and shipment updates |
| `ops@demo.invalid` | Operations | Dispatch and shipment updates, plus policy search |

The session is an HttpOnly, SameSite=Strict cookie. Policy results are filtered by the signed-in role, not by anything the browser sends.

Data persists to SQLite files in `./volumes/`. To reset the lab, run `docker compose down` and delete `volumes/`.

## Run for development (without Docker)

Backend (portal on port 8000; the domain services are separate processes):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
APP_KIND=erp python -m uvicorn app:app --port 8101
# ...repeat with wms/tms/crm/knowledge/analytics/edi on 8102-8107
```

The portal needs the upstream services running and their `*_URL` environment variables set (Docker Compose wires these automatically).

Frontend, with Vite's dev server proxying `/api` to the portal on port 8000:

```bash
cd frontend
npm ci
npm run dev                      # http://localhost:5173
```

## Intended AI integration

The separate [enterprise-order-to-cash-ai](https://github.com/nolet7/enterprise-order-to-cash-ai) LangGraph platform can use the domain service HTTP APIs as development integrations. Read [docs/AI-INTEGRATION.md](docs/AI-INTEGRATION.md) for endpoints and the containers' internal URLs.

## Safety and scope

- **Demo authentication only.** The portal has fictional accounts, hashed passwords and server-side sessions, but no SSO, MFA, account management, or audit trail.
- **The ERP requires a bearer token** from the `lsk-enterprise` realm (Keycloak on port 8180). The other simulators (ports 8102–8107) still have no login and are open on loopback. Keep the lab on a development machine.
- Development credentials (`dev-only-password`, `dev-only-admin`, `dev-only-bff-secret`) are for this lab only.
- Bind addresses are `127.0.0.1` only. Do not expose any port to the public internet.
- No real vendor authentication, customer records, payment processing, LLM inference, vector search, or trained ML model.
- Knowledge search is lexical, and analytics results are deterministic; their behavior is explicitly labeled.
- Before using real enterprise data, add OIDC/RBAC, tenant scoping, audit and approval workflows, managed credentials, TLS, and a security review.

## Tests

Backend (runs in Python 3.12, matching the container):

```bash
cd backend
pip install -r requirements-dev.txt
pytest -q
```

Frontend (type-check and production build):

```bash
cd frontend
npm ci
npm run build
```

CI runs both, then brings up the Compose stack and checks that the UI responds and `/api` rejects unauthenticated requests.

## Cloud deployment

The GCP deployment (`feature/gcp-deployment`) targets GKE Standard in us-central1 under `tech-reliant.com`. The design, the
approval steps and the DNS records to create are in CLOUD_ARCHITECTURE.md, CLOUD_DEPLOYMENT_GUIDE.md and DNS_RECORDS_REQUIRED.md.
Nothing is deployed yet. Infrastructure as code, the Helm chart and the scripts are validated statically; see TEST_REPORT.md for
what was and was not run. Local docker-compose is unchanged.
