# Cloud architecture: AWS (rtellus-maint.com, Amazon EKS, us-east-2)

This branch deploys the seven independent applications as a simulated enterprise customer environment. It contains no
integration platform, no API gateway for cross-application calls, no AI components and no shared single sign-on.

## Diagram (text)

```
Internet
  |  HTTPS 443 (HTTP 80 redirects to 443)
  v
Application Load Balancer (one, shared, host-based rules; ACM certificate for the seven exact hostnames)
  |  erp.* | wms.* | tms.* | crm.* | knowledge.* | analytics.* | edi.*   (rtellus-maint.com)
  v
VPC 10.42.0.0/16
  Public subnets (10.42.0.0/24, 10.42.1.0/24): load balancer, NAT gateway
  Private subnets (10.42.10.0/24, 10.42.11.0/24): EKS nodes and pods, RDS PostgreSQL (not public)
    EKS cluster lsk-<env>
      namespace lsk-erp       release erp        (Deployment, Service, Ingress, HPA, PDB, NetworkPolicy)
      namespace lsk-wms       release wms
      namespace lsk-tms       release tms
      namespace lsk-crm       release crm
      namespace lsk-knowledge release knowledge
      namespace lsk-analytics release analytics
      namespace lsk-edi       release edi
    Add-ons: AWS Load Balancer Controller, External Secrets Operator, metrics-server, EKS Pod Identity agent, VPC CNI
             with the network policy agent enabled.
  RDS PostgreSQL 16 (encrypted with KMS, TLS required, one instance, seven databases, seven roles)
  S3 buckets (KMS-encrypted, versioned, public access blocked): knowledge, crm-attachments, analytics,
                                                              edi-archive, tms-documents
  ECR repositories lsk/<app> (immutable tags, scan on push)
  Secrets Manager: one runtime secret per application, one RDS master secret (bootstrap only)
  KMS key for EKS secrets, RDS, S3, ECR and logs
  AWS Budgets (monthly, alerts)
```

## Decisions

- **One shared ALB** with host-based routing, grouped by the Load Balancer Controller (`group.name`). Seven separate load
  balancers would multiply cost without a technical requirement.
- **Application-owned databases** on one RDS instance, each with its own role and least-privilege grants. The development
  profile uses one instance; the production-style profile uses Multi-AZ. Databases are never shared between applications.
- **Pod Identity**, not long-lived keys. Each application's service account is associated with its own IAM role. Only the
  applications with a bucket get any S3 permission, and only for their own bucket.
- **External DNS (Mode A)** by default. Records are created by hand at GoDaddy from DNS_RECORDS_REQUIRED.md.
- **Reserved subdomains** (portal, ai, api, auth, mcp, monitoring, developer) have no certificate SAN, no ingress and no
  record.
- **Terraform state** in an encrypted, versioned S3 bucket with native locking. Development and production state are
  separate keys. AWS and GCP never share state.
- **Immutable image tags** (git SHA). A digest can be pinned in the values file.

## What is not implemented yet

- The applications keep their current local storage. The S3 buckets are provisioned, but the applications do not yet read
  from S3; the MinIO-compatible adapter and the S3 adapter are open work (see IMPLEMENTATION_STATUS.md).
- The databases for the seven applications are created by `scripts/aws/bootstrap-databases.sh`, which has not been run.
- No cloud resource has been created. Everything here is validated statically only.
