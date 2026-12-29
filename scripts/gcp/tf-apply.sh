#!/usr/bin/env bash
# Apply a reviewed saved plan. Requires the sha256 of the reviewed tfplan.txt, which a person supplies after review.
# Usage: LSK_APPROVED_PLAN=<sha256 of tfplan.txt> scripts/gcp/tf-apply.sh <development|production>
set -euo pipefail

env_name="${1:?usage: tf-apply.sh <development|production>}"
root="infrastructure/gcp/environments/${env_name}"
[[ -f "${root}/tfplan.binary" ]] || { echo "no saved plan; run tf-plan.sh first" >&2; exit 1; }

expected="$(sha256sum "${root}/tfplan.txt" | cut -d' ' -f1)"
: "${LSK_APPROVED_PLAN:?Set LSK_APPROVED_PLAN to the sha256 of the reviewed tfplan.txt}"
[[ "$LSK_APPROVED_PLAN" == "$expected" ]] || { echo "approval does not match the reviewed plan; re-plan and review again" >&2; exit 1; }

cd "$root"
terraform apply -input=false tfplan.binary
terraform output -json > outputs.json
echo "applied. Outputs in ${root}/outputs.json (git-ignored). Next: scripts/gcp/render-values.sh ${env_name} <image-tag>"
