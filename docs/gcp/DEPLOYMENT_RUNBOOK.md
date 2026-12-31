# GCP development deployment runbook

Scope: seven standalone applications (ERP, WMS, TMS, CRM, Knowledge, Analytics, EDI) on Google Kubernetes Engine in
`us-central1`, each on its own HTTPS host under `tech-reliant.com`. For the development environment only.

Local values (project, billing account, administrator address, demo password) live in protected files outside the repository.
Nothing secret is committed. See `QUICK_START.md` for the first-time setup and the other runbooks listed at the end.

## 1. Modes

| Mode | Command | Changes anything? |
|---|---|---|
| START | `scripts/gcp/deploy.sh start [--from STEP]` | Yes (with approval for the plan) |
| STATUS | `scripts/gcp/deploy.sh status` (add `--drift` to also plan) | No |
| Plan only | `scripts/gcp/deploy.sh plan` | No |
| Verify | `scripts/gcp/deploy.sh verify` | No (signs in and reads data) |
| DESTROY | `scripts/gcp/teardown.sh plan`, then `teardown.sh destroy` with the approval token | Yes, only after approval. See TEARDOWN_RUNBOOK |

A GKE cluster scaled down to zero nodes is not a teardown. See `COST_72H.md`, section 4.

## 2. Architecture

- **Cluster:** GKE Standard, zonal (`us-central1-a`), private nodes, Workload Identity, master authorized networks limited to the
  administrator's `/32`. Node pool autoscaling between 2 and 2 nodes.
- **Database:** one Cloud SQL PostgreSQL 16 instance, private IP, TLS required, seven application databases with one role each.
- **Secrets:** one Secret Manager secret per application (`lsk-development-<app>-runtime`), written by Terraform. The External Secrets
  operator syncs them into the namespaces. Pods never call Secret Manager.
- **Ingress:** one GKE Ingress per application, using the Google HTTP load balancer. Each Ingress uses a reserved global static address
  and a Google-managed certificate for its exact host.
- **Images:** Artifact Registry `us-central1-docker.pkg.dev/<project>/lsk`, tagged with the short git SHA.
- **Deployment:** one shared Helm chart (`deployment/helm/app`), per-application values (`deployment/helm/apps/<app>.yaml`) and the
  GCP overlay (`deployment/gcp/values/common.yaml`).
- **Terraform:** `infrastructure/gcp/environments/development`, remote state in a versioned GCS bucket created by bootstrap.
  Terraform runs in the pinned `hashicorp/terraform:1.10` container (`scripts/gcp/tf.sh`).
- **Billing:** one budget, alerts at 25%, 50% and 100%.

## 3. Configuration

| Item | Location | Committed? |
|---|---|---|
| Project, region, zone, domain | `~/.lsk-config/gcp-environment.env` (template: `scripts/gcp/config.example.env`) | No |
| Shared demo password (first line) | `~/.lsk-config/gcp-demo-password.txt`, permissions 600 | No |
| Terraform backend | `infrastructure/gcp/environments/development/backend.hcl` (from `.example`) | No (git-ignored) |
| Terraform variables | `infrastructure/gcp/environments/development/terraform.tfvars` (from `.example`) | No (git-ignored) |
| Application-default credentials | `%APPDATA%\gcloud` (created by `gcloud auth application-default login`) | No |
| Plans, logs, acceptance reports | `~/.lsk-plans` | No |

The shared demo password reaches Terraform only as `TF_VAR_demo_password`, which `lib.sh` sets from the protected file.

## 4. START: the steps and what each does

`start` runs these steps in order. Each is idempotent. Resume a failed run with `--from <step>`.

| Step | Operation | Requirement covered |
|---|---|---|
| `preflight` | Tools present; Docker running; active account, project and billing checked | 1, 2 |
| `cidr` | Detects the public IP; updates the allowlist and `terraform.tfvars` to a single `/32` if different | 4 |
| `plan` | Format, init against remote state, validate, saved plan, summary, safeguard check. Stops with exit 3 if changes need approval | 3, 5, 7 |
| `apply` | Applies the saved plan. Enables the required Google APIs and provisions the infrastructure. Needs `LSK_APPROVED_PLAN` | 6, 8 |
| `access` | Fetches kubectl credentials and checks the API. TLS verification stays on | 9 |
| `addons` | External Secrets with Workload Identity and the `gcp-secret-manager` store | 10 |
| `databases` | Grants for the seven application roles. Demo data is created by each application on first start | 11 |
| `images` | Builds and pushes the seven images, reusing any existing tag | 12 |
| `helm` | Renders values and runs `helm upgrade --install --atomic` for each application; runs the Ingress regression tests | 13, 14 |
| `dns` | Prints the seven host-to-address records; waits up to 20 minutes for public DNS to match; exits 2 if it still does not | 15, 16, 17 |
| `certs` | Waits up to 45 minutes for seven load balancer addresses and seven certificates in `Active` | 18 |
| `verify` | Public HTTPS health and readiness, shared login, authenticated demo data, frontend | 19, 20, 21 |
| `report` | Writes the acceptance report (status) to `~/.lsk-plans` | 22 |

