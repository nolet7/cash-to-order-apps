#!/usr/bin/env bash
# Safe teardown. Default is a plan only. Destruction requires a reviewed destruction plan and an approval token.
# It never deletes: the registered domains, DNS records you own (only the approved application records are removed by
# hand), reserved subdomains, email records, or the database and its final snapshot unless deletion protection is
# explicitly disabled and approved.
# Usage: scripts/aws/teardown.sh <development|production> [--destroy]
set -euo pipefail

env_name="${1:?usage: teardown.sh <development|production> [--destroy]}"
mode="${2:-plan}"
root="infrastructure/aws/environments/${env_name}"
cd "$root"

echo "== active identity"
aws sts get-caller-identity --output json
echo "== protected resources (review before approving):"
terraform state list | grep -E 'aws_db_instance|aws_s3_bucket\.|aws_secretsmanager|aws_kms_key' || true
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
echo "destroyed. Remove the application DNS records listed in DNS_RECORDS_REQUIRED.md at the DNS provider. Do not touch others."
echo "Check the post-teardown inventory in docs/aws/TEARDOWN_GUIDE.md for resources that keep charging."
