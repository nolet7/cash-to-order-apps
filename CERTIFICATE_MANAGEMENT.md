# Certificate management: AWS

## Certificate

- One ACM certificate (public, RSA not used: ECDSA P-256) listing the seven exact hostnames under rtellus-maint.com:
  `erp`, `wms`, `tms`, `crm`, `knowledge`, `analytics`, `edi`. A wildcard is not used (it would also cover reserved
  subdomains, which the module refuses by validation).
- The certificate is requested in the environment's region (us-east-2 by default), the same region as the Application
  Load Balancer. ACM certificates used by an ALB must be in that region.
- Validation is by DNS. The validation CNAMEs come from Terraform output `certificate_validation_records`.

## Issuance and renewal

1. After `tf-apply`, read `certificate_validation_records` from `outputs.json`.
2. Create those CNAMEs at GoDaddy (DNS_RECORDS_REQUIRED.md, section 1). Keep them permanently.
3. ACM issues the certificate once the CNAMEs resolve (usually minutes). Check with:
   `aws acm describe-certificate --certificate-arn <arn> --query Certificate.Status`
4. ACM renews automatically while the validation CNAMEs remain. Certificates from ACM are not exportable, so the private
   key never leaves AWS.

## CAA

If a CAA record exists for rtellus-maint.com, it must allow `amazon.com` for ACM to issue. This was not verified by the
public lookup used to prepare this branch. Check at GoDaddy before issuance.

## Verification

```bash
echo | openssl s_client -connect erp.rtellus-maint.com:443 -servername erp.rtellus-maint.com 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

Check that the SAN list includes the hostname, the issuer is Amazon, and the expiry date is in the future. The smoke test
also checks HTTP-to-HTTPS redirection.

## Expiry monitoring

ACM sends renewal status in the AWS Health and ACM console. Add a CloudWatch alarm on `DaysToExpiry` when the monitoring
layer is in place; that alarm is not yet provisioned in this branch.