Requirement numbers follow the handover list. Manual or missing items:

- **Cost estimate (7):** the plan does not generate one. The per-resource estimate is in `COST_72H.md`.
- **DNS records (15):** GoDaddy has no automation here. The owner creates the records; `start` prints them and waits.
- **Plan approval (8):** a human reviews `tfplan.txt`. `start` will not apply without `LSK_APPROVED_PLAN` matching its SHA-256.

## 5. Ingress and certificates

The corrections made during this deployment are in the repository, so a rebuild does not repeat them:

- GCP Ingress uses `kubernetes.io/ingress.class: "gce"`, and no `spec.ingressClassName` (`deployment/gcp/values/common.yaml`).
- The HTTP load-balancing add-on is enabled in Terraform (`infrastructure/gcp/modules/gke/main.tf`).
- Each Ingress is bound to its reserved address (`kubernetes.io/ingress.global-static-ip-name`) and to a Google-managed certificate for
  its exact host. Plain HTTP is refused (`allow-http: "false"`).
- `scripts/gcp/tests/test-ingress.sh` renders all seven releases and asserts these settings.

Details and fixes for each problem seen are in `TROUBLESHOOTING.md`.

## 6. Addresses and DNS

Reserved addresses are named `lsk-development-<app>-ingress`. Read them with:

    gcloud compute addresses list --global --filter='name~ingress' --format='table(name,address)'

After a rebuild the addresses are new. Update the seven A records at GoDaddy (TTL 300). See `REBUILD_RUNBOOK.md`.

## 7. Verification

    scripts/gcp/deploy.sh status
    scripts/gcp/verify-demo-logins.sh ~/.lsk-config/gcp-demo-password.txt

`verify-demo-logins.sh` checks, for each host: the shared sign-in and `/v2/auth/me`; an authenticated demo-data collection
(`/v2/dashboard`, or `/v2/libraries` for Knowledge); the frontend HTML; and for ERP the golden order ORD-10245.

## 8. Application endpoints and API documentation

| Application | Public base URL | OpenAPI / Swagger |
|---|---|---|
| ERP | https://erp.tech-reliant.com | https://erp.tech-reliant.com/docs |
| WMS | https://wms.tech-reliant.com | https://wms.tech-reliant.com/docs |
| TMS | https://tms.tech-reliant.com | https://tms.tech-reliant.com/docs |
| CRM | https://crm.tech-reliant.com | https://crm.tech-reliant.com/docs |
| Knowledge | https://knowledge.tech-reliant.com | https://knowledge.tech-reliant.com/docs |
| Analytics | https://analytics.tech-reliant.com | https://analytics.tech-reliant.com/docs |
| EDI | https://edi.tech-reliant.com | https://edi.tech-reliant.com/docs |

Every application has the login `ada.admin` with the shared demo password (development only). Sign-in and a sample request are in
`QUICK_START.md`, section 7.

## 9. Costs

From `COST_72H.md`: about $9.82 per day billed (about $12.22 at list) while the environment runs. 24 hours: $9.8 billed, $12.2 at
list. 72 hours: $29.5 billed, $36.7 at list. The document also gives a version with a 20% contingency: $35.4 billed, $44 at list.

## 10. Operational documents

- `QUICK_START.md`: first-time setup and daily use
- `STEP_BY_STEP_STARTUP.md` and `STEP_BY_STEP_TEARDOWN.md`: the numbered procedures to start and stop the environment
- `REBUILD_RUNBOOK.md`: recreating the environment after teardown
- `TEARDOWN_RUNBOOK.md`: backups, destruction, retained resources, billing checks
- `TROUBLESHOOTING.md`: problems met in this deployment and their fixes
- `COST_72H.md`: cost estimates and stopped-state figures
