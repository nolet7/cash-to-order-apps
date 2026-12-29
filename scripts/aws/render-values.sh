#!/usr/bin/env bash
# Render per-application Helm values from the Terraform outputs of an applied environment.
# Writes deployment/aws/generated/ (git-ignored). Stops if a required output is missing.
# Usage: scripts/aws/render-values.sh <development|production> <image-tag>
set -euo pipefail

env_name="${1:?usage: render-values.sh <development|production> <image-tag>}"
tag="${2:?an immutable image tag (git SHA) is required}"
root="infrastructure/aws/environments/${env_name}"
out="deployment/aws/generated"
mkdir -p "$out"

[[ -f "${root}/outputs.json" ]] || { echo "no outputs at ${root}/outputs.json; apply first" >&2; exit 1; }
require_json() {
  local value
  value="$(jq -r "$1" "${root}/outputs.json")"
  [[ -n "$value" && "$value" != "null" ]] || { echo "missing Terraform output: $1" >&2; exit 1; }
  printf '%s' "$value"
}

cert_arn="$(require_json '.certificate_arn.value')"

for app in erp wms tms crm knowledge analytics edi; do
  repo="$(require_json ".ecr_repositories.value.${app}")"
  hostname="$(require_json ".application_hostnames.value.${app}")"
  secret_key="lsk-${env_name}/${app}/runtime"
  sed -e "s#ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/lsk/APPLICATION#${repo}#" \
      -e "s#CERTIFICATE_ARN#${cert_arn}#" \
      -e "s#lsk-development/APPLICATION/runtime#${secret_key}#" \
      deployment/aws/values/common.yaml > "${out}/${app}.common.yaml"
  cat > "${out}/${app}.image.yaml" <<EOF
image:
  tag: "${tag}"
application:
  hostname: "${hostname}"
EOF
  echo "rendered ${app} -> ${hostname}"
done
echo "values written to ${out}/ (not committed)."
