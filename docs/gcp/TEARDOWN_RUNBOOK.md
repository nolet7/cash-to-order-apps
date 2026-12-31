# GCP development teardown runbook

Purpose: stop the billable development environment completely, keeping what a future rebuild needs. Teardown is for the
development environment only. The script refuses any other environment.

## 1. What is removed, and what is kept

| Removed by `teardown.sh destroy` | Kept on purpose |
|---|---|
| GKE cluster and its nodes | GitHub repository and branch `feature/gcp-deployment` |
| Cloud SQL instance (seven databases and their demo data) | Protected local configuration (`~/.lsk-config`, `~/.lsk-plans`) |
| Reserved global static addresses | Terraform state bucket (bootstrap; under $0.01 per month) |
| Load balancers created by ingresses (removed first; verified gone) | KMS key ring and key (Google does not allow deleting them; negligible cost) |
| Persistent volume claims and their disks | GoDaddy DNS records (you delete the seven application A records by hand) |
| Secret Manager secrets created by Terraform | The GCP project and any unrelated resource |
| Networking and NAT created by Terraform | Production resources (out of scope for this script) |
| Artifact Registry repository and its images (Terraform-managed) | |
| Billing budget and other Terraform resources of the environment | Google APIs stay enabled (`disable_on_destroy = false`); they are only removed from Terraform state |

Confirm the exact list in the destruction plan before approving. The plan is the authority; this table is a guide. The development
destruction plan checked on 2026-12-29 contained 124 resources, no Cloud Storage bucket, no project-level IAM binding and no
Terraform state bucket.

## 2. Approval

Teardown is destructive and has no automatic path. The owner approves it in two steps:

1. `scripts/gcp/teardown.sh plan` creates `destroy.txt` and prints its SHA-256 token. Nothing is deleted.
2. The owner reviews the data loss list and the destruction plan, then approves the token. Only then runs `destroy`.

Teardown refuses to run `destroy` unless the token matches the reviewed plan. If the state or configuration changes after the plan,
re-run `plan` and approve the new token.

## 3. Backup options before destroy

Backups are optional but recommended if the demo data has changed since the last start.

- **Cloud SQL on-demand backup of the shared instance:** `scripts/gcp/db-backup.sh development <label>`, or add
  `--backup <label>` to the destroy command. It waits until the backup finishes.
- **Not verified:** whether on-demand backups remain after the instance is deleted in this project. Treat them as not retained
  until checked after a teardown. Automated backups are removed with the instance.
- **Restoring a backup is not automated.** Restoring would require a new instance and a manual procedure, which has not been
  tested here. A rebuild re-seeds the demo data from each application's seed profile (`light`).
- **Persistent disks hold application files**, not the database. They are deleted. Export anything you need from them first.

## 4. DNS records (GoDaddy, manual)

Delete or repoint the seven application A records at `tech-reliant.com`: erp, wms, tms, crm, knowledge, analytics, edi.
Do not change MX, SPF, verification or any other record. You can do this before or after destroy. Leaving records that point at
released addresses causes no charge, but it breaks the sites until a rebuild updates them.

## 5. Plan and destroy

    scripts/gcp/teardown.sh plan
    LSK_APPROVED_DESTROY=<token printed by plan> scripts/gcp/teardown.sh destroy [--backup <label>]

What `destroy` does, in order:

1. Refuses unless the token matches `destroy.txt` and the saved destruction plan exists.
2. Optional backup (`--backup`).
3. Confirms cluster access. If the cluster cannot be reached, it stops: load balancers could not be removed safely.
4. Deletes each application's Ingress. This removes the Google load balancers. It waits up to 20 minutes until no `k8s*`
   forwarding rules, target proxies, URL maps or backend services remain. If they remain, it stops and does not destroy the cluster.
5. Uninstalls the seven application releases and the External Secrets release, then deletes persistent volume claims.
6. Applies the saved destruction plan with Terraform.
7. Prints the post-destroy inventory.

Estimated duration: about 20 to 30 minutes. Not yet measured in this environment; record the actual time after the first teardown.

## 6. Retained resources and whether they charge

| Resource | Retained because | Charge |
|---|---|---|
| Terraform state bucket | Needed for every future plan and rebuild | Under $0.01 per month |
| KMS key ring and key | Google does not delete key rings; the key stays in the project | About $0.06 per month for the key |
| Protected local configuration | Needed for a rebuild | None |
| Cloud SQL on-demand backups (if created and kept) | Only if you created them and they survive | Small storage charge; delete them in the Cloud SQL console when no longer needed |

Anything else listed by the post-destroy inventory as a non-zero count is unexpected. Investigate it before you assume the
environment is gone.

## 7. Post-teardown billing verification

1. The post-destroy inventory must show zero clusters, zero Cloud SQL instances, zero load balancer rules, zero reserved addresses
   and zero persistent disks.
2. Confirm in the Google Cloud console: Billing, reports, filter by project, group by service. Charges should stop within
   one day; the billing export can lag by hours.
3. Confirm the reserved addresses are gone: `gcloud compute addresses list --global`.
4. Confirm no load balancer remains: `gcloud compute forwarding-rules list --global`.

## 8. Stopping without destroying

Scaling the node pool to zero and removing the Ingress objects stops most charges, but not all. The cluster control plane,
Cloud SQL and the reserved addresses keep billing. See `docs/gcp/COST_72H.md`, section 4, for the stopped-state estimates. This is
not a teardown.
