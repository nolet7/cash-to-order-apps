#!/usr/bin/env bash
# Install or upgrade the seven independent application releases on GKE. Each release is atomic: a failed rollout is rolled
# back by Helm and the script stops. Run only after render-values.sh and an approved deployment.
# Usage: scripts/gcp/helm-deploy.sh <development|production> [app ...]
set -euo pipefail

env_name="${1:?usage: helm-deploy.sh <development|production> [app ...]}"
shift
apps=("$@")
[[ ${#apps[@]} -gt 0 ]] || apps=(erp wms tms crm knowledge analytics edi)

for app in "${apps[@]}"; do
  case "$app" in erp|wms|tms|crm|knowledge|analytics|edi) ;; *) echo "unknown application: $app" >&2; exit 1 ;; esac
  [[ -f "deployment/gcp/generated/${app}.common.yaml" ]] || { echo "run render-values.sh first (${app})" >&2; exit 1; }
  echo "== deploying ${app} (${env_name})"
  helm upgrade --install "$app" deployment/helm/app \
    --namespace "lsk-${app}" --create-namespace \
    -f "deployment/helm/apps/${app}.yaml" \
    -f "deployment/gcp/generated/${app}.common.yaml" \
    -f "deployment/gcp/generated/${app}.identity.yaml" \
    -f "deployment/gcp/generated/${app}.image.yaml" \
    --atomic --wait --timeout 10m
  kubectl -n "lsk-${app}" rollout status "deployment/${app}" --timeout=5m
done
echo "releases deployed: ${apps[*]}"
