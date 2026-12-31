# Certificate management: GCP

## Certificates

- One Google-managed certificate per application host, declared as a `ManagedCertificate` by the Helm chart
  (`<app>-cert`, for example `erp-cert`). Each lists exactly one host: `erp.tech-reliant.com` and so on. No wildcard, and
  no certificate covers a reserved hostname.
- The certificate is attached to that application's Ingress through the `networking.gke.io/managed-certificates`
  annotation, which the chart sets automatically.
- Certificates are issued by Google's certificate authority and renewed automatically. Keys are managed by Google; no private
  key is exported.

## Issuance order (matters)

1. Terraform creates one reserved global IP per application (`ingress_ip_addresses`).
2. Helm creates the Ingress and the ManagedCertificate. Issuance does not begin until the host resolves to the reserved IP.
3. Create the A record at GoDaddy (DNS_RECORDS_REQUIRED.md).
4. Google validates the host through the load balancer. Status moves from `Provisioning` to `Active`.

If a certificate stays in `Provisioning` or shows `FailedNotVisible`, the usual causes are a DNS record that is missing, points
at the wrong IP, or is cached, or a CAA record that blocks Google.

## Verification

```bash
kubectl -n lsk-erp get managedcertificate erp-cert -o jsonpath='{.status.certificateStatus}'
kubectl -n lsk-erp get managedcertificate erp-cert -o jsonpath='{.status.domainStatus}'
echo | openssl s_client -connect erp.tech-reliant.com:443 -servername erp.tech-reliant.com 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

Check that the SAN list includes the host, the issuer is Google Trust Services, and the expiry is in the future. The smoke test
also checks the HTTP-to-HTTPS redirect (the Ingress sets `allow-http: "false"`).

## Pending state

A deployment is not complete while any certificate is `Provisioning`, while a DNS record is unresolved, or while the smoke
test has not passed for every host. Issuance can take up to about an hour after the A record resolves.

## Monitoring

Expiry monitoring for Google-managed certificates is not provisioned in this branch. Google renews them automatically; an
alert on certificate status is an open item.
