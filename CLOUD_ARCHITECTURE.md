# Cloud architecture: GCP (tech-reliant.com, GKE Standard, us-central1)

This branch deploys the seven independent applications as a simulated enterprise customer environment. It contains no
integration platform, no API gateway for cross-application calls, no AI components and no shared single sign-on. It has no
AWS infrastructure. The AWS equivalent is on `feature/aws-deployment`.

## Diagram (text)

```
Internet
  |  HTTPS 443 only (HTTP is refused by the load balancer: allow-http = false)
  v
Seven Google Cloud external Application Load Balancers, one per application (Ingress gce class)
  erp.tech-reliant.com        -> reserved IP lsk-<env>-erp-ingress        -> ManagedCertificate erp-cert
  wms.tech-reliant.com        -> reserved IP lsk-<env>-wms-ingress        -> ManagedCertificate wms-cert
  tms / crm / knowledge / analytics / edi: the same pattern
  |
  v
VPC lsk-<env>-vpc (custom subnets, REGIONAL routing, flow logs sampled)
  Nodes subnet 10.52.0.0/20 (pods 10.56.0.0/14, services 10.60.0.0/20)
  Private services range 10.64.0.0/16 (Cloud SQL private IP only)
  Cloud Router + Cloud NAT (outbound only for private nodes)
  Firewall: 130.211.0.0/22 and 35.191.0.0/16 (Google front end and health checks) to nodes on TCP 8101-8107 only
  |
  GKE Standard cluster lsk-<env>
    Dataplane V2 (NetworkPolicy enforced), Workload Identity, private nodes, CMEK for secrets
    Control plane endpoint reachable only from admin_cidrs
    namespace lsk-erp       release erp        (Deployment, Service, Ingress, ManagedCertificate, HPA, PDB, NetworkPolicy)
    namespace lsk-wms       release wms
    namespace lsk-tms       release tms
    namespace lsk-crm       release crm
    namespace lsk-knowledge release knowledge
    namespace lsk-analytics release analytics
    namespace lsk-edi       release edi
    External Secrets Operator (Workload Identity) reads Secret Manager into Kubernetes secrets
  Cloud SQL for PostgreSQL 16 (private IP, TLS required, CMEK, PITR, backups)
    one instance lsk-<env>-pg, seven databases, seven roles (<app>_app)
  Cloud Storage buckets (uniform access, public access prevention enforced, versioned, CMEK)
    lsk-<env>-knowledge, -crm-attachments, -analytics, -edi-archive, -tms-documents
  Artifact Registry repository lsk (Docker, immutable tags, 30 most recent versions kept)
  Secret Manager: one runtime secret per application, one SQL master secret
  Cloud KMS key ring and key (90-day rotation) for GKE secrets, Cloud SQL and Cloud Storage
  Billing budget (notifications only)
```

## Decisions

- **One load balancer and one reserved IP per application.** A global external IP can back only one forwarding rule, so
  seven Ingress objects cannot share one address. Each application has its own endpoint, which matches the requirement.
  The cost is seven load balancers (see CLOUD_COST_ESTIMATE.md). A shared Gateway API design would reduce that cost and is
  an option to decide before production-style use.
- **Google-managed certificates, one per exact host.** No wildcard. Issuance requires the DNS A record to point at the
  reserved IP first.
- **Workload Identity, not keys.** Each application's Kubernetes service account is bound to its own Google service
  account. The External Secrets Operator has a separate identity that reads only the application secrets.
- **Private Cloud SQL, one instance, seven databases.** Each database has its own role. Databases are never shared.
- **Terraform state** in a versioned, uniform-access Cloud Storage bucket. State is separate per environment and per cloud.
- **External DNS (Mode A)** at GoDaddy. Cloud DNS is not used and no nameserver is changed.

## Known limits (not yet built or verified)

- Cloud Monitoring alert policies beyond the budget are not provisioned.
- Artifact Registry is not encrypted with the customer-managed key (Google-managed encryption).
- Secret values are stored in Terraform state, as on AWS. The state bucket must be access-restricted.
- Nothing has been applied, so the GKE Ingress behaviour (per-application reserved IP, managed certificate issuance time)
  is unverified until a deployment runs.
