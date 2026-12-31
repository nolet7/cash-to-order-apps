# DNS configuration guide: GCP (tech-reliant.com)

## Modes

- **Mode A (default, in use):** GoDaddy stays the authoritative DNS provider. Records are created by hand from
  DNS_RECORDS_REQUIRED.md. No Cloud DNS zone is created and no nameserver is changed.
- **Mode B (optional, not enabled):** Cloud DNS is used only for an existing managed zone. This branch does not create one,
  and it does not move the domain's nameservers. Either change needs the owner's explicit approval.

## Facts from the public lookup

- Nameservers: `ns21.domaincontrol.com`, `ns22.domaincontrol.com` (GoDaddy).
- Mail: Microsoft 365 MX. SPF is `v=spf1 include:secureserver.net -all` (see the review note in DNS_RECORDS_REQUIRED.md).
- The seven application hosts and the reserved hosts have no records today.

## Steps (Mode A)

1. Confirm the lookup still matches: `nslookup -type=NS tech-reliant.com`.
2. Deploy the infrastructure and the releases (CLOUD_DEPLOYMENT_GUIDE.md, steps 1 to 8). Note `ingress_ip_addresses`.
3. Create the seven A records at GoDaddy with the reserved IPs (DNS_RECORDS_REQUIRED.md section 2).
4. Wait for each Google-managed certificate to become `Active`. This needs the A record to resolve.
5. Verify with `dig +short <host> A` and `scripts/gcp/smoke-test.sh tech-reliant.com`.

## Rules

- Create only the records listed in DNS_RECORDS_REQUIRED.md.
- Do not create a wildcard record.
- Do not edit or delete MX, SPF, DKIM, DMARC, verification TXT or any unrelated record.
- Use TTL 300 while changing, and raise it afterwards if you want fewer lookups.
- Remove only the application records when tearing down (TEARDOWN_GUIDE.md).

## Known observations (not changed)

- The SPF record does not include Microsoft 365, and it uses a hard fail. Outbound mail from Microsoft 365 may fail SPF. The
  mail owner must decide; this branch does not change it.
- CAA was not verified from this environment. Check it at GoDaddy before certificate issuance.
