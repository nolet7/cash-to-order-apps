# Step by step: start the GCP development environment again

Use this to bring the seven applications back after a teardown (or for the first time). The same procedure rebuilds the
environment from the repository, so the applications, the shared demo login and the seed demo data come back the same way.
Reasons and detail are in `REBUILD_RUNBOOK.md`. Estimated time: 60 to 90 minutes from nothing, 10 to 20 minutes if the
cluster still exists. These figures are estimates, not measurements yet.

Run every command from **Git Bash** in the repository root.

    cd /c/Users/<you>/OneDrive/Documents/backup/forward-devop-eng/cash-to-order-apps
    git switch feature/gcp-deployment
    git pull --ff-only
    set -a; . ~/.lsk-config/gcp-environment.env; set +a

The last line loads the project settings from your protected file. Run it in each new terminal.

---

## Step 1. Check the protected files and tools

Nothing secret is in the repository. These files must exist on this machine (they survive a teardown):

    for f in ~/.lsk-config/gcp-environment.env ~/.lsk-config/gcp-demo-password.txt \
             infrastructure/gcp/environments/development/backend.hcl \
             infrastructure/gcp/environments/development/terraform.tfvars \
             ~/AppData/Roaming/gcloud/application_default_credentials.json; do
      [[ -f "$f" ]] && echo "ok       $f" || echo "MISSING  $f"
    done
    for t in docker kubectl helm gcloud jq python3 curl; do command -v "$t" >/dev/null && echo "ok       $t" || echo "MISSING  $t"; done

**Expected:** every line starts with `ok`. Fix any `MISSING` line before continuing:

- `application_default_credentials.json` missing: run `gcloud auth application-default login` (it opens a browser).
- `backend.hcl` or `terraform.tfvars` missing: copy the `.example` file in the same folder and fill it in.
- Docker: start Docker Desktop and wait until it says it is running.

## Step 2. Check the Google account and project

    gcloud auth list --filter=status:ACTIVE --format='value(account)'
    gcloud config get-value project

**Expected:** an active account, and the project printed equals `LSK_GCP_PROJECT_ID` in your protected file. If not:

    gcloud config set project "$LSK_GCP_PROJECT_ID"

## Step 3. Start: plan and stop for approval

    scripts/gcp/deploy.sh start

This runs preflight, the administrator-address check, and the plan. It then stops with exit code 3 and prints:

    approve with: LSK_APPROVED_PLAN=<64 hex characters> scripts/gcp/deploy.sh start --from apply

**Expected after a teardown:** the plan shows resources to add and none to destroy. The last summary line is like
`Plan: N to add, 0 to change, 0 to destroy`.

Check it:

    grep -E '^Plan:' infrastructure/gcp/environments/development/tfplan.txt

Read `tfplan.txt` if you want the details. Do not approve a plan that destroys anything when you expected a start.

## Step 4. Approve and apply

Copy the token printed in step 3 and run:

    LSK_APPROVED_PLAN=<token from step 3> scripts/gcp/deploy.sh start --from apply

This applies the reviewed plan (about 25 to 35 minutes: cluster, database, networks, addresses, secrets, registry) and then
continues automatically through these steps:

| Step | What you see |
|---|---|
| `access` | Cluster credentials fetched; a kubectl check passes |
| `addons` | External Secrets installed |
| `databases` | Seven database roles and grants applied |
| `images` | Seven images built and pushed (about 10 to 15 minutes; skipped if the tag exists) |
| `helm` | Seven releases deployed; regression tests pass |
| `dns` | Prints the seven host-to-address records (see step 5) |
| `certs` | Waits for the load balancers and certificates (see step 6) |
| `verify` | Public HTTPS and shared login checks |
| `report` | Acceptance report written to `~/.lsk-plans` |

The run stops early only at a step that needs you, with exit code 2 (DNS) or a message that names the step to resume.

## Step 5. DNS (only if the run stops at `dns` with exit code 2)

After a rebuild the addresses are new. The old A records point at released addresses, so the run stops and prints the table.
Get the table any time with:

    gcloud compute addresses list --global --filter='name~ingress' --format='table(name,address)'

At GoDaddy, under `tech-reliant.com`, set the A record for each host to its address (TTL 300):

| Host | Address from the table |
|---|---|
| erp | `lsk-development-erp-ingress` |
| wms | `lsk-development-wms-ingress` |
| tms | `lsk-development-tms-ingress` |
| crm | `lsk-development-crm-ingress` |
| knowledge | `lsk-development-knowledge-ingress` |
| analytics | `lsk-development-analytics-ingress` |
| edi | `lsk-development-edi-ingress` |

Change only these seven records. Do not change MX, SPF, verification or other records.

Then resume:

    scripts/gcp/deploy.sh start --from dns

The step waits up to 20 minutes for public DNS to match. Public DNS is checked against 8.8.8.8.

## Step 6. Certificates and load balancers (automatic, up to 45 minutes)

The `certs` step waits until all seven ingresses have an address and all seven Google-managed certificates show `Active`.
Certificates only activate after DNS points at the right address, so step 5 must be finished first.

If the step stops with `certificates not all Active`:

    kubectl get managedcertificate -A

Wait a few minutes and resume with `scripts/gcp/deploy.sh start --from certs`. If it still fails after about an hour, see
`TROUBLESHOOTING.md`, the certificate sections.

## Step 7. Verify the environment

    scripts/gcp/deploy.sh verify

**Expected:** `22` lines beginning `PASS` (seven sign-ins, seven demo-data checks, seven frontend checks, and the ERP golden
order), then `all demo login checks passed`.

    scripts/gcp/deploy.sh status

**Expected:** `RESULT: healthy, no failed checks`.

## Step 8. Give the sign-in details to the people who need them

The shared login is `ada.admin` on all seven applications. The password is in `~/.lsk-config/gcp-demo-password.txt`. Do not paste
it into tickets or chat. The public addresses and API documentation are in `DEPLOYMENT_RUNBOOK.md`, section 8.

## Step 9. Record the result

Note the date, the start time, the time when apply finished, the time when the run completed, and any step that needed a resume.
These figures replace the estimates above.

---

## Resuming and recovering

- **Any step fails:** fix the cause, then run `scripts/gcp/deploy.sh start --from <step>`. Steps before it are not repeated.
  Steps: `preflight cidr plan apply access addons databases images helm dns certs verify report`.
- **The apply itself fails:** Terraform leaves the completed resources in state. Run `scripts/gcp/deploy.sh plan`. Approve the new
  token it prints, then `start --from apply`. Do not change state by hand.
- **Status shows failures:** run `scripts/gcp/deploy.sh status --drift` to check whether the configuration and the deployed
  environment still match.
- **The administrator address changed:** `scripts/gcp/reconcile-admin-cidr.sh --apply`. It is also part of `start`.
