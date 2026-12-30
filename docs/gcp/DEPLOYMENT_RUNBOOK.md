# GCP development deployment runbook

Scope: the seven standalone applications on GKE in `us-central1`, for the 72-hour development environment. No credentials, state or
identifiers beyond the public project name are written here. Local values (project, billing account, administrator address,
demo passwords) live in git-ignored files and protected folders.

## 1. Entry point

    export LSK_GCP_PROJECT_ID=<project>         # local config, not committed
    export LSK_GCP_REGION=us-central1 LSK_GCP_ZONE=us-central1-a
    scripts/gcp/deploy.sh plan                  # preflight, CIDR check, remote-state plan, safeguard check (no changes)
    scripts/gcp/deploy.sh apply                 # only with LSK_APPROVED_PLAN=<sha256 of tfplan.txt> from the reviewed plan
    scripts/gcp/deploy.sh workloads             # credentials, add-ons, DB grants, images, Helm releases, regression tests

`scripts/gcp/deploy.sh all` runs all three. Every step is idempotent and safe to re-run.

## 2. Prerequisites

- Google Cloud SDK authenticated as the project owner; application default credentials with a quota project.
- Terraform 1.10, Helm 3.18, kubectl, Docker, Python 3, curl. `jq` is required (a Python shim is acceptable for the simple paths used).
- Local, git-ignored files: `infrastructure/gcp/environments/development/backend.hcl` (state bucket and prefix) and
  `terraform.tfvars` (project, billing account, administrator CIDR, alert email). Copy the `*.example` files.
- The remote state bucket `<project>-tfstate` exists (created by `infrastructure/gcp/bootstrap`).

## 3. Administrator CIDR

The GKE API accepts only the administrator address. Home and mobile addresses change. Before any kubectl or Helm work:

    scripts/gcp/reconcile-admin-cidr.sh            # dry run: detects the IP, compares with the allowlist and tfvars
    scripts/gcp/reconcile-admin-cidr.sh --apply    # updates the live allowlist to one /32 and the local tfvars

Never widen the allowlist to a range or to 0.0.0.0/0.

## 4. Ingress: the corrections made on 2026-12-29

These are persisted in the repository so a rebuild does not repeat them.

| Symptom | Cause | Where it is fixed |
|---|---|---|
| Ingress address blank; no forwarding rules; certificates stay Provisioning | The GKE HTTP load-balancing add-on was not explicitly enabled on the cluster, so the Ingress controller did not run | `infrastructure/gcp/modules/gke/main.tf` (`addons_config.http_load_balancing.disabled = false`) |
| Controller ignores Ingresses that set only `spec.ingressClassName` | On this cluster the controller selects Ingresses by the legacy annotation | `deployment/gcp/values/common.yaml`: `kubernetes.io/ingress.class: "gce"`, `className: ""` |
| Certificate `FailedNotVisible` | No load balancer existed, so Google could not reach the host to validate it | Resolved by the two fixes above; the certificate validates once the load balancer serves the host |
| Database ownership transfer fails (`must be able to SET ROLE`) | Cloud SQL's master user is not a member of the application roles | `scripts/gcp/bootstrap-databases.sh` grants CONNECT and schema CREATE instead |
| Billing budget 403 under application default credentials | No quota project | `infrastructure/gcp/environments/development/main.tf` (`user_project_override`, `billing_project`) |
| Authorized-network timeouts after an address change | Administrator address changed | `scripts/gcp/reconcile-admin-cidr.sh` |

The AWS overlay (`deployment/aws/values/common.yaml`) is separate and is unchanged by these corrections.

Regression tests: `scripts/gcp/tests/test-ingress.sh` renders all seven releases and asserts the annotation, the absence of
`spec.ingressClassName`, the static-IP binding, HTTP refusal, the exact-host managed certificate, and the Terraform add-on setting.

## 5. Static IP addresses and DNS after a rebuild

Rebuilding creates new reserved addresses. Retrieve them, then update GoDaddy:

    terraform -chdir=infrastructure/gcp/environments/development output -json ingress_ip_addresses

Create or replace one A record per host (`erp`, `wms`, `tms`, `crm`, `knowledge`, `analytics`, `edi`) under `tech-reliant.com`,
TTL 300, pointing at the address for that host. Do not change MX, SPF, verification or any unrelated record. Managed
certificates activate after the records resolve (allow up to about an hour); check with
`kubectl get managedcertificate -A`.

## 6. Verification

