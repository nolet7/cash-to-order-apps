# Cloud deployment guide: AWS

Nothing in this guide provisions anything by itself. Each step that creates billable resources needs approval, and the
steps are ordered so that approval happens after a reviewed plan and cost estimate.

## 0. Prerequisites (verify, do not assume)

- Terraform 1.10 or later, Helm 3.18, kubectl, AWS CLI v2, Docker and jq. On Windows use Git Bash, or run the PowerShell
  preflight for tool checks.
- An approved AWS account. Export `LSK_AWS_ACCOUNT_ID` and `LSK_AWS_REGION` (default `us-east-2`).
- Run `scripts/aws/preflight.sh`. It stops if the active account is not the approved one.

## 1. Bootstrap remote state (once per account)

```bash
cd infrastructure/aws/bootstrap
terraform init && terraform apply -var state_bucket_name=lsk-tfstate-<account-id>
```

This uses local state, creates the encrypted bucket, and is the only step that uses local state. Record the bucket name.

## 2. Configure an environment

```bash
cd infrastructure/aws/environments/development      # or production
cp backend.hcl.example backend.hcl                  # set the bucket from step 1
cp terraform.tfvars.example terraform.tfvars        # set admin_cidrs, alert_emails, budget
```

Set `admin_cidrs` to the administrator's address. An empty list is refused.

## 3. Plan, review, approve

```bash
scripts/aws/tf-plan.sh development
```

Read `infrastructure/aws/environments/development/tfplan.txt` and CLOUD_COST_ESTIMATE.md. Request approval. The approval
is the sha256 of `tfplan.txt`; it is passed back as `LSK_APPROVED_PLAN`, so only the reviewed plan can be applied.

## 4. Apply (after approval)

```bash
LSK_APPROVED_PLAN=<sha256> scripts/aws/tf-apply.sh development
```

Terraform writes outputs to `outputs.json` (git-ignored). It contains sensitive values only through Secrets Manager, not in
plain output.

## 5. Cluster add-ons

```bash
aws eks update-kubeconfig --name lsk-development --region us-east-2
LSK_CLUSTER=lsk-development LSK_VPC_ID=<vpc-id> scripts/aws/platform-addons.sh
```

## 6. Databases

```bash
scripts/aws/bootstrap-databases.sh development
```

This creates the seven databases and roles and does not print passwords. It runs once and is safe to repeat.

## 7. Images

Build, scan and push from CI (`.github/workflows/aws-ci.yml`) or manually:

```bash
docker build -f services/erp/Dockerfile -t <ecr-repo>:<git-sha> .
docker push <ecr-repo>:<git-sha>
```

Use the git SHA as the tag. Tags are immutable in ECR, so a re-push of a different image under the same tag is refused.

## 8. Render values and deploy

```bash
scripts/aws/render-values.sh development <git-sha>
scripts/aws/helm-deploy.sh development
```

Each release is installed atomically. A failed rollout is rolled back by Helm and the script stops.

## 9. DNS and certificates

1. Read DNS_RECORDS_REQUIRED.md, filled from the outputs: certificate validation CNAMEs first, then the application CNAMEs
   to the shared ALB name (available once the ingresses have been created).
2. Create the records at GoDaddy (Mode A). Do not change any other record.
3. Wait for ACM to issue the certificate (`aws acm describe-certificate`).

## 10. Verify

```bash
export LSK_SMOKE_PASSWORD=<demo password from Secrets Manager: lsk-development/<app>/runtime, key DEMO_PASSWORD>
scripts/aws/smoke-test.sh rtellus-maint.com
```

Do not call the deployment complete until this passes for all seven hostnames and the browser checks in TEST_REPORT.md
have run against the live URLs.

## Operations

- Roll back one application: `scripts/aws/rollback.sh <app> [revision]` (ROLLBACK_GUIDE.md).
- Manual database snapshot: `scripts/aws/db-backup.sh development before-change`.
- Teardown: TEARDOWN_GUIDE.md. It always plans first and requires approval.
