#!/usr/bin/env bash
# Roll one application back to its previous Helm revision (or a given revision). Stops on failure.
# Usage: scripts/aws/rollback.sh <app> [revision]
set -euo pipefail

app="${1:?usage: rollback.sh <app> [revision]}"
revision="${2:-}"
case "$app" in erp|wms|tms|crm|knowledge|analytics|edi) ;; *) echo "unknown application: $app" >&2; exit 1 ;; esac

helm -n "lsk-${app}" history "$app"
if [[ -n "$revision" ]]; then
  helm -n "lsk-${app}" rollback "$app" "$revision" --wait --timeout 5m
else
  helm -n "lsk-${app}" rollback "$app" --wait --timeout 5m
fi
kubectl -n "lsk-${app}" rollout status "deployment/${app}" --timeout=5m
echo "rolled back ${app}. Run scripts/aws/smoke-test.sh for the hostname."
