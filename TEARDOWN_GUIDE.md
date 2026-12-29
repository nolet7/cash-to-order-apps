# Teardown guide: GCP

Teardown is planned, reviewed and approved like a deployment. The script never deletes anything without an approval token that
matches the reviewed destruction plan.

## What is never deleted

- The registered domain (tech-reliant.com) and its registration.
- DNS records you own that are not application records: Microsoft 365 MX, SPF, verification TXT, DKIM, DMARC, unrelated subdomains.
- Reserved subdomains (they have no records, so there is nothing to remove, and none may be created).
- The separate enterprise-order-to-cash-ai repository.
- Cloud SQL backups, unless you approve their deletion separately.

## Steps

1. Confirm the identity and project: `gcloud auth list` and `gcloud config get-value project`.
2. Plan the destruction (nothing is deleted): `scripts/gcp/teardown.sh development`
3. Review `infrastructure/gcp/environments/development/destroy.txt`. Note the protected resources (database, buckets, secrets,
   key) and the retained backups.
4. Request approval. Then, with the approval hash:
   `LSK_APPROVED_DESTROY=<sha256 of destroy.txt> scripts/gcp/teardown.sh development --destroy`
   Deletion protection on Cloud SQL blocks destruction until it is disabled in a separate approved change. Production-style
   clusters have deletion protection on.
5. Delete the seven application A records at GoDaddy (DNS_RECORDS_REQUIRED.md section 2).
6. Confirm no billable resource remains (below).

## Post-teardown inventory checklist

- [ ] GKE clusters and node pools; load balancers created by Ingress (check Network services for orphaned forwarding rules)
- [ ] Reserved global IP addresses (an unattached address still charges)
- [ ] Cloud NAT gateway and router
- [ ] Cloud SQL instances and on-demand backups
- [ ] Cloud Storage buckets and all object versions
- [ ] Artifact Registry repository and images
- [ ] Secret Manager secrets
- [ ] Cloud KMS key (keys are scheduled for destruction, not deleted at once; the key ring remains)
- [ ] Billing budget (remove to stop notifications for a deleted environment)
- [ ] The Terraform state object for the environment (kept for audit; storage charge only)
