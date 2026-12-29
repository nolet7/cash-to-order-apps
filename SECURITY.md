# Security: AWS deployment

## Controls in place (in code, validated statically)

- **Exposure.** Only the shared load balancer is internet-facing. EKS nodes and pods sit in private subnets. RDS is not
  publicly accessible and allows PostgreSQL only from the cluster security group. The Kubernetes API endpoint accepts only
  `admin_cidrs`; an empty list is refused by Terraform validation.
- **Transport.** HTTPS only (ACM certificate, TLS listener, HTTP redirected to HTTPS). RDS requires TLS (`rds.force_ssl`).
  S3 denies non-TLS requests.
- **Encryption at rest.** One customer managed KMS key (automatic rotation) for EKS secrets, RDS, S3, ECR and logs.
- **Identity.** No long-lived AWS keys. Pods use EKS Pod Identity, one role per application. GitHub Actions uses OIDC.
- **Secrets.** Application runtime secrets live in Secrets Manager and reach pods through External Secrets. Terraform
  generates the database and demo passwords; they are never written to Git. Terraform state is encrypted and versioned
  and holds the generated values, so state access is restricted (see below).
- **Containers.** Non-root user (10001), read-only root filesystem, no privilege escalation, all capabilities dropped,
  RuntimeDefault seccomp, no service account token mounted.
- **Network.** Default network policies: ingress only from the load balancer subnets on the application port; egress only
  DNS, the private database subnets on 5432, and HTTPS. The VPC CNI network policy agent enforces them.
- **Application.** Each application keeps its own accounts, scrypt password hashes, RS256 tokens with a 15-minute lifetime,
  role checks from the token, scoped machine credentials (read-only or read-write), an audit trail of writes, and per-caller
  rate limits. Exposure of API documentation: each application serves `/docs` and `/openapi.json` with its own login model;
  these are not separately protected at the load balancer yet (see open items).
- **Images.** ECR tags are immutable; images are scanned on push and by Trivy in CI (fails on high and critical findings
  with a fix available).
- **Costs and alarms.** AWS Budgets notify at 80 percent of actual and 100 percent of forecast spend.

## Open items (not yet in place)

- **Login rate limiting** is the per-caller API limit only. A dedicated login throttle and account lockout are not built.
- **WAF.** AWS WAF is not provisioned (optional, requires cost approval).
- **Documentation exposure.** `/docs` is reachable from the internet. Restricting it to administrator addresses needs a
  load balancer rule and is a decision for you.
- **Security headers and CORS.** The applications are same-origin and use bearer tokens. Explicit security headers at the
  load balancer are not configured.
- **Terraform state.** Holds the generated database passwords. Limit read access to the state bucket to the deployment role.
- **Secret rotation.** Documented in the runbook; the rotation job is not automated.
- **Source IP restriction** for the applications (not only the API) is not configured.
- **Container scanning** runs in CI, not as a continuous runtime scan.

## Never commit

Terraform state, `terraform.tfvars`, `backend.hcl`, plans, `outputs.json`, generated Helm values, kubeconfig files, and any
file containing a password, token or access key. `.gitignore` covers these paths.

## Demo credentials

Demo accounts use a password generated at deployment and stored in Secrets Manager (`DEMO_PASSWORD`). The documented local
password `dev-only-password` is not used in any cloud environment. Retrieve a demo password with:

```bash
aws secretsmanager get-secret-value --secret-id lsk-development/erp/runtime --query SecretString --output text | jq -r .DEMO_PASSWORD
```

## Reporting

Report suspected exposure to the environment owner before any change. Do not post credentials in tickets.
