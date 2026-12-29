# GCP development planning (2026-12-29)

Status: planning only. Nothing has been applied. No project API was enabled, no budget was created, no DNS record was changed.
Identifiers (project, billing account, administrator address) are held in the git-ignored local tfvars, not in this document.

## 1. Preflight (read-only)

| Check | Result |
|---|---|
| gcloud configuration | `cash-to-order-gcp` active; account matches the approved identity |
| Application Default Credentials | Identity confirmed from its token; cloud-platform scope; quota project matches the approved project |
| Environment overrides (`GOOGLE_*`, `CLOUDSDK_*`) | None set |
| Project state | ACTIVE |
| Billing | Enabled and linked to the approved billing account (the only account visible) |
| Signed-in role on project | `roles/owner` |
| Enabled APIs | 42 enabled. **Not enabled:** `cloudkms.googleapis.com`, `billingbudgets.googleapis.com`. The development plan enables both at apply time (project change, needs approval). |
| Existing resources in project | None for the planned names: no GKE clusters, no Cloud SQL instances, no reserved addresses, no buckets, no Artifact Registry repositories, no secrets, no budgets. The only network is `default` (auto mode), which the plan does not touch. |
| Public IP vs administrator CIDR | Matches the approved `/32` |
| Corporate TLS interception | Avast web shield root. Handled by trusting the Windows root store (a PEM bundle outside the repository); verification was not disabled. |
| DNS (`tech-reliant.com`) | Nameservers unchanged (GoDaddy). No record exists for the seven application hosts. |

Blocker: **the Billing Budget API is not enabled.** Creating the budget requires enabling it first, which the apply step does.

## 2. Development plan

- Command: `terraform plan` in a scratch copy with a local, empty state (the GCS state bucket does not exist; creating it needs its own approval).
- Result: **124 to add, 0 to change, 0 to destroy.**
- **Current plan (regenerated against the remote GCS state, with the corrected budget thresholds):**
  - Plan binary SHA-256: `5add56dd7af8c0d587d86c7ebab5adebcd1cce671d9ac38be7b283851b78664b`
  - Summary SHA-256: `42fad5511a662d25982824d94ce2f3546e9ef3a37f62fab2a2873c8d940c1b52`
- The earlier plan (local empty state, budget thresholds 0.8/1.0) is superseded and must not be applied.
- Stored outside the repository (local, not committed).

**This plan must be regenerated against the real remote state before apply.** The saved binary is for review.

What it creates: a zonal GKE Standard cluster with two e2-standard-2 nodes (fixed size), private nodes, Workload Identity, Dataplane V2, a control-plane allowlist containing only the administrator address, a VPC with Cloud NAT, a private services range for Cloud SQL, one zonal Cloud SQL PostgreSQL 16 instance (`db-custom-1-3840`, 20 GB SSD, private IP only, TLS required), seven databases with seven roles, five Cloud Storage buckets, one Artifact Registry repository, eight Secret Manager secrets, one KMS key ring and key, seven reserved global IPs, seven service accounts with Workload Identity bindings, one External Secrets identity, one billing budget with email notifications.

Security review of the plan:
- Firewall source ranges: only `130.211.0.0/22` and `35.191.0.0/16` (Google front end and health checks), targeting the node tag, ports 8101–8107 only.
- Control plane: allowlist is the administrator `/32` only.
- Cloud SQL: `ipv4_enabled = false`, `ssl_mode = ENCRYPTED_ONLY`.
- Buckets: public access prevention enforced, uniform access, versioning, CMEK.
- No service account keys are created.

Deletion-sensitive items to decide before teardown:
- `google_kms_crypto_key` `prevent_destroy` has been **removed on the owner's approval**, so teardown can complete. Google does not delete KMS keys: destroy removes the key from Terraform state, the key stays in the project, and its versions can be scheduled for destruction separately. Re-add the protection before any production use, because the module is shared.
- Cloud SQL `deletion_protection = false` (development). Good for teardown.

## 3. Blockers and manual actions

1. Enable `cloudkms` and `billingbudgets` APIs (apply does this; needs approval).
2. Create the GCS state bucket (separate bootstrap approval).
3. `prevent_destroy` on the KMS key: removed on approval (see section 2).
4. After apply: create seven A records at GoDaddy (one per reserved IP; see DNS_RECORDS_REQUIRED.md). Google-managed certificates issue only after these resolve; allow up to about an hour.
5. Check CAA at GoDaddy (lookup tool here cannot query CAA).
6. Review SPF for `tech-reliant.com` with the mail owner (Microsoft 365 mail is not covered by `-all`).
7. Seven load balancers: each reserved IP requires its own forwarding rule (see section 5 for the cost effect).

## 4. Cost estimate, development, us-central1

Basis: approximate on-demand list prices as known to the author on the document date. **Not live quotes.** Verify in the Google Cloud Pricing Calculator before approval. Management fee for one zonal cluster is covered by the monthly free-tier credit, so it is shown separately.

Hourly run-rate while everything runs:

| Item | Basis | USD/h |
|---|---|---|
| GKE nodes | 2 × e2-standard-2, about $0.067 each | 0.134 |
| Node boot disks | 2 × 50 GB pd-balanced, about $0.10/GB-month | 0.014 |
| Application volumes | 7 × 5 GB standard-rwo | 0.005 |
| Cloud SQL instance | db-custom-1-3840 zonal, Enterprise, about $0.068/h | 0.068 |
| Cloud SQL storage and backups | 20 GB SSD and 7 days of backups | 0.006 |
| Load balancers | 7 forwarding rules, about $0.025/h each | 0.175 |
| Cloud NAT | one gateway plus small data processing | 0.004 |
| Artifact Registry, Cloud Storage, Secret Manager, KMS | a few GB, eight secrets, one key | 0.001 |
| Egress | assumed 2 GB over the window | 0.004 |
| **Billed run-rate** | | **about 0.41/h** |
| GKE management fee (list) | one zonal cluster, $0.10/h, covered by free-tier credit | 0.10 (credit) |

