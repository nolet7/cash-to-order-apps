# Cash-to-Order Enterprise Applications Lab

Original, runnable **simulation applications** for an end-to-end order-to-cash AI / Forward Deployed Engineering demo. **Not copies of proprietary SAP, Manhattan, Oracle, Salesforce, SharePoint, or Databricks software.** The services offer realistic domain APIs, seeded fictional data, persistence, and a unified operator interface.

## Start all eight applications

```bash
git clone https://github.com/nolet7/cash-to-order-apps.git
cd cash-to-order-apps
docker compose up --build -d
```

| Service | Local URL | Business role |
|---|---|---|
| Unified operations portal | http://localhost:8080 | View orders across systems and perform sample operations |
| ERP simulator | http://localhost:8101/docs | Sales orders and invoices |
| Warehouse/WMS simulator | http://localhost:8102/docs | Pick and dispatch |
| Transportation/TMS simulator | http://localhost:8103/docs | Shipment exceptions and ETA |
| CRM simulator | http://localhost:8104/docs | Customer accounts and service cases |
| Knowledge/SharePoint simulator | http://localhost:8105/docs | Searchable policies with role filters |
| Analytics/Databricks simulator | http://localhost:8106/docs | Deterministic delivery-risk scoring |
| EDI simulator | http://localhost:8107/docs | Purchase order, ASN and invoice messages |

Start at http://localhost:8080 and query sample order **ORD-10245**. Data is fictional and persists to individual SQLite files in `./volumes/`. Reset with `docker compose down` then delete `volumes/` (or `docker compose down -v` if using named volumes).

## Run without Docker

```bash
python -m venv .venv
source .venv/bin/activate # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
APP_KIND=erp python -m uvicorn app:app --port 8101
```

Launch additional processes with APP_KIND set to `wms`, `tms`, `crm`, `knowledge`, `analytics`, `edi`, or `portal`. The portal requires running upstream services and corresponding `*_URL` environment variables; Docker Compose wires these up automatically.

## Intended AI integration

The separate [enterprise-order-to-cash-ai](https://github.com/nolet7/enterprise-order-to-cash-ai) LangGraph platform can use these HTTP APIs as development integrations. Read [docs/AI-INTEGRATION.md](docs/AI-INTEGRATION.md) for endpoints and containers' internal URLs.

## Safety and scope

- Demo services intentionally use **no login** and listen on local development ports. Do not expose them to the public internet.
- No real vendor authentication, customer records, payment processing, LLM inference, vector search, or trained ML model.
- Knowledge search is lexical, and analytics results are deterministic; their behavior is explicitly labeled.
- Input validation, domain state checks, Docker health endpoints, persistence and automated tests are included.
- Add OIDC/RBAC, tenant scoping, proper audit and approval workflows, credentials, TLS and security review before using real enterprise data.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```
