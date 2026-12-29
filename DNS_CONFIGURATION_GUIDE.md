# DNS configuration guide: AWS (rtellus-maint.com)

## Modes

- **Mode A (default, in use):** GoDaddy stays the authoritative DNS provider. Records are created by hand from
  DNS_RECORDS_REQUIRED.md. No Route 53 zone is created and no nameserver is changed.
- **Mode B (optional, not enabled):** set `manage_route53 = true` and `hosted_zone_id` to an existing Route 53 hosted zone.
  The module refuses to run without an existing zone id and never creates a zone. Moving the domain's nameservers to
  Route 53 is a separate change that needs your explicit approval and is not part of this branch.

## Facts from the public lookup

- Nameservers: `ns49.domaincontrol.com`, `ns50.domaincontrol.com` (GoDaddy).
- Mail: MX to `secureserver.net` hosts; SPF includes `spf.em.secureserver.net` with a soft-fail (`?all`).
- The seven application hostnames and the reserved hostnames have no records today.

## Steps (Mode A)

1. Confirm the lookup still matches: `nslookup -type=NS rtellus-maint.com`.
2. Create the ACM validation CNAMEs first (DNS_RECORDS_REQUIRED.md section 1).
3. Wait for issuance (`aws acm describe-certificate`).
4. After the ingresses exist, read the shared ALB DNS name (`kubectl -n lsk-erp get ingress erp`) and create the seven
   application CNAMEs (section 2).
5. Verify with `dig +short <host> CNAME` and `scripts/aws/smoke-test.sh rtellus-maint.com`.

## Rules

- Create only the records listed in DNS_RECORDS_REQUIRED.md.
- Do not create a wildcard record.
- Do not edit or delete MX, SPF, DKIM, DMARC, verification TXT or any unrelated record.
- Use TTL 300 while changing, and raise it afterwards if you want fewer lookups.
- Remove only the application records when tearing down (TEARDOWN_GUIDE.md).

## Known observations (not changed)

- The apex SPF record uses `?all` (neutral). Review with the mail administrator; do not change without approval.
- The CAA lookup could not be performed from this environment. Check it at GoDaddy.