| Window | Estimated billed (credit covers management fee) | At list, including management fee |
|---|---|---|
| 8 hours | $3.3 | $4.1 |
| 24 hours | $9.8 | $12.2 |
| **72 hours** | **$29.6** | **$36.8** |
| 7 days (168 h) | $69 | $86 |
| 30 days (720 h) | $296 | $368 |

The 72-hour target is $100 of credit. Estimated consumption is about $30 (up to $37 at list), which leaves margin. A seven-day run would approach $100 of credit.

Provisioning and teardown: provisioning is a few minutes of resource creation (no separate charge); teardown releases compute immediately.

## 5. Cost-optimised alternatives (presented, not implemented)

| Option | Saving over 72 h | Trade-off |
|---|---|---|
| One shared Gateway API load balancer instead of seven | about $10.80 | Chart and Ingress redesign; a Gateway/HTTPRoute model per application. Keeps one IP instead of seven. |
| Node disks at 30 GB instead of 50 GB | about $0.40 | Minimal; check image and log space. |
| Keep 2 nodes (current) | baseline | Two e2-standard-2 nodes (16 GB total) fit the requested pods with headroom; one e2-medium would not. |

Resource fit check (requests, two replicas): roughly 6.5 GB requested by applications and system pods. Two e2-standard-2 nodes provide about 12–13 GB allocatable. Sizing is therefore not the cost problem; the load balancers are.

## 6. Cost that continues when workloads are stopped

| State | Continuing charge |
|---|---|
| Cluster and nodes running, no traffic | about $0.27/h (nodes, Cloud SQL, load balancers, NAT) |
| Nodes resized to zero, Ingress deleted (load balancers removed), Cloud SQL stopped | storage and backups only, about $0.01/h |
| Cloud SQL stopped | storage stays billable; the stopped state's automatic-restart behaviour must be confirmed in current Cloud SQL documentation before relying on it |

Suspend procedure (presented, not run): delete the Ingress objects (removes load balancers), scale the node pool to zero, stop Cloud SQL (activation policy `NEVER`). Full destroy is the only way to stop all charges.

## 7. Budget alerts (proposed, not created)

- Billing budget: **$100 for the development project**, with notifications at **25% ($25), 50% ($50) and 100% ($100)** of actual spend, to the owner's address.
- Budget alerts do not stop spending. Cloud Billing budgets are notifications, not limits.
- Creating the budget requires the Billing Budget API, which is currently disabled; apply enables it.

## 8. Security findings

- Public exposure: none beyond the seven HTTPS load balancers (HTTP refused by `allow-http = false`).
- Node pool has private nodes; Cloud SQL has no public address.
- Workload identities have no keys; the application identity reaches only its own bucket.
- Residual risks: Terraform state will hold generated database and demo passwords (restrict the state bucket); the control plane endpoint is reachable only from the administrator address, so CI would need an allowlisted runner.

## 9. Application deployment sequence (after approval)

1. Create the state bucket (bootstrap approval).
2. Regenerate the development plan against remote state; review; approve.
3. Apply (enables APIs, creates the cluster, database, buckets, IPs).
4. Cluster credentials; platform add-ons (External Secrets operator, ClusterSecretStore).
5. Database grants (`bootstrap-databases.sh`).
6. Build and push seven images to Artifact Registry, tagged with the git SHA.
7. Render values; Helm deploy (`helm-deploy.sh`).
8. Create the seven A records at GoDaddy; wait for certificates to become Active.
9. Smoke tests (`smoke-test.sh`) and API checks; record the successful-deployment timestamp.

## 10. Rollback, recovery and teardown

- Rollback one application: `scripts/gcp/rollback.sh <app> [revision]`.
- Database: labelled backup before changes (`scripts/gcp/db-backup.sh`); restore by point-in-time clone (`docs/gcp/RESTORE.md`).
- Teardown: `scripts/gcp/teardown.sh development` plans destruction; destruction needs the approval hash of the reviewed destroy plan. The KMS `prevent_destroy` blocker has been removed.
- Leftovers after destroy:
  - **KMS key ring:** Google does not delete key rings. It remains with no meaningful charge.
  - **KMS key:** Google does not delete keys either. Terraform removes it from state only. Key versions can be scheduled for destruction (the minimum scheduled delay is set by Google), and the key then stays as a disabled object. Cost is about $0.06 per key per month, so about $0.00 per day for a 72-hour environment.
  - **Cloud SQL automated backups:** removed with the instance; any on-demand backup stays until deleted (small storage charge).
  - **Secret Manager secrets:** removed by destroy.
  - **Cloud Storage buckets:** destroy fails while they hold objects unless the objects are removed first (`force_destroy = false`).
  - **Terraform state bucket:** kept on purpose; it is not in the environment's state and is not destroyed by teardown. Storage charge is negligible.
  - **Reserved IP addresses:** released by destroy; verify none remain.
- Production: the KMS key and key ring use `modules/kms-protected` with literal `prevent_destroy = true`. A destroy that touches them is blocked by `scripts/gcp/check-production-safeguards.sh` unless the owner authorises that exact plan. Verify with the checklist in TEARDOWN_GUIDE.md.

## 11. Approval requested

Approve the development plan above, the APIs it enables, and the budget. Separately approve: the state bucket bootstrap, the `prevent_destroy` change, and the DNS records to be created by the owner.
