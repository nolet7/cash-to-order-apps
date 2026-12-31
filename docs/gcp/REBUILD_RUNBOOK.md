# GCP development rebuild runbook

Purpose: recreate the development environment after a teardown, with the same applications, the same shared demo login and the
same demo data, from the repository and the protected local files. A rebuild creates new infrastructure. It does not reuse the
old cluster, databases or addresses, so the DNS records change.

## 1. Preconditions

- Branch `feature/gcp-deployment` checked out and up to date (`git pull`).
- Protected local files present (none are in the repository):
  - `~/.lsk-config/gcp-environment.env` (project and region)
  - `~/.lsk-config/gcp-demo-password.txt` (shared demo password, first line)
  - `infrastructure/gcp/environments/development/backend.hcl` and `terraform.tfvars` (git-ignored)
  - application-default credentials: `gcloud auth application-default login`
- The owner is available to approve the plan and to edit GoDaddy.
- Docker Desktop is running.

## 2. Procedure

    scripts/gcp/deploy.sh status          # expect failures: the environment is gone. Confirm nothing billable remains.
    scripts/gcp/deploy.sh start           # stops at exit 3 for plan approval
    LSK_APPROVED_PLAN=<sha256 printed> scripts/gcp/deploy.sh start --from apply
    # if start stops at exit 2, update the seven GoDaddy A records as printed, then:
    scripts/gcp/deploy.sh start --from dns
    scripts/gcp/deploy.sh verify
    scripts/gcp/deploy.sh status

`start` runs, in order: preflight, administrator address, plan, apply, cluster access, add-ons, database grants, images, Helm,
DNS, certificates, verification and the acceptance report (written to `~/.lsk-plans`, outside the repository).

What each step produces on a rebuild:

| Step | Result on a rebuild |
|---|---|
| plan | All resources to add. The plan summary is in `tfplan.txt`. Review it before approval. |
| apply | New cluster, Cloud SQL instance, networks, reserved addresses, secrets with the shared demo password, Artifact Registry. |
| access | kubectl credentials for the new cluster. Allowlist already contains the current administrator address. |
| addons | External Secrets with Workload Identity and the `gcp-secret-manager` store. |
| databases | Seven application roles and grants. Empty databases. |
| images | Images built from the commit and pushed. Reused if the tag already exists. |
| helm | Seven releases. Applications seed their `light` demo data on first start. |
| dns | Prints the new addresses. Stops with exit 2 if DNS does not match. |
| certs | Waits for seven load balancers and seven certificates to become Active. |
| verify | Public HTTPS, shared login, dashboard/demo data, frontend for all seven. |

## 3. Addresses and DNS after a rebuild

Rebuilding allocates new reserved addresses. The old A records point at released addresses until you update them.

    gcloud compute addresses list --global --filter='name~ingress' --format='table(name,address)'

Update the seven A records at GoDaddy under `tech-reliant.com` (TTL 300). Do not change any other record. `start` prints the
table, and `start --from dns` checks it again.

## 4. Public IP changes

The GKE API accepts only the administrator address. If your address changed since the last run, `start` (step `cidr`) updates the
allowlist and the local `terraform.tfvars` to a single `/32`. Run it on its own at any time:

    scripts/gcp/reconcile-admin-cidr.sh          # dry run
    scripts/gcp/reconcile-admin-cidr.sh --apply  # update the allowlist and tfvars

Never widen the allowlist to a range.

## 5. Expected differences from the previous environment

- New cluster, database instance and addresses, so new DNS answers.
- Same applications, Helm values, migrations, seed profile, shared demo login and password file.
- Data changed after the last start is not restored unless you restore a backup manually (see TEARDOWN_RUNBOOK section 3).
- Images are rebuilt if the registry was removed by the teardown. The build takes several minutes.

## 6. Recovery from a failed step

Fix the cause, then resume from that step. Completed steps are not repeated:

    scripts/gcp/deploy.sh start --from <step>

If a step cannot be resumed (for example, a failed apply that left resources half-created), do not delete state by hand. Run
`scripts/gcp/deploy.sh plan` to see what remains, and follow docs/gcp/TROUBLESHOOTING.md.

## 7. Timing

Estimates, not measured in this environment: first rebuild from nothing about 60 to 90 minutes (cluster and database about 20 to
30 minutes, images 10 to 15 minutes, certificates up to 45 minutes). A start where the cluster still exists: about 10 to 20
minutes. Record actual times in this file after the first rebuild.

## 8. Verification

    scripts/gcp/deploy.sh status           # all checks ok, RESULT: healthy
    scripts/gcp/verify-demo-logins.sh ~/.lsk-config/gcp-demo-password.txt   # 22 PASS for seven applications
