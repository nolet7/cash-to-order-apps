# Security: GCP deployment

## Controls in place (in code, validated statically)

- **Exposure.** Only the seven load balancers are internet-facing, and they accept HTTPS only. GKE nodes have no public IP
  addresses (private nodes). Cloud SQL has no public IP (`ipv4_enabled = false`). The Kubernetes API accepts only
  `admin_cidrs`; an empty list is refused by Terraform validation.
- **Firewall.** The VPC allows ingress to the nodes only from the Google front end and health check ranges
  (130.211.0.0/22, 35.191.0.0/16) on TCP 8101-8107. Everything else is denied by default.
- **Transport.** HTTPS only, with Google-managed certificates. Cloud SQL requires encrypted connections (`ENCRYPTED_ONLY`).
  Cloud Storage has public access prevention enforced.
- **Encryption at rest.** One customer-managed key (rotates every 90 days) for GKE secrets, Cloud SQL and Cloud Storage.
  Artifact Registry and Secret Manager use Google-managed encryption (open item below).
- **Identity.** No service account keys are created. Pods use Workload Identity, one Google service account per application.
  GitHub Actions uses Workload Identity Federation. Each application's identity can reach only its own bucket.
- **Secrets.** Application runtime secrets live in Secret Manager and reach pods through the External Secrets Operator. The
  External Secrets identity can read only the application secrets. Terraform generates database and demo passwords; they are
  never written to Git.
- **Containers.** Non-root user (10001), read-only root filesystem, no privilege escalation, all capabilities dropped,
  RuntimeDefault seccomp, no service account token mounted.
- **Network.** Default NetworkPolicies: ingress only from the Google front end ranges on the application port; egress only DNS,
  the Cloud SQL private range on 5432, and HTTPS. GKE Dataplane V2 enforces them.
- **Nodes.** Shielded nodes with secure boot and integrity monitoring; legacy metadata endpoints disabled; GKE metadata
  server for Workload Identity.
- **Application.** Each application keeps its own accounts, scrypt password hashes, RS256 tokens with a 900-second lifetime,
  role checks from the token, scoped machine credentials, an audit trail of writes, and per-caller rate limits.
  `/docs`, `/openapi.json` and `/metrics` are reachable from the internet in this branch (see open items).
- **Images.** Artifact Registry repository with immutable tags. Images are scanned by Trivy in CI and fail on high and critical
  findings with a fix available.
- **Costs.** A billing budget notifies at 80 percent of actual and 100 percent of forecast spend.

## Open items (not yet in place)

- **Login rate limiting** is the per-caller API limit only. A dedicated login throttle and account lockout are not built.
- **Cloud Armor (WAF)** is not provisioned. It is optional and needs cost approval.
- **Documentation and metrics exposure.** `/docs` and `/metrics` are reachable from the internet. Restricting them needs a
  load balancer rule or a Cloud Armor policy and is a decision for the owner.
- **Security headers and CORS.** The applications are same-origin and use bearer tokens. Explicit security headers are not
  configured at the load balancer.
- **Artifact Registry and Secret Manager** use Google-managed keys rather than the customer-managed key.
- **Terraform state** holds the generated passwords. Restrict read access to the state bucket to the deployment identity.
- **Secret rotation** is documented in the runbook; the rotation job is not automated.
- **Cloud Monitoring alerting** beyond the budget is not provisioned.

## Never commit

Terraform state, `terraform.tfvars`, `backend.hcl`, plans, `outputs.json`, generated Helm values, kubeconfig files, service
account key files, and any file containing a password, token or key. `.gitignore` covers these paths.

## Demo credentials

Demo accounts use a password generated at deployment and stored in Secret Manager (`DEMO_PASSWORD` in
`lsk-<env>-<app>-runtime`). The documented local password is not used in any cloud environment. Retrieve one with:

```bash
gcloud secrets versions access latest --secret=lsk-development-erp-runtime --project=$LSK_GCP_PROJECT_ID | jq -r .DEMO_PASSWORD
```

## Reporting

Report suspected exposure to the environment owner before any change. Do not post credentials in tickets.
