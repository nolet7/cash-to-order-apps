#!/usr/bin/env bash
# Safe teardown. Default is a plan only. Destruction requires a reviewed destruction plan and an approval token.
# It never deletes the domain, DNS records you own (except the application A records, by hand), the reserved subdomains,
# email records, or the Cloud SQL database while deletion protection is on (disabling it is a separate approved change).
# Usage: scripts/gcp/teardown.sh <development|production> [--destroy]
set -euo pipefail

env_name="${1:?usage: teardown.sh <development|production> [--destroy]}"
mode="${2:-plan}"
root="infrastructure/gcp/environments/${env_name}"
cd "$root"

echo "== active identity and project"
gcloud auth list --filter=status:ACTIVE --format='value(account)'
gcloud config get-value project
echo "== protected resources (review before approving):"
terraform state list | grep -E 'google_sql_database_instance|google_storage_bucket\.|google_kms_crypto_key\.|google_secret_manager_secret\.' || true
echo "== planning destruction (nothing is deleted by this step)"
terraform plan -destroy -input=false -var-file=terraform.tfvars -out=destroy.binary
terraform show -no-color destroy.binary > destroy.txt
echo "destruction plan: ${root}/destroy.txt"

if [[ "$mode" != "--destroy" ]]; then
  echo "plan only. Re-run with --destroy and LSK_APPROVED_DESTROY=<sha256 of destroy.txt> after approval."
  exit 0
fi

expected="$(sha256sum destroy.txt | cut -d' ' -f1)"
: "${LSK_APPROVED_DESTROY:?approval token required}"
[[ "$LSK_APPROVED_DESTROY" == "$expected" ]] || { echo "approval does not match the reviewed destruction plan" >&2; exit 1; }
terraform apply -input=false destroy.binary
echo "destroyed. Remove the application A records listed in DNS_RECORDS_REQUIRED.md at the DNS provider. Do not touch others."
echo "Check docs/gcp/TEARDOWN_GUIDE.md for resources that keep charging (KMS keys, backups, buckets)."
