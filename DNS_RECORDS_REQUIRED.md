# DNS records required: AWS (rtellus-maint.com)

Status: NOT CREATED. Nothing in this file has been applied. Values marked `PENDING` are produced by the approved
deployment and must be filled from its outputs. They are not guessed here.

## Current public DNS (read-only lookup, date of this document)

| Item | Finding |
|---|---|
| Authoritative nameservers | `ns49.domaincontrol.com`, `ns50.domaincontrol.com` (GoDaddy) |
| DNS management mode | **Mode A**: keep GoDaddy as the authoritative provider. Create records there manually. |
| MX | `mailstore1.secureserver.net` (preference 10), `smtp.secureserver.net` (preference 0). Do not change. |
| SPF (TXT, apex) | `v=spf1 include:spf.em.secureserver.net ?all`. Do not change. |
| CAA | Not verified by this lookup (the resolver does not support CAA queries). **Check at GoDaddy before the certificate step.** If CAA records exist, one must allow `amazon.com` for ACM to issue. |
| Application hostnames | `erp`, `wms`, `tms`, `crm`, `knowledge`, `analytics`, `edi`: no records exist. No conflict. |
| Reserved hostnames | `portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer`: no records exist. **Do not create any.** |

## 1. Certificate validation records (ACM, DNS validation)

Create one CNAME per validation option, exactly as Terraform outputs them (`certificate_validation_records`).
Keep these records permanently: ACM uses them to renew the certificate automatically.

| Domain | Type | Name | Value | TTL | Purpose |
|---|---|---|---|---|---|
| each of the seven hostnames | CNAME | `PENDING: name from certificate_validation_records` | `PENDING: value from certificate_validation_records` | 300 | Prove domain control and renew the certificate |

## 2. Application records (after the shared load balancer exists)

The shared Application Load Balancer is created by the AWS Load Balancer Controller when the Ingress resources are
applied. Its DNS name is not known until then.

| Domain | Type | Name | Value | TTL | Purpose |
|---|---|---|---|---|---|
| rtellus-maint.com | CNAME | `erp` | `PENDING: shared ALB DNS name` | 300 | ERP frontend and API |
| rtellus-maint.com | CNAME | `wms` | `PENDING: shared ALB DNS name` | 300 | WMS frontend and API |
| rtellus-maint.com | CNAME | `tms` | `PENDING: shared ALB DNS name` | 300 | TMS frontend and API |
| rtellus-maint.com | CNAME | `crm` | `PENDING: shared ALB DNS name` | 300 | CRM frontend and API |
| rtellus-maint.com | CNAME | `knowledge` | `PENDING: shared ALB DNS name` | 300 | Knowledge frontend and API |
| rtellus-maint.com | CNAME | `analytics` | `PENDING: shared ALB DNS name` | 300 | Analytics frontend and API |
| rtellus-maint.com | CNAME | `edi` | `PENDING: shared ALB DNS name` | 300 | EDI frontend and API |

A CNAME is used because the ALB name is provider-managed and may change if the load balancer is recreated. Do not use an
A record. Do not create a wildcard record (`*`), because it would capture reserved hostnames.

## 3. Records that must not change

Root A and AAAA records (if any), `www`, every MX record, every SPF, DKIM, DMARC and TXT verification record, and any
unrelated subdomain. The records above are the only additions.

## 4. Reserved for the future enterprise integration platform (not created)

`portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer` under rtellus-maint.com. No certificate SAN, no ingress
rule and no record exists for them. Keep them free.

## 5. How to verify after creating the records

```bash
dig +short erp.rtellus-maint.com CNAME          # should return the ALB DNS name
scripts/aws/smoke-test.sh rtellus-maint.com      # checks DNS, redirect, HTTPS, health, sign-in
```

Do not declare the deployment complete until the smoke test passes for all seven hostnames.
