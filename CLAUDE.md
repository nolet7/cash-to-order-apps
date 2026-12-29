# CLAUDE.md — persistent project instructions

Read this first in every session. Then read `IMPLEMENTATION_STATUS.md` for what is done and what is next, and `TEST_REPORT.md` for what was actually run.

## What this repository is

LSK Global Manufacturing & Distribution: a fictional enterprise. Seven independent business applications that represent a customer's existing systems before an external Forward Deployed AI Engineer integrates them. Everything is synthetic. Do not copy proprietary vendor code, names, logos or interfaces. Do not claim vendor API compatibility or certified X12 compliance.

The applications are reference systems: ERP (SAP-inspired), WMS (Manhattan-inspired), TMS (Oracle TMS-inspired), CRM (Salesforce-inspired), Knowledge (SharePoint-inspired), Analytics (Databricks-inspired), EDI (B2B EDI platform).

## Scope boundaries (binding, set by the owner)

Each application must run and be tested on its own. The following are reserved for the external engineer and must NOT be built here:

- A unified operations portal, or a centralized API gateway.
- Cross-application orchestration, cross-application data synchronization, or cross-application event consumers.
- A centralized Kafka or other event bus, and enterprise integration middleware.
- Shared enterprise SSO or identity federation. Each application has its own users, passwords and tokens.
- Cross-application end-to-end orchestration tests.
- LangChain, LangGraph, LLM integration, agentic workflows, chatbots, RAG pipelines, vector databases, embedding pipelines, MCP servers, AI tool wrappers, prompt management, AI approval orchestration.
- A centralized observability platform, enterprise Kubernetes, Terraform, Argo CD or GitOps, or an external AI platform SDK.

If an application needs something from another application, it provides its own documented API and nothing more. Applications must not call one another's APIs or databases, and must not automatically send or fetch data from one another.

Superseded: the earlier "Order-to-Cash" rules (Keycloak realm shared by all apps, service-to-service tokens, Kafka between services, the BFF portal, and the cross-service flow ERP→WMS→TMS) are removed from the default deployment. Their history stays in git. `IMPLEMENTATION_STATUS.md` records each removal.

## Hard rules

- Ports are fixed: ERP 8101, WMS 8102, TMS 8103, CRM 8104, Knowledge 8105, Analytics 8106, EDI 8107. Infrastructure ports are configurable via env vars.
- Never push to, or modify, `enterprise-order-to-cash-ai` without explicit authorization.
- Work on `feature/enterprise-applications`. Never force-push. Never merge into `main` without approval.
- Stage files explicitly. `plannning/` is untracked and not ours: never stage or edit it.
- Never commit credentials, tokens, API keys, database dumps containing secrets, or `node_modules`/`.venv`/`dist`. Demo credentials are allowed only when labelled development-only.
- Do not claim a test passed unless it was executed in this environment. Record the command and result in `TEST_REPORT.md`. Write "not run" explicitly when that is the case.
- Do not fabricate business information. If a dependency is down, return an explicit unavailable state.
- Do not use `--trusted-host`, `NODE_TLS_REJECT_UNAUTHORIZED=0` or any other TLS-verification bypass. Host pip is broken by TLS interception: run Python tooling in `python:3.12-slim` containers instead.

## Architecture constraints

- Each application is independently deployable: its own Dockerfile, its own PostgreSQL database, Alembic migrations, seed, health (`/healthz`), readiness (`/readyz`), metrics (`/metrics`), and OpenAPI docs.
- Shared code lives in `libs/` and is installed into each image. Shared code is limited to infrastructure (security helpers, health, logging, persistence helpers). It holds no business logic that one application reads from another.
- Frontend is an npm workspace: `packages/ui` for shared components and tokens, `apps/<name>` per application. Each app's build is served from its own service port. The SPA fallback lives only in `libs/c2o_common/spa.py` (`mount_spa`), registered last. It never shadows `/v1`, `/v2`, `/api`, `/docs`, `/redoc`, `/openapi.json`, `/healthz`, `/readyz` or `/metrics`, which return a JSON 404.
- Auth is per application: local user management, passwords hashed with scrypt (standard library), short-lived JWT access tokens signed by the application's own key, role claims in the token, and scoped API credentials for machine access. Tenant and role come from the token only, never from request parameters.
- Outbound events are written to the application's own outbox in the same transaction as the business change. A webhook dispatcher delivers them to destinations configured by the operator. Destinations are unconfigured by default. Deliveries are signed (HMAC-SHA256), retried a bounded number of times, and recorded in a delivery history.
- Money uses `Decimal` in storage and calculation.
- Every write endpoint validates input, checks state transitions, writes an application audit record, and returns a stable error contract.
- Tests run against real PostgreSQL where persistence or locking matters. SQLite is not an acceptable substitute for those tests.

## Coding standards

- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (pin `>=2.0,<2.1`), Alembic, asyncpg, pytest.
- TypeScript strict mode. React function components. TanStack Query for server state. React Router. Tailwind.
- Match the surrounding code style. Comments only where they explain a non-obvious decision.

## Workflow per phase

1. Read `IMPLEMENTATION_STATUS.md`, `TEST_REPORT.md` and this file.
2. Implement the phase, one application at a time, to completion.
3. Build the frontend, run migrations, load seed data, start the application, verify health and readiness, log in, run the workflows, run unit and API tests, and run browser tests where they exist.
4. Record exact commands and results in `TEST_REPORT.md`. Update `IMPLEMENTATION_STATUS.md`.
5. Add an ADR for every decision a later engineer would otherwise have to rediscover.
6. Commit with a descriptive message and the required `Co-Authored-By` trailer. Push the feature branch.

## Git commit trailer

End every commit message with:

```
Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>
```

## Cloud deployment (AWS and GCP branches)

Approved domains: AWS `rtellus-maint.com` (EKS, us-east-2) and GCP `tech-reliant.com` (GKE, us-central1). Hostnames are
`erp|wms|tms|crm|knowledge|analytics|edi` under each domain. Each application has its own HTTPS endpoint, and the
frontend and API share one host with relative API paths.

Reserved subdomains, never given DNS, ingress, deployments or certificates, only documented: `portal`, `ai`, `api`,
`auth`, `mcp`, `monitoring`, `developer`. No wildcard routing may capture them.

Branches: `feature/aws-deployment` and `feature/gcp-deployment` are both created from the tag `v1.0.0-local`. Each is
independent: no AWS infrastructure on the GCP branch and no GCP infrastructure on the AWS branch. Local docker-compose
stays in both. Neither branch is merged into `main` without approval. Never force-push.

Division of responsibilities:
- Owner: approves every provisioning, plan and destructive step; owns both domains and creates DNS records at the DNS
  provider (GoDaddy today, Mode A); approves any nameserver change, which is not made by this repository.
- Claude (this repository): builds the Infrastructure as Code, charts, scripts, CI and documentation, validates it
  statically, and records what was and was not run in TEST_REPORT.md. Does not apply Terraform and does not create
  billable resources.
- External Forward Deployed AI Engineer: owns the integration work reserved in the scope boundaries above.

Credentials: no long-lived cloud keys. AWS uses GitHub OIDC; GCP uses Workload Identity Federation. Terraform state, plans,
tfvars, generated values and service account files are never committed.
