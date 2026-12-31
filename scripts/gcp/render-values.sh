#!/usr/bin/env bash
# Render per-application Helm values from the Terraform outputs of an applied environment (deployment/gcp/generated, git-ignored).
# Each application gets its Google service account for Workload Identity. Stops if a required output is missing.
# Usage: LSK_GCP_PROJECT_ID=<id> scripts/gcp/render-values.sh <development|production> <image-tag>
set -euo pipefail

env_name="${1:?usage: render-values.sh <development|production> <image-tag>}"
tag="${2:?an immutable image tag (git SHA) is required}"
: "${LSK_GCP_PROJECT_ID:?project ID required}"
: "${LSK_GCP_REGION:=us-central1}"
root="infrastructure/gcp/environments/${env_name}"
out="deployment/gcp/generated"
mkdir -p "$out"

[[ -f "${root}/outputs.json" ]] || { echo "no outputs at ${root}/outputs.json; apply first" >&2; exit 1; }
require_json() {
  local value
  value="$(jq -r "$1" "${root}/outputs.json")"
  [[ -n "$value" && "$value" != "null" ]] || { echo "missing Terraform output: $1" >&2; exit 1; }
  printf '%s' "$value"
}

repo_url="$(require_json '.artifact_repository_url.value')"

for app in erp wms tms crm knowledge analytics edi; do
  hostname="$(require_json ".application_hostnames.value.${app}")"
  sa_email="$(require_json ".application_service_accounts.value.${app}")"
  ip_name="$(require_json ".ingress_ip_names.value.${app}")"
  image="${repo_url}/${app}"
  sed -e "s#REGION-docker.pkg.dev/PROJECT_ID/lsk/APPLICATION#${image}#" \
      -e "s#STATIC_IP_NAME#${ip_name}#" \
      -e "s#lsk-development-APPLICATION-runtime#lsk-${env_name}-${app}-runtime#" \
      deployment/gcp/values/common.yaml > "${out}/${app}.common.yaml"
  cat > "${out}/${app}.identity.yaml" <<EOF
serviceAccount:
  annotations:
    iam.gke.io/gcp-service-account: "${sa_email}"
EOF
  cat > "${out}/${app}.image.yaml" <<EOF
image:
  tag: "${tag}"
application:
  hostname: "${hostname}"
EOF
  echo "rendered ${app} -> ${hostname}"
done
echo "values written to ${out}/ (not committed). Project ${LSK_GCP_PROJECT_ID}, region ${LSK_GCP_REGION}."
