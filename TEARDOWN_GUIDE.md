# Teardown guide: AWS

Teardown is planned, reviewed and approved like a deployment. The script never deletes anything without an approval token
that matches the reviewed destruction plan.

## What is never deleted

- The registered domain (rtellus-maint.com) and its registration.
- DNS records you own that are not application records: MX, SPF, DKIM, DMARC, verification TXT, unrelated subdomains.
- Reserved subdomains (they have no records, so there is nothing to remove, and none may be created).
- The separate enterprise-order-to-cash-ai repository.
- Database final snapshots and manual snapshots, unless you approve their deletion separately.

## Steps

1. Confirm the identity and environment:
   `aws sts get-caller-identity` and the environment name.
2. Plan the destruction (nothing is deleted):
   `scripts/aws/teardown.sh development`
3. Review `infrastructure/aws/environments/development/destroy.txt`. Note the protected resources listed (database, buckets,
   secrets, key) and the retained snapshots.
4. Request approval. Then, with the approval hash:
   `LSK_APPROVED_DESTROY=<sha256 of destroy.txt> scripts/aws/teardown.sh development --destroy`
   Deletion protection on the database blocks destruction until it is disabled in a separate approved change.
5. Delete the application CNAME records at GoDaddy (listed in DNS_RECORDS_REQUIRED.md section 2). Delete the ACM validation
   CNAMEs only after the certificate is deleted.
6. Confirm no billable resource remains (below).

## Post-teardown inventory checklist

- [ ] EKS clusters, node groups and add-on-created load balancers (check the EC2 console for orphaned ALBs and target groups)
- [ ] NAT gateways and their elastic IPs (an unattached IP still charges)
- [ ] RDS instances, final snapshots, manual snapshots
- [ ] S3 buckets and all object versions
- [ ] ECR repositories and images
- [ ] Secrets Manager secrets (30-day recovery window)
- [ ] KMS keys (scheduled deletion window)
- [ ] CloudWatch log groups
- [ ] Budgets (no cost, but remove to avoid alerts for a deleted environment)
- [ ] ACM certificate
- [ ] The Terraform state object for the environment (kept for audit; no charge beyond storage)
