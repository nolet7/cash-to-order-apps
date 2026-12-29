# ADR 0007: AWS deployment architecture

Status: accepted for the static implementation. No infrastructure has been provisioned.

## Context

The seven applications must run as a simulated enterprise customer environment on EKS, under rtellus-maint.com, with
application isolation, managed PostgreSQL and private networking.

## Decisions

1. One shared Application Load Balancer with host-based routing, not seven load balancers.
2. One Helm chart for all seven applications, with one values file per application and one overlay per cloud.
3. One RDS PostgreSQL instance hosting seven databases with seven roles, because the seven applications must stay
   independent and the instance is the cost unit. Production-style uses Multi-AZ.
4. EKS Pod Identity for AWS access; no IRSA annotations; no long-lived keys.
5. External DNS (GoDaddy) and ACM DNS validation. Route 53 optional, never created automatically.
6. Terraform state in S3 with native locking; separate state per environment and per cloud.
7. External Secrets Operator reads Secrets Manager; generated values are never committed.
8. Immutable image tags from git SHAs; ECR immutable tags.
9. Reserved hostnames have no certificate, route or record.

## Consequences

- Application storage remains local until the S3 adapters are written. The buckets exist but are not yet used.
- The DNS records depend on an ALB name that is known only after the ingress is created.
- Database bootstrap is a separate, approved step.
- Costs are estimates (CLOUD_COST_ESTIMATE.md) and must be verified.

## Alternatives considered

- Seven ALBs: simpler routing, roughly seven times the load balancer cost.
- One database per application instance: stronger isolation, higher cost; reserved for a production-style variant if
  approved.
- Route 53 as the primary DNS: rejected unless approved, because the domain's DNS is hosted at GoDaddy.
