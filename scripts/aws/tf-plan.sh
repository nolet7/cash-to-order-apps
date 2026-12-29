#!/usr/bin/env bash
# Initialise the remote state and write a saved plan. Never applies.
# Usage: scripts/aws/tf-plan.sh <development|production>
set -euo pipefail

env_name="${1:?usage: tf-plan.sh <development|production>}"
root="infrastructure/aws/environments/${env_name}"
[[ -f "${root}/backend.hcl" ]] || { echo "missing ${root}/backend.hcl (copy backend.hcl.example and set the state bucket)" >&2; exit 1; }
[[ -f "${root}/terraform.tfvars" ]] || { echo "missing ${root}/terraform.tfvars (copy the example and set real values; never commit it)" >&2; exit 1; }

cd "$root"
terraform fmt -check -recursive ../..
terraform init -backend-config=backend.hcl -input=false
terraform validate
terraform plan -input=false -var-file=terraform.tfvars -out=tfplan.binary
terraform show -no-color tfplan.binary > tfplan.txt
echo "plan written to ${root}/tfplan.binary (summary: ${root}/tfplan.txt)."
echo "Review the plan and the cost estimate in docs/aws/CLOUD_COST_ESTIMATE.md, then ask for approval before tf-apply.sh."
