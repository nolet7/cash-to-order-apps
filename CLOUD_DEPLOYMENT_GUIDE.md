# Cloud deployment guide: GCP

Nothing in this guide provisions anything by itself. Each step that creates billable resources needs approval, and the steps
are ordered so that approval happens after a reviewed plan and cost estimate.

## 0. Prerequisites (verify, do not assume)

- Terraform 1.10 or later, Helm 3.18, kubectl, the Google Cloud CLI (`gcloud`), Docker and jq. On Windows use Git Bash, or
  the PowerShell preflight for tool checks.
- An approved project. Export `LSK_GCP_PROJECT_ID` and `LSK_GCP_REGION` (default `us-central1`).
- Authenticate `gcloud` with the approved account. No service account key file is created or committed.
- Run `scripts/gcp/preflight.sh`. It stops if the active project is wrong, billing is off, or no identity is active.

## 1. Bootstrap remote state (once per project)

```bash
cd infrastructure/gcp/bootstrap
terraform init
terraform apply -var project_id=$LSK_GCP_PROJECT_ID -var state_bucket_name=lsk-tfstate-<unique-suffix>
```

This root uses local state, creates the encrypted, versioned bucket, and is the only step that uses local state. Record
the bucket name.

## 2. Configure an environment

```bash
cd infrastructure/gcp/environments/development      # or production
cp backend.hcl.example backend.hcl                  # set the bucket from step 1
cp terraform.tfvars.example terraform.tfvars        # set project_id, billing_account_id, admin_cidrs, alert_emails
```

`admin_cidrs` is required; an empty list is refused. Do not commit either file.

## 3. Plan, review, approve

```bash
scripts/gcp/deploy.sh plan
```

Read `infrastructure/gcp/environments/development/tfplan.txt` and `docs/gcp/COST_72H.md`. Request approval. The approval is
the sha256 of `tfplan.txt`, passed back as `LSK_APPROVED_PLAN`, so only the reviewed plan can be applied.

## 4. Apply (after approval)

```bash
LSK_APPROVED_PLAN=<sha256> scripts/gcp/deploy.sh start --from apply
```

Terraform runs in the pinned container (`scripts/gcp/tf.sh`). `docs/gcp/QUICK_START.md` has the full startup sequence.

Outputs go to `outputs.json` (git-ignored). Secret values are not printed.

## 5. Cluster credentials and add-ons

```bash
gcloud container clusters get-credentials lsk-development --zone us-central1-a --project $LSK_GCP_PROJECT_ID
LSK_CLUSTER=lsk-development LSK_LOCATION=us-central1-a LSK_GCP_PROJECT_ID=$LSK_GCP_PROJECT_ID \
  scripts/gcp/platform-addons.sh development
```

## 6. Database grants

```bash
LSK_GCP_PROJECT_ID=$LSK_GCP_PROJECT_ID scripts/gcp/bootstrap-databases.sh development
```

Terraform creates the databases and roles. This step sets ownership and grants and is safe to repeat.

## 7. Images

Build and push from CI (`.github/workflows/gcp-ci.yml`) or manually, tagged with the git SHA:

```bash
gcloud auth configure-docker us-central1-docker.pkg.dev
docker build -f services/erp/Dockerfile -t us-central1-docker.pkg.dev/$LSK_GCP_PROJECT_ID/lsk/erp:<git-sha> .
docker push us-central1-docker.pkg.dev/$LSK_GCP_PROJECT_ID/lsk/erp:<git-sha>
```

Artifact Registry refuses to overwrite a tag (immutable tags), so a rebuilt image needs a new SHA.

## 8. Render values and deploy

```bash
LSK_GCP_PROJECT_ID=$LSK_GCP_PROJECT_ID scripts/gcp/render-values.sh development <git-sha>
scripts/gcp/helm-deploy.sh development
```

Each release is installed atomically; a failed rollout is rolled back by Helm and the script stops.

## 9. DNS, then certificates

1. Read DNS_RECORDS_REQUIRED.md, filled from `ingress_ip_addresses` in `outputs.json`.
2. Create one A record per application at GoDaddy (Mode A). Do not change any other record.
3. Google-managed certificates are issued only after the A record resolves to the reserved IP. Check:
   `kubectl -n lsk-erp get managedcertificate erp-cert -o jsonpath='{.status.certificateStatus}'`
   Status `Active` is required for every host. Provisioning can take up to about an hour.

## 10. Verify

```bash
export LSK_SMOKE_PASSWORD=<demo password from Secret Manager: lsk-development-<app>-runtime, DEMO_PASSWORD>
scripts/gcp/smoke-test.sh tech-reliant.com
```

Do not call the deployment complete until this passes for all seven hosts and the browser checks in TEST_REPORT.md have run
against the live URLs.

## Operations

- Roll back one application: `scripts/gcp/rollback.sh <app> [revision]` (ROLLBACK_GUIDE.md).
- Labelled Cloud SQL backup before a change: `scripts/gcp/db-backup.sh development before-change`.
- Teardown: TEARDOWN_GUIDE.md. It always plans first and requires approval.
