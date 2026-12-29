# AWS development planning (2026-12-29)

Status: planning only. Nothing has been applied. No EKS cluster, database, load balancer, NAT gateway, budget or DNS record was created or changed.
Identifiers (account, administrator address, alert address) are held in the git-ignored local tfvars, not in this document.

## 1. Preflight (read-only)

| Check | Result |
|---|---|
| CLI caller identity | Account matches the approved account. Principal is an IAM user (`aiengineer`). The account owner's address cannot be checked from the CLI; it is recorded as unverified. |
| Environment overrides (`AWS_*`) | None set |
| TLS | Corporate interception (Avast web shield root). Handled by trusting the Windows root store through a PEM bundle outside the repository; verification was not disabled. |
| Public IP vs administrator CIDR | Matches the approved `/32` |
| Region | us-east-1 |
| Default VPC | One default VPC (172.31.0.0/16). The plan creates a separate VPC and does not touch it. |
| Existing names that could collide | No `lsk-*` IAM roles. Other S3 buckets, an ECR repository, and a Secrets Manager secret belong to other projects; none matches a planned name. **EKS clusters and RDS instances could not be listed** (see permissions below), so a collision with `lsk-development-*` cannot be ruled out. |
| Service quota (On-Demand Standard vCPU) | **Not readable** (`servicequotas:GetServiceQuota` denied). Two t3.large nodes need 4 vCPU. Check in the console before apply. |
| Hosted zones | Not readable (`route53:ListHostedZones` denied). Route 53 is not used (Mode A); DNS was checked through public lookups: nameservers unchanged (GoDaddy), no records exist for the seven application hosts. |

### Blocker: the deployment identity lacks required permissions

The identity `aiengineer` has explicit denies for the following actions, from policies inherited through its groups or attached policies (the attached policies are named for another project, MediNotes; they were read, not changed):

| Action | Simulated result |
|---|---|
| `eks:CreateCluster` | explicit deny |
| `ec2:CreateVpc` | explicit deny |
| `rds:CreateDBInstance` | explicit deny |
| `ecr:CreateRepository` | explicit deny |
| `s3:CreateBucket` | explicit deny |
| `secretsmanager:CreateSecret` | explicit deny |
| `elasticloadbalancing:CreateLoadBalancer` | explicit deny |
| `kms:CreateKey` | implicit deny |
| `budgets:CreateBudget` | implicit deny |
| `iam:CreateRole` | allowed |

Also denied for reads: `ec2:DescribeAvailabilityZones`, `eks:ListClusters`, `rds:DescribeDBInstances`, `route53:ListHostedZones`, `servicequotas:GetServiceQuota`, `budgets:ViewBudget`.

**Apply cannot succeed with this identity.** Options (owner decision; I will not change IAM): grant the listed permissions to a dedicated deployment role for this project, or provide a separate identity. The plan itself works with the current identity because the zone list is passed explicitly and only the caller-identity lookup is needed.

## 2. Development plan

- Command: `terraform plan` in a scratch copy with a local, empty state. The S3 state bucket does not exist; creating it needs its own approval.
- Result: **128 to add, 0 to change, 0 to destroy.**
- Plan binary SHA-256: `8fd4bd95ae16c6fd8e0e13f38ba7868d5fba80266448acbcfd052dac20ff31c2`
- Summary SHA-256: `8a22129c9daf368269f189934b74152fa7248400e47a27039b5688b77599fa4f`
- Stored outside the repository (local, not committed).

**Regenerate the plan against the real remote state before apply.** The saved binary is for review.

What it creates: VPC with two public and two private subnets across two zones, one internet gateway, one NAT gateway with an elastic IP; EKS cluster with public endpoint restricted to the administrator `/32`, one managed node group of two t3.large nodes, Pod Identity and VPC CNI add-ons; one PostgreSQL RDS instance (db.t4g.small, single-AZ, private, TLS-only parameter, encrypted with a customer key, deletion protection on); seven ECR repositories (immutable tags, scan on push, 30-image lifecycle); five S3 buckets (public access blocked, versioned, encrypted, TLS-only policy); eight Secrets Manager secrets (seven application runtime, each including its demo credential, and one RDS master); one KMS key with rotation; seven IAM roles with Pod Identity associations and object-store policies for the five buckets; one ACM certificate (DNS validation); one monthly budget with notifications.

Security review of the plan:
- EKS API: restricted to the administrator `/32`.
- RDS: `publicly_accessible = false`; security group allows only the cluster security group.
- S3: public access block on every bucket.
- `0.0.0.0/0` appears only as the public route table's default route to the internet gateway (expected).
- No destructive actions.
- Generated passwords and demo credentials are stored in Terraform state; the state bucket must be restricted to the deployment role.

Items to decide before apply:
- **RDS `deletion_protection = true`.** Teardown will fail until it is disabled. Recommendation: set it to `false` for this temporary environment and record the decision.
- **ACM certificate** waits for DNS validation records. The apply will wait until the owner creates the CNAMEs at GoDaddy. Without them, HTTPS is not ready.
- **Budget scope.** The budget has no cost filter, so it counts the entire account, including the other projects in it. Recommendation: filter by the `project = lsk` tag before creating the budget. This is a module change; not made yet.

## 3. Cost estimate, development, us-east-1

Basis: approximate on-demand list prices as known to the author on the document date. **Not live quotes.** Verify in the AWS Pricing Calculator before approval. The first two budgets are free.

Hourly run-rate while everything runs:

