# ADR 0008: GCP deployment architecture

Status: accepted for the static implementation. No infrastructure has been provisioned.

## Context

The seven applications must run as a simulated enterprise customer environment on GKE under tech-reliant.com, with application
isolation, managed PostgreSQL, private networking and HTTPS per application. The AWS equivalent is on `feature/aws-deployment`.

## Decisions

1. One external Application Load Balancer and one reserved global IP per application (through one Ingress per application).
   A global IP can back only one forwarding rule, so seven Ingresses cannot share one address.
2. One Helm chart for all seven applications, shared with the AWS branch, with one values file per application and one overlay
   per cloud. The chart adds Google-managed certificates and the Workload Identity annotation on this branch.
3. One Cloud SQL PostgreSQL instance hosting seven databases with seven roles. Production-style uses a regional (high
   availability) instance.
4. Workload Identity for GCP access. No service account keys.
5. External DNS (GoDaddy) and Google-managed certificates validated through the load balancer. Cloud DNS is not used.
6. Terraform state in Cloud Storage; separate state per environment and per cloud.
7. External Secrets Operator reads Secret Manager; generated values are never committed.
8. Immutable image tags from git SHAs; Artifact Registry immutable tags enabled.
9. Reserved hostnames have no certificate, route or record.
10. The `google-beta` provider is used only for the service agent identities needed by Cloud KMS grants.

## Consequences

- Seven load balancers cost more than one (CLOUD_COST_ESTIMATE.md). A Gateway API design with one shared load balancer is an
  option to decide before production-style use.
- Certificate issuance depends on the A records resolving first, so the deployment order is fixed (DNS_RECORDS_REQUIRED.md).
- Secret values are in Terraform state; the state bucket must be access-restricted.
- Costs are estimates and must be verified.

## Alternatives considered

- One shared load balancer through Gateway API: fewer load balancers and one IP, but a new chart design. Deferred.
- Cloud DNS as the primary DNS: rejected unless approved, because the domain's DNS is hosted at GoDaddy.
- Autopilot: simpler operations; not chosen because the Standard cluster's node controls and Dataplane V2 policy were preferred
  for this reference environment.
