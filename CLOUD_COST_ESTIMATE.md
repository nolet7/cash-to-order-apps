# Cloud cost estimate: GCP (us-central1)

Document date: 2026-12-29. These are approximate figures from list prices as known to the author, not fetched live. They
are not quotes. **Verify every line in the Google Cloud Pricing Calculator before approving a deployment.** Prices, the
free-tier credit and regional rates change.

Assumptions: 730 hours a month; on-demand pricing; no committed-use discounts; no sustained-use discounts applied; egress
10 GB a month (development) and 100 GB (production-style); logs under the free allowance; one billing account.

GKE free tier: Google credits the management fee of one zonal (or Autopilot) cluster per billing account each month. The
development cluster is zonal and is assumed to fall under that credit. The production-style cluster is regional and is
charged in full.

## Development profile (monthly, USD, approximate)

| Item | Basis | Monthly |
|---|---|---|
| GKE management fee | one zonal cluster, covered by the free-tier credit | 0 (about 73 without the credit) |
| GKE nodes | 2 x e2-standard-2 on demand, about $49 each (minimum 2, maximum 3) | 98 |
| Cloud SQL | db-custom-1-3840, zonal, about $55; 20 GB SSD about $3 | 58 |
| Load balancers | **seven** external Application Load Balancers, one forwarding rule each, about $18 each | 126 |
| Reserved IP addresses | seven, in use by load balancers | 0 |
| Cloud NAT | one gateway plus about 50 GB processed | 10 |
| Artifact Registry | about 5 GB stored | 1 |
| Cloud Storage | about 5 GB across five buckets | 1 |
| Secret Manager | 8 secrets, about $0.06 each, plus access operations | 1 |
| Cloud KMS | one key plus operations | 1 |
| Logging and monitoring | within the free allowance | 0 |
| Egress | 10 GB | 1 |
| Budget | notifications only | 0 |
| **Total (approximate)** | | **about 297 (range 250 to 400)** |

The seven load balancers are the largest line that is not a compute cost. Sharing one load balancer across applications
would remove about six of them; that design choice is recorded in CLOUD_ARCHITECTURE.md.

## Production-style profile (monthly, USD, approximate)

| Item | Basis | Monthly |
|---|---|---|
| GKE management fee | regional cluster, not covered by the zonal credit | 73 |
| GKE nodes | n2-standard-4 in three zones, 1 per zone at the minimum (up to 2 per zone) | 420 (range 420 to 840) |
| Cloud SQL | db-custom-4-15360, REGIONAL (standby in a second zone), about $380; 100 GB SSD about $17 | 400 |
| Backups | 14 retained automated backups on 100 GB | 15 |
| Load balancers | seven, as above | 126 |
| Cloud NAT | one gateway per region, about 200 GB processed | 20 |
| Artifact Registry, Cloud Storage, Secret Manager, KMS | modest storage and operations | 15 |
| Logging and monitoring | above the free allowance, estimate | 30 |
| Egress | 100 GB | 12 |
| **Total (approximate)** | | **about 1,090 (range 900 to 1,400)** |

## Ongoing charges after teardown

Deleting the cluster stops compute. These continue to charge until removed: Cloud SQL backups and any on-demand backups,
Cloud Storage buckets and their versions, Artifact Registry images, reserved IP addresses that are not attached, the KMS key
(keys cannot be deleted immediately; they are scheduled for destruction), and Secret Manager secrets. See TEARDOWN_GUIDE.md.

## Budget alerts

The budget module creates a monthly billing budget with email notifications at 80 percent of actual spend and at 100
percent of forecast spend. A budget sends notifications; it does not stop spending.
