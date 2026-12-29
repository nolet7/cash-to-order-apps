#!/usr/bin/env bash
# Apply a reviewed saved plan. Requires an explicit approval token that a person sets after reviewing the plan.
# Usage: LSK_APPROVED_PLAN=<sha256 of tfplan.txt> scripts/aws/tf-apply.sh <development|production>
set -euo pipefail

env_name="${1:?usage: tf-apply.sh <development|production>}"
root="infrastructure/aws/environments/${env_name}"
[[ -f "${root}/tfplan.binary" ]] || { echo "no saved plan; run tf-plan.sh first" >&2; exit 1; }

expected="$(sha256sum "${root}/tfplan.txt" | cut -d' ' -f1)"
: "${LSK_APPROVED_PLAN:?Set LSK_APPROVED_PLAN to the sha256 of the reviewed tfplan.txt}"
if [[ "$LSK_APPROVED_PLAN" != "$expected" ]]; then
  echo "approval does not match the reviewed plan; re-run tf-plan.sh and review again" >&2
  exit 1
fi

cd "$root"
terraform apply -input=false tfplan.binary
terraform output -json > outputs.json
echo "applied. Outputs saved to ${root}/outputs.json (ignored by git). Next: scripts/aws/render-values.sh ${env_name}"