| Item | Basis | USD/h |
|---|---|---|
| EKS control plane | $0.10/h | 0.100 |
| EKS nodes | 2 × t3.large on demand, $0.0832/h each | 0.166 |
| RDS instance | db.t4g.small, single-AZ, $0.032/h | 0.032 |
| RDS storage | 20 GB gp3 | 0.003 |
| NAT gateway | single gateway, $0.045/h, data processing minimal | 0.045 |
| Application load balancer | one shared ALB, $0.0225/h plus about 1 LCU | 0.031 |
| Public IPv4 addresses | NAT elastic IP plus two ALB addresses, $0.005/h each | 0.015 |
| Node and application volumes | 40 GB node gp3 plus 35 GB application claims | 0.007 |
| Secrets Manager | eight secrets at $0.40/month | 0.004 |
| KMS | one customer key | 0.001 |
| Logs | control-plane logging minimal (assumed) | 0.007 |
| Container registry, object storage, data transfer | a few GB; about 1 GB out | under 0.001 |
| **Run-rate** | | **about 0.41/h** |

| Window | Estimated cost |
|---|---|
| 8 hours | $3.3 |
| 24 hours | $9.9 |
| **72 hours** | **$29.7 (about $30; up to $36 with a 20% contingency)** |
| 7 days (168 h) | $69 |
| 30 days (720 h) | $297 |

The 72-hour target of $75 is met with margin. A seven-day run would approach the $75 target, so the target should not be extended without re-estimating.

Provisioning and teardown: no separate charge beyond the run-time of resources that exist; the database takes several minutes to create and a final snapshot is taken on destroy.

## 4. Cost-optimised alternatives (presented, not implemented)

| Option | Saving over 72 h | Trade-off |
|---|---|---|
| Two t3.medium nodes instead of t3.large, with one replica per application | about $6 | Requested memory is roughly 3.3 GB with one replica (about 6.5 GB with two). Two t3.medium nodes give about 7 GB allocatable, which is too tight with two replicas and system pods. Feasible only with one replica. |
| RDS db.t4g.micro instead of small | about $1.15 | One GB of memory for seven databases is too little. Not recommended. |
| Shared ALB, single NAT, single-AZ database | already in place | — |
| Keep the EKS control plane | no alternative | EKS is the required managed Kubernetes; its control plane charge is fixed. |

## 5. Cost that continues when workloads are stopped

| State | Continuing charge |
|---|---|
| Everything running, no traffic | about $0.41/h |
| Applications stopped, cluster and database retained | about $0.24/h (control plane, NAT, load balancer, database, addresses) |
| Node group scaled to zero and load balancer removed | about $0.21/h; the control plane, NAT, database and addresses still charge |
| Full destroy | no charge after completion (see leftovers) |

Suspend procedure (presented, not run): delete the Ingress objects (removes the ALB), scale the node group to zero, stop the RDS instance (AWS restarts a stopped database automatically after seven days; plan the restart). The NAT gateway and the EKS control plane keep charging until destroyed.

## 6. Budget alerts (proposed, not created)

- Monthly budget **$75**, notifications at actual spend of **$25, $50 and $75** to the owner's address.
- Budget notifications do not stop spending.
- AWS Budgets are monthly. The thresholds apply to the calendar month's total, not to the 72-hour window. They fire sooner if the month already has spend.
- Before creation: filter the budget by the `project = lsk` tag (module change), otherwise the other workloads in the account trigger alerts. The current identity also cannot create budgets (implicit deny).

## 7. Teardown leftovers

After a full destroy, these may keep charging until removed:
- RDS final snapshot (about $1.90 per month for about 20 GB).
- Secrets Manager secrets in the 30-day recovery window (about $0.40 per secret per month, prorated).
- KMS key in its deletion window (default 30 days; about $1 per month, prorated).
- CloudWatch log groups (retention set by the cluster).
- S3 buckets with versioning must be emptied before destroy succeeds (`force_destroy = false`).
- Elastic IP: released on destroy; verify.

## 8. Blockers and manual actions

1. Deployment identity: grant the permissions in section 1, or provide another identity (owner decision).
2. Create the S3 state bucket (separate bootstrap approval).
3. Verify the On-Demand Standard vCPU quota in the console (4 vCPU needed).
4. Create the ACM validation CNAMEs at GoDaddy when the plan is applied; without them HTTPS is not ready.
5. Decide RDS deletion protection (recommend off for this environment).
6. Add the `project` tag filter to the budget before creating it.
7. Confirm no existing EKS cluster or RDS instance named `lsk-development-*` (listing is denied to the current identity).

## 9. Application deployment sequence (after approval)

1. State bucket bootstrap.
2. Regenerate the plan against remote state; review; approve.
3. Apply (creates VPC, cluster, database, registries, buckets, secrets, ACM request).
4. Create the ACM validation records; wait for issuance.
5. Cluster credentials; add-ons (AWS Load Balancer Controller, External Secrets, metrics-server).
6. Database roles and grants (`bootstrap-databases.sh`).
7. Build and push seven images to ECR tagged with the git SHA.
8. Render values; Helm deploy (`helm-deploy.sh`).
9. Create the ALB CNAMEs at GoDaddy; smoke tests (`smoke-test.sh`); record the successful-deployment timestamp.

## 10. Rollback, recovery and teardown

- Rollback one application: `scripts/aws/rollback.sh <app> [revision]`.
- Database: manual snapshot before change (`scripts/aws/db-backup.sh`); restore to a new instance (`docs/aws/RESTORE.md`).
- Teardown: `scripts/aws/teardown.sh development` plans destruction; destruction requires the approval hash of the reviewed destroy plan. Requires the RDS deletion-protection decision first.

## 11. Approval requested

Approve the development plan above and its budget, once the permission, state-bucket, quota and budget-filter items are resolved. Separately approve: the state bucket bootstrap, the RDS deletion-protection change, the budget module change, and the DNS records to be created by the owner.
