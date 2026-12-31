# Step by step: tear down the GCP development environment

Use this when you finish a practice session and want to stop the billing. About 30 minutes, mostly waiting.
The reasons and the full detail are in `TEARDOWN_RUNBOOK.md`. To start again later, follow `STEP_BY_STEP_STARTUP.md`.

Run every command from **Git Bash** in the repository root.

    cd /c/Users/<you>/OneDrive/Documents/backup/forward-devop-eng/cash-to-order-apps
    git switch feature/gcp-deployment
    set -a; . ~/.lsk-config/gcp-environment.env; set +a

The last line loads the project settings from your protected file. Run it in each new terminal.

---

## Step 1. Check the environment is in a known state

    scripts/gcp/deploy.sh status

**Expected:** `RESULT: healthy, no failed checks`. If it reports failures, note them in your session log and continue only if
you understand them. Teardown does not depend on the health of the applications.

## Step 2. Decide whether to keep the demo data

The demo data lives in the Cloud SQL databases and on the application disks. Destroying the environment deletes both.
A new start re-creates the demo data from the seed profile, so changes you made by hand are lost.

- Nothing you need to keep: go to step 4.
- Something you need to keep: go to step 3.

## Step 3. Take a database backup (optional)

    scripts/gcp/db-backup.sh development before-teardown-$(date +%Y%m%d)

**Expected:** the command prints a backup operation and returns when the backup is complete. A backup is only useful if you can
restore it. Restoring is not automated; see `TEARDOWN_RUNBOOK.md`, section 3.

## Step 4. Create the destruction plan (nothing is deleted)

    scripts/gcp/teardown.sh plan

**Expected:** the output shows, in order:

1. The account and project being torn down, and `environment development`.
2. An inventory before teardown: one cluster, one Cloud SQL instance, load balancer rules, reserved addresses, persistent disks.
3. A data-loss list: the seven application databases and the application disks.
4. `Plan: 0 to add, 0 to change, N to destroy.` Note N.
5. `approval token: <64 hex characters>`.

If the output shows a different project than the one you intend, **stop**. The script only operates on the project in your
protected configuration file.

## Step 5. Review the destruction plan

    grep -E '^Plan:' infrastructure/gcp/environments/development/destroy.txt
    grep -E 'google_storage_bucket|google_project_iam' infrastructure/gcp/environments/development/destroy.txt

**Expected:** the first line matches step 4. The second command prints nothing. A Cloud Storage bucket or a project-level IAM
binding in the plan is not expected: stop and ask for review before continuing.

## Step 6. Decide on DNS records (GoDaddy, manual)

The seven application A records (erp, wms, tms, crm, knowledge, analytics, edi under `tech-reliant.com`) point at addresses that
will be released. Delete them now, or after step 8. Change nothing else: not MX, SPF, verification or other records.

## Step 7. Approve

Teardown needs an explicit approval for this exact plan. Only the owner gives it.

    export LSK_APPROVED_DESTROY=<the token printed in step 4>

If the plan changes (any later `teardown.sh plan`), the token changes. Use the new token and review the plan again.

## Step 8. Destroy

    scripts/gcp/teardown.sh destroy

To take a backup in the same command, add `--backup <label>`:

    scripts/gcp/teardown.sh destroy --backup before-teardown-$(date +%Y%m%d)

**Expected, in order:**

1. The token is checked. A mismatch stops the command with `does not match the reviewed destruction plan`.
2. The cluster is reached. If it cannot be reached, the command stops. Fix access with
   `scripts/gcp/reconcile-admin-cidr.sh --apply` and run step 8 again.
3. The seven ingresses are deleted, and the command waits (up to 20 minutes) until no Google load balancer remains.
4. The seven releases and the External Secrets release are removed, and the persistent volume claims are deleted.
5. Terraform destroys the infrastructure. This is the longest part, about 15 to 25 minutes.
6. A post-destroy inventory is printed.

Keep the terminal open until the command returns. Do not interrupt it. If it stops with an error, read the message first.

- Stopped before step 5 (ingress, release or volume steps): fix the cause and run step 8 again. Those steps are safe to repeat.
- Stopped during Terraform (step 5): the saved destruction plan is now out of date. Run step 4 again, approve the new token
  (step 7), and run step 8. Do not run the old token again; the command will refuse it or Terraform will.

## Step 9. Verify that billing has stopped

The post-destroy inventory should show zero for each item. Confirm with these commands:

    gcloud container clusters list --format='value(name)'
    gcloud sql instances list --format='value(name)'
    gcloud compute forwarding-rules list --global --format='value(name)'
    gcloud compute addresses list --global --format='value(name)'

**Expected:** each command prints nothing.

Then open the Google Cloud console, Billing, Reports, filter by this project, and group by service. Charges stop within a day;
the report can lag by hours.

## Step 10. Clean up local files

Teardown removes the destruction plan and the outputs of the destroyed environment. A plan summary from an earlier start
(`tfplan.txt`) may remain. It is git-ignored and out of date, so delete it:

    rm -f infrastructure/gcp/environments/development/tfplan.txt
    ls infrastructure/gcp/environments/development/ | grep -E 'tfplan|destroy|outputs' || echo "no stale plan or output files"

**Expected:** `no stale plan or output files`. Your protected files stay: `~/.lsk-config/` (settings, password file) and the
git-ignored `backend.hcl` and `terraform.tfvars`. Do not delete them; a start needs them.

## Step 11. Record the result

Note the date, the destruction plan's `N to destroy`, the total duration and any warnings in your session log. These figures
replace the estimates in `TEARDOWN_RUNBOOK.md` and `REBUILD_RUNBOOK.md`.

---

## If something goes wrong

| Symptom | Action |
|---|---|
| `LSK_APPROVED_DESTROY does not match` | Re-run step 4 and approve the new token (step 7). |
| `cannot reach the cluster` | Run `scripts/gcp/reconcile-admin-cidr.sh --apply`, then step 8. |
| `Google load balancers from ingresses still exist` | Run `gcloud compute forwarding-rules list --global`. Wait a few minutes and re-run step 8. |
| Terraform reports an error during destroy | Read it, then re-run step 8. Do not delete resources by hand unless you have read `TROUBLESHOOTING.md`. |
| Persistent disks remain | Run `kubectl get pvc -A`. Delete the listed claims, then `gcloud compute disks list` and report it. |
