# Cloud cost estimate: AWS (us-east-1)

Document date: 2026-12-29. These are estimates from published list prices as known to the author. They are not live quotes.
**Verify every line in the AWS Pricing Calculator before approving a deployment.** Prices, free tiers and regional rates
change. Nothing here assumes free-tier eligibility; neither profile is assumed to qualify for it.

Assumptions: 730 hours a month; on-demand pricing; no reserved instances or savings plans; data transfer out 10 GB a month
(development) and 100 GB (production-style); logs and snapshots as stated.

## Development profile (monthly, USD, approximate)

| Item | Basis | Monthly |
|---|---|---|
| EKS control plane | $0.10 per hour | 73 |
| EKS nodes | 2 x t3.large on demand, about $0.083 per hour each | 122 |
| NAT gateway (single) | $0.045 per hour plus about 50 GB processed | 36 |
| Application Load Balancer | $0.0225 per hour plus minimal capacity units | 22 |
| Public IPv4 addresses | NAT elastic IP and two ALB addresses, $0.005 per hour each | 11 |
| RDS PostgreSQL (single-AZ) | db.t4g.medium, about $0.065 per hour | 48 |
| RDS storage and backups | 20 GB gp3 plus backups within the free allocation | 3 |
| Node and volume storage | 2 x 20 GB node volumes plus 7 x 5 GB claims | 6 |
| Container registry (ECR) | about 5 GB stored across seven repositories | 1 |
| Object storage (S3) | about 5 GB across five buckets | 1 |
| Secrets Manager | 9 secrets at $0.40 each, plus requests | 4 |
| KMS | one customer managed key plus requests | 2 |
| Logs | EKS control-plane logs, about 5 GB ingested | 3 |
| Budgets | first two budgets are free | 0 |
| Data transfer out | 10 GB | 1 |
| ACM certificate | public certificates are free | 0 |
| Route 53 | not used in Mode A | 0 |
| **Total (approximate)** | | **about 330 (range 300 to 400)** |

## Production-style profile (monthly, USD, approximate)

| Item | Basis | Monthly |
|---|---|---|
| EKS control plane | $0.10 per hour | 73 |
| EKS nodes | 3 x m6i.large on demand, about $0.096 per hour each | 210 |
| NAT gateways (one per zone) | 2 x $0.045 per hour plus about 200 GB processed | 75 |
| Application Load Balancer | as above, higher capacity units | 30 |
| Public IPv4 addresses | 2 NAT, 2 ALB | 15 |
| RDS PostgreSQL Multi-AZ | db.r6g.large, about $0.26 per hour per instance pair | 380 |
| RDS storage and backups | 100 GB gp3 per instance, 14-day backups above the free allocation | 45 |
| Node and volume storage | node volumes plus claims | 20 |
| Container registry (ECR) | about 15 GB | 2 |
| Object storage (S3) | about 50 GB with versioning | 3 |
| Secrets Manager | 9 secrets plus requests | 4 |
| KMS | one key plus requests | 2 |
| Logs | control-plane and application logs, about 30 GB | 15 |
| Data transfer out | 100 GB | 9 |
| Manual snapshots | two retained snapshots, about 100 GB | 10 |
| **Total (approximate)** | | **about 890 (range 800 to 1,100)** |

## Ongoing charges after teardown

Cluster deletion stops the control plane and nodes. These continue to charge until removed: RDS final snapshots and any
manual snapshots, S3 buckets and their versions, ECR images, Secrets Manager secrets during the recovery window, KMS
keys during their deletion window, CloudWatch log groups, and unattached elastic IP addresses. See TEARDOWN_GUIDE.md.

## Budget alerts

`budgets` creates monthly budgets with notifications at 80 percent of actual spend and at 100 percent of forecast spend.
A budget sends notifications; it does not stop spending.