- Ingress addresses: `kubectl get ingress -A`
- Forwarding rules and addresses: `gcloud compute forwarding-rules list --global` and `gcloud compute addresses list --global`
- Certificates: `kubectl get managedcertificate -A` (all seven `Active`)
- Public smoke test: `GET /healthz`, `GET /readyz`, `POST /v2/auth/login`, `GET /v2/auth/me` for each host

## 7. Troubleshooting

- **Ingress has no address after a rebuild:** confirm the HTTP load-balancing add-on (`gcloud container clusters describe`),
  confirm the Ingress carries `kubernetes.io/ingress.class: gce`, then read the events with `kubectl describe ingress <app> -n lsk-<app>`.
- **`FailedNotVisible`:** the load balancer does not serve the host yet, or DNS does not point at its address. Check the DNS
  answer from a public resolver and the Ingress address.
- **`kubectl` timeouts:** the administrator allowlist; run `reconcile-admin-cidr.sh`.
- **`kubectl` TLS error:** local TLS interception of the API endpoint. Exclude the endpoint from interception on the local
  machine; do not disable verification.
- **A Helm upgrade fails:** Helm rolls back atomically; read `helm -n lsk-<app> history <app>` and `kubectl describe pod`.
- **Pods pending:** `kubectl get events -A` shows `Insufficient cpu`; the node pool autoscales between its minimum and maximum
  (currently 2 and 2). Raising the maximum is a Terraform change.

## 8. Demo accounts and API documentation

Every application uses the login `ada.admin`, with one shared demo password for all seven applications (development only).

- The password lives in a protected local file, `~/.lsk-config/gcp-demo-password.txt` (first line, permissions 600, outside the
  repository). Override the path with `LSK_DEMO_PASSWORD_FILE`. If the file is absent, Terraform generates a random password per
  application instead.
- `scripts/gcp/deploy.sh` passes the file to Terraform as `TF_VAR_demo_password` (sensitive). The secrets module writes it to each
  `lsk-development-<app>-runtime` secret. A rebuild therefore seeds every new database with the same password.
- To change the password on a running environment: `scripts/gcp/set-demo-password.sh` (updates `app_users.password_hash` for
  `ada.admin` in each database using the application's own `hash_password`, and adds a new Secret Manager version). Then run
  `scripts/gcp/verify-demo-logins.sh <password-file> [previous-credentials-file]`. Existing users are not created, deleted or reset.
- Password policy is unchanged. The applications enforce no complexity rules, and the login request requires at least one character.

Do not paste passwords into tickets or chat.

| Application | Public base URL | OpenAPI / Swagger |
|---|---|---|
| ERP | https://erp.tech-reliant.com | https://erp.tech-reliant.com/docs |
| Warehouse Management | https://wms.tech-reliant.com | https://wms.tech-reliant.com/docs |
| Transportation Management | https://tms.tech-reliant.com | https://tms.tech-reliant.com/docs |
| CRM | https://crm.tech-reliant.com | https://crm.tech-reliant.com/docs |
| Enterprise Knowledge | https://knowledge.tech-reliant.com | https://knowledge.tech-reliant.com/docs |
| Analytics | https://analytics.tech-reliant.com | https://analytics.tech-reliant.com/docs |
| EDI | https://edi.tech-reliant.com | https://edi.tech-reliant.com/docs |

Sample authenticated requests (replace `$PW` with the password from the protected file):

    TOKEN=$(curl -s -H 'Content-Type: application/json' -d "{\"username\":\"ada.admin\",\"password\":\"$PW\"}" \
      https://erp.tech-reliant.com/v2/auth/login | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
    curl -s -H "Authorization: Bearer $TOKEN" https://erp.tech-reliant.com/v2/auth/me
    curl -s -H "Authorization: Bearer $TOKEN" "https://erp.tech-reliant.com/v2/sales-orders/ORD-10245"
    curl -s -H "Authorization: Bearer $TOKEN" "https://erp.tech-reliant.com/v2/customers?limit=5"

Seed profile: `light` (ERP holds 60 sales orders, 12 customers and 8 products).

## 9. Teardown

    scripts/gcp/teardown.sh development            # plan the destruction (nothing deleted)
    LSK_APPROVED_DESTROY=<sha256 of destroy.txt> scripts/gcp/teardown.sh development --destroy

Before teardown, delete the seven A records at GoDaddy. Remaining after destroy (see `docs/gcp/COST_72H.md`): the KMS key (no
meaningful cost; Google does not delete KMS keys), the Terraform state bucket (kept deliberately), and any on-demand Cloud SQL
backups.

## 10. Cost (72 hours)

Approximately $30 billed, up to about $37 at list prices, within the $100 target and the $300 credit. See `docs/gcp/COST_72H.md`
for per-resource figures.
