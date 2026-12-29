# GCP development: resource-level cost estimate (72-hour operation)

Date: 2026-12-29. Region: us-central1, zone us-central1-a. Basis: current Terraform configuration (`infrastructure/gcp/environments/development`)
and the remote-state plan recorded in `docs/gcp/PLANNING.md`.

**These are estimates from published list prices as known to the author, not live quotes.** I could not retrieve live pricing from this
environment. Verify every line in the Google Cloud Pricing Calculator before approval. Some Cloud SQL and Cloud NAT rates are approximate and
are marked as such below.

Assumptions: 730 hours a month; on-demand; no committed-use discounts; egress 1 GB; NAT data processed 5 GB; logs within the 50 GB free
allowance; one zonal GKE cluster, so its management fee is covered by the monthly free-tier credit.

## 1. Hourly and daily cost while everything runs

| Resource (Terraform) | Basis | USD per hour | USD per day |
|---|---|---|---|
| GKE management fee | zonal Standard cluster, $0.10 per hour, covered by the free-tier credit | 0.0000 (billed) / 0.1000 (list) | 0.00 / 2.40 (list) |
| GKE worker nodes | 2 x e2-standard-2 on demand, about $0.067 each (fixed size: minimum 2, maximum 2) | 0.1340 | 3.22 |
| Node boot disks | 2 x 50 GB pd-balanced at about $0.10 per GB-month | 0.0137 | 0.33 |
| Application volumes | 7 x 5 GB standard (pd-balanced) at about $0.10 per GB-month | 0.0048 | 0.12 |
| Cloud SQL instance | db-custom-1-3840, zonal, Enterprise edition: about $0.068 per hour (approximate) | 0.0680 | 1.63 |
| Cloud SQL storage | 20 GB SSD at about $0.17 per GB-month | 0.0047 | 0.11 |
| Cloud SQL backups | 7-day retention on about 20 GB (approximate) | 0.0022 | 0.05 |
| Load balancers | 7 external Application Load Balancer forwarding rules, about $0.025 per hour each | 0.1750 | 4.20 |
| Load balancer data | minimal at development volume | 0.0003 | 0.01 |
| Cloud NAT | one gateway, about $0.0044 per hour (approximate) | 0.0044 | 0.11 |
| Cloud NAT data | about 5 GB at $0.045 per GB | 0.0003 | 0.01 |
| Reserved global IPs | 7 addresses, in use by load balancers | 0.0000 | 0.00 |
| Artifact Registry | 7 images, about 2 GB at $0.10 per GB-month | 0.0003 | 0.01 |
| Cloud Storage | 5 development buckets plus the state bucket, under 2 GB at $0.02 per GB-month | 0.0001 | 0.00 |
| Secret Manager | 8 secrets at $0.06 per secret-month, plus access operations | 0.0007 | 0.02 |
| Cloud KMS | one key at $0.06 per month, plus operations | 0.0001 | 0.00 |
| Logging and monitoring | GKE system and workload logs within the 50 GB free allowance | 0.0000 | 0.00 |
| Billing budget | notifications only | 0.0000 | 0.00 |
| Egress | about 1 GB at about $0.12 per GB | 0.0017 | 0.04 |
| **Total (billed, credit covers management fee)** | | **about 0.409** | **about 9.82** |
| Total at list, including management fee | | about 0.509 | about 12.22 |

## 2. Window totals

| Window | Billed (credit covers management fee) | At list (with management fee) | Within GCP target ($100)? |
|---|---|---|---|
| 8 hours | $3.3 | $4.1 | yes |
| 24 hours | $9.8 | $12.2 | yes |
| **72 hours** | **$29.5** | **$36.7** | **yes** |
| 7 days (168 h) | $68.7 | $85.5 | yes at billed rates; at list, close to target |
| 30 days (720 h) | $294 | $367 | no |

72-hour estimate with a 20% contingency for pricing uncertainty and the approximate Cloud SQL and NAT rates: about $35.4 billed, about $44 at list.
Both are within the $100 target, and well within the $300 available credit.

## 3. Provisioning and teardown overhead

- **Provisioning:** the GKE cluster and node pool take roughly 10 to 15 minutes; Cloud SQL takes several minutes. Assume one additional hour of the
  run-rate for creation and verification: about $0.41.
- **Google-managed certificates:** issued at no extra charge; they can take up to about an hour to become active after DNS resolves.
- **Teardown:** destroying the environment stops node, database and load balancer charges. Assume one additional hour of run-rate: about $0.41.

## 4. Stopped states

| State | USD per hour | USD per day |
|---|---|---|
| Applications stopped, Ingress removed, nodes at zero, Cloud SQL stopped (storage and backups still billed) | about 0.012 | about 0.28 |
| Applications stopped, Ingress kept (load balancers billed), nodes at zero, Cloud SQL running | about 0.259 | about 6.22 |
| Everything running | about 0.409 | about 9.82 |

Charges that continue while applications are stopped unless removed: the seven load balancers ($4.20/day) if their Ingress objects remain, the Cloud
SQL instance and storage ($1.74/day), and the NAT gateway. Deleting the Ingress objects removes the load balancers. Stopping Cloud SQL removes the
instance charge but not storage. The management fee is covered by credit while the cluster exists.

## 5. Residual costs after teardown (if not removed)

| Item | Cost | How to avoid |
|---|---|---|
| Cloud SQL on-demand backups | small storage charge | delete them; automated backups are removed with the instance |
| Cloud KMS key and key ring | about $0.06 per month for the key; the key ring cannot be deleted | none needed; cost is negligible (see limitation below) |
| Secret Manager secrets | removed by destroy | none needed |
| Reserved global IPs | about $0.01 per hour each if left unattached | confirm all seven are released |
| Terraform state bucket | under $0.01 per month | kept on purpose; not part of teardown |
| Artifact Registry images | about $0.10 per GB-month | delete the repository if no longer needed |

**KMS limitation (documented):** Google Cloud does not delete KMS key rings or keys. A destroy removes the key from Terraform state; the key
stays in the project with negligible cost, and its versions can be scheduled for destruction. This is an accepted limitation for the
development environment.

## 6. Budget alerts

- Billing budget $100 (development project), notifications at 25% ($25), 50% ($50) and 100% ($100) of actual spend, to the owner's address.
- Budgets send notifications. They do not stop spending.
- The budget counts all billed spend for the project, which is the development environment only.

## 7. Cost optimization options (not applied; the architecture is preserved)

| Option | Saving for 72 hours | Trade-off |
|---|---|---|
| One shared Gateway API load balancer instead of seven | about $10.80 | Requires a chart and Ingress redesign; keeps one address instead of seven |
| Node boot disks at 30 GB | about $0.40 | Check image and log space on the nodes |
| Keep two e2-standard-2 nodes | baseline | One e2-medium would not fit the requested pods |

No option is needed to meet the target or the credit. The architecture is kept as designed.
