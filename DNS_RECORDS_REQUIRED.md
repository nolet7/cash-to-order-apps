# DNS records required: GCP (tech-reliant.com)

Status: NOT CREATED. Nothing in this file has been applied. Values marked `PENDING` come from the approved deployment's
outputs (`ingress_ip_addresses`) and must be filled from them. They are not guessed here.

## Current public DNS (read-only lookup, date of this document)

| Item | Finding |
|---|---|
| Authoritative nameservers | `ns21.domaincontrol.com`, `ns22.domaincontrol.com` (GoDaddy) |
| DNS management mode | **Mode A**: keep GoDaddy as the authoritative provider. Create records there manually. |
| MX | `techreliant-com01b.mail.protection.outlook.com` (preference 0). Microsoft 365 mail. Do not change. |
| SPF (TXT, apex) | `v=spf1 include:secureserver.net -all`. **Review:** the MX is Microsoft 365, but SPF names only the GoDaddy mail host and fails everything else (`-all`). Mail sent from Microsoft 365 may fail SPF. Do not change without the mail owner's approval. |
| Verification TXT | `NETORGFT20753744.onmicrosoft.com`. Do not remove. |
| CAA | Not verified by this lookup (the resolver does not support CAA queries). Check at GoDaddy; if a CAA record exists it must allow `pki.goog` for Google-managed certificates. |
| Application hostnames | `erp`, `wms`, `tms`, `crm`, `knowledge`, `analytics`, `edi`: no records exist. No conflict. |
| Reserved hostnames | `portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer`: no records exist. **Do not create any.** |

## 1. Certificate validation

No DNS validation records. Google-managed certificates (one per host) are validated by the load balancer, so the A records in
section 2 are the only prerequisite. This is a deliberate choice; DNS authorization for Certificate Manager would instead
require one CNAME per host, and is not used here.

## 2. Application A records (after the reserved IPs exist)

The reserved IP addresses are created by Terraform (`ingress_ip_addresses` output). One address per application.

| Domain | Type | Name | Value | TTL | Purpose |
|---|---|---|---|---|---|
| tech-reliant.com | A | `erp` | `PENDING: ingress_ip_addresses.erp` | 300 | ERP frontend and API |
| tech-reliant.com | A | `wms` | `PENDING: ingress_ip_addresses.wms` | 300 | WMS frontend and API |
| tech-reliant.com | A | `tms` | `PENDING: ingress_ip_addresses.tms` | 300 | TMS frontend and API |
| tech-reliant.com | A | `crm` | `PENDING: ingress_ip_addresses.crm` | 300 | CRM frontend and API |
| tech-reliant.com | A | `knowledge` | `PENDING: ingress_ip_addresses.knowledge` | 300 | Knowledge frontend and API |
| tech-reliant.com | A | `analytics` | `PENDING: ingress_ip_addresses.analytics` | 300 | Analytics frontend and API |
| tech-reliant.com | A | `edi` | `PENDING: ingress_ip_addresses.edi` | 300 | EDI frontend and API |

Use A records because the Google reserved address is a static IP. Do not create a wildcard (`*`) record, because it would
capture reserved hostnames.

## 3. Records that must not change

Root A and AAAA records (if any), `www`, the Microsoft 365 MX record, the SPF record, the verification TXT record, DKIM, DMARC,
and any unrelated subdomain. The records above are the only additions.

## 4. Reserved for the future enterprise integration platform (not created)

`portal`, `ai`, `api`, `auth`, `mcp`, `monitoring`, `developer` under tech-reliant.com. No certificate, no ingress rule and no
record exists for them. Keep them free.

## 5. How to verify after creating the records

```bash
dig +short erp.tech-reliant.com A          # should return the reserved IP for erp
kubectl -n lsk-erp get managedcertificate erp-cert -o jsonpath='{.status.certificateStatus}'   # Active
scripts/gcp/smoke-test.sh tech-reliant.com   # checks DNS, redirect, HTTPS, health, sign-in
```

Do not declare the deployment complete until every host shows an `Active` certificate and the smoke test passes for all seven.
