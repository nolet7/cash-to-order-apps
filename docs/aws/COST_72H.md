# AWS development: resource-level cost estimate (72-hour operation)

Date: 2026-12-29. Region: us-east-2. Basis: current Terraform configuration (`infrastructure/aws/environments/development`) and the
regenerated plan checksum recorded in `docs/aws/PLANNING.md`.

**These are estimates from published on-demand list prices as known to the author, not live quotes.** I could not retrieve
live pricing from this environment. us-east-2 prices are assumed equal to the us-east-1 list prices for these services. Verify every
line in the AWS Pricing Calculator (region us-east-2) before approval.

Assumptions: 730 hours a month; on-demand; no savings plans; data transfer out 1 GB; NAT data processed 5 GB; load balancer
capacity 1 LCU; EKS audit and API logs about 1 GB over the window; no Route 53 (Mode A, DNS at the external provider).

## 1. Hourly and daily cost while everything runs

| Resource (Terraform) | Basis | USD per hour | USD per day |
|---|---|---|---|
| EKS control plane | Standard cluster, $0.10 per hour | 0.1000 | 2.40 |
| Worker nodes | 2 x t3.large on demand, $0.0832 each (desired 2, minimum 2, maximum 4) | 0.1664 | 3.99 |
| RDS PostgreSQL | db.t4g.small, single-AZ, $0.032 per hour | 0.0320 | 0.77 |
| RDS storage | 20 GB gp3 at $0.115 per GB-month | 0.0032 | 0.08 |
| RDS backups | 1-day automated retention, within the free allocation | 0.0000 | 0.00 |
| RDS Performance Insights | 7-day free retention | 0.0000 | 0.00 |
| NAT gateway (single) | $0.045 per hour | 0.0450 | 1.08 |
| NAT data processing | about 5 GB over the window, $0.045 per GB | 0.0003 | 0.01 |
| Application load balancer | created by the controller, $0.0225 per hour + about 1 LCU ($0.008) | 0.0305 | 0.73 |
| Public IPv4 addresses | NAT elastic IP + 2 ALB addresses, $0.005 each | 0.0150 | 0.36 |
| Node volumes (EBS gp3) | 2 x 20 GB at $0.08 per GB-month | 0.0044 | 0.11 |
| Application volumes (EBS gp3) | 7 x 5 GB claims at $0.08 per GB-month | 0.0038 | 0.09 |
| Container registry (ECR) | 7 repositories, about 2 GB at $0.10 per GB-month | 0.0003 | 0.01 |
| Object storage (S3) | 5 development buckets, under 1 GB at $0.023 per GB-month | 0.0001 | 0.00 |
| Terraform state bucket (S3) | under 1 MB | 0.0000 | 0.00 |
| Secrets Manager | 8 secrets at $0.40 per month | 0.0044 | 0.11 |
| KMS | 1 customer managed key at $1.00 per month | 0.0014 | 0.03 |
| EKS control-plane logs | API, audit and authenticator logs ingested at about $0.50 per GB (about 1 GB) | 0.0007 | 0.02 |
| Budgets | first two budgets free | 0.0000 | 0.00 |
| ACM certificate | public certificate | 0.0000 | 0.00 |
| Data transfer out | 1 GB at about $0.09 per GB (first 100 GB tier) | 0.0001 | 0.00 |
| **Total** | | **about 0.407** | **about 9.77** |

## 2. Window totals

| Window | Estimated cost | Within AWS target ($75)? |
|---|---|---|
| 8 hours | $3.3 | yes |
| 24 hours | $9.8 | yes |
| **72 hours** | **$29.6** | **yes (margin $45)** |
| 7 days (168 h) | $68.4 | yes, at the limit |
| 30 days (720 h) | $293 | no |

72-hour estimate with a 20% contingency for pricing uncertainty and extra log volume: about $35.5. Still within $75.

## 3. Provisioning and teardown overhead

- **Provisioning:** the EKS cluster and node group take roughly 20 to 30 minutes, and billing starts when resources exist. Assume one
  additional hour of the full run-rate for creation and verification: about $0.41 (included in the contingency).
- **Teardown:** destroying the environment stops compute and the control plane when the cluster is deleted. Expect about one
  additional hour of run-rate during teardown: about $0.41.
- **Application image builds:** run on the operator's machine or CI; no AWS compute cost. Image storage is counted above.

## 4. Stopped states

| State | USD per hour | USD per day |
|---|---|---|
| Applications stopped, cluster and database kept (nodes scaled to zero, load balancer removed) | about 0.234 | about 5.61 |
| Everything running | about 0.407 | about 9.77 |

Charges that continue while applications are stopped, unless the resource is removed: the EKS control plane ($2.40/day), the NAT
gateway and its address ($1.44/day), the database instance and storage ($0.85/day), and the secrets and key. The NAT gateway and
the control plane are the largest; the only way to stop them is destroy.

## 5. Residual costs after teardown (if not removed)

| Item | Cost | How to avoid |
|---|---|---|
| RDS final snapshot (about 20 GB) | about $1.90 per month | delete the snapshot after confirming it is not needed |
| Secrets Manager secrets in the 30-day recovery window | about $3.20 per month, prorated | wait out the window or force deletion where permitted |
| KMS key in its deletion window | about $1.00 per month, prorated | key deletion is scheduled; cost stops at deletion |
| EKS control-plane log group (no retention set by Terraform) | storage $0.03 per GB-month, about $0.00 at this volume | delete the log group |
| S3 state bucket | under $0.01 per month | retained on purpose; not part of teardown |

## 6. Budget alerts

- Monthly budget $75 (`lsk-development-monthly`), actual-spend alerts at $25, $50 and $75.
- The budget is filtered to resources tagged `project = lsk`. The tag must be activated as a cost allocation tag in Billing before cost
  is reported. This activation is an owner action (the deployment role can only list cost allocation tags).
- AWS Budgets are monthly. The thresholds apply to the calendar month's total for the tagged resources, so a 72-hour run uses part
  of the month.
- Budget notifications do not stop spending.

## 7. Cost optimization options (not applied; the architecture is preserved)

| Option | Saving for 72 hours | Trade-off |
|---|---|---|
| Two t3.medium nodes with one replica per application | about $6 | Memory fit is tight with two replicas; requires chart change |
| Disable EKS audit and authenticator logs | about $0.02 | Loses the audit trail that the enterprise architecture relies on; not recommended |
| Stop the RDS instance between sessions | about $0.77 per day | Restarts automatically after seven days; plan the restart |

No option is needed to meet the target. The architecture is kept as designed.
