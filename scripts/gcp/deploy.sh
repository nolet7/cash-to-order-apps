#!/usr/bin/env bash
# Single GCP deployment entry point. Safe to re-run: every step is idempotent. Git Bash compatible.
#
# Steps: preflight -> administrator CIDR reconciliation -> remote state -> plan -> apply (only with --apply-approved) ->
#        cluster add-ons -> database grants -> image build and push -> render values -> Helm deploy -> regression tests.
#
# Usage:
#   LSK_GCP_PROJECT_ID=<id> LSK_GCP_REGION=us-central1 LSK_GCP_ZONE=us-central1-a LSK_IMAGE_TAG=<git-sha> \
#     scripts/gcp/deploy.sh plan                 # validate and plan only (safe)
#     ... scripts/gcp/deploy.sh apply            # apply the reviewed plan (requires LSK_APPROVED_PLAN=<sha256 of tfplan.txt>)
#     ... scripts/gcp/deploy.sh workloads        # add-ons, DB grants, images, Helm releases, smoke tests (cluster must exist)
#     ... scripts/gcp/deploy.sh all              # plan + apply + workloads (apply still requires LSK_APPROVED_PLAN)
set -euo pipefail

cmd="${1:?usage: deploy.sh <plan|apply|workloads|all>}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
ENV=development

: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID (local configuration, not committed)}"
: "${LSK_GCP_REGION:=us-central1}"
: "${LSK_GCP_ZONE:=us-central1-a}"
: "${LSK_CLUSTER:=lsk-development}"
: "${LSK_IMAGE_TAG:=$(git rev-parse --short HEAD)}"
export LSK_GCP_PROJECT_ID LSK_GCP_REGION LSK_CLUSTER LSK_IMAGE_TAG
export LSK_LOCATION="$LSK_GCP_ZONE"

say() { echo; echo "== $*"; }

preflight() {
  say "preflight"
  for t in terraform helm kubectl gcloud docker jq python3 curl; do
    command -v "$t" >/dev/null 2>&1 || { echo "missing tool: $t" >&2; exit 1; }
  done
  bash scripts/gcp/preflight.sh >/dev/null
  echo "preflight ok (tools, project, billing, identity)"
}

reconcile_cidr() {
  say "administrator CIDR"
  bash scripts/gcp/reconcile-admin-cidr.sh
}

plan() {
  say "terraform plan (remote state)"
  local root="infrastructure/gcp/environments/$ENV"
  # Shared demo password from the protected local file, if present. It is passed as a sensitive variable, never written to disk here.
  local pw_file="${LSK_DEMO_PASSWORD_FILE:-$HOME/.lsk-config/gcp-demo-password.txt}"
  if [[ -f "$pw_file" ]]; then export TF_VAR_demo_password="$(head -n 1 "$pw_file" | tr -d '\r')"; fi
  [[ -f "$root/backend.hcl" ]] || { echo "missing $root/backend.hcl (copy backend.hcl.example; local only)" >&2; exit 1; }
  [[ -f "$root/terraform.tfvars" ]] || { echo "missing $root/terraform.tfvars (copy the example; local only)" >&2; exit 1; }
  (cd "$root" && terraform fmt -check -recursive ../.. >/dev/null)
  (cd "$root" && terraform init -reconfigure -backend-config=backend.hcl -input=false >/dev/null)
  (cd "$root" && terraform validate >/dev/null)
  (cd "$root" && terraform plan -input=false -var-file=terraform.tfvars -out=tfplan.binary > /dev/null)
  (cd "$root" && terraform show -no-color tfplan.binary > tfplan.txt)
  echo "plan written: $root/tfplan.binary (summary tfplan.txt)"
  echo "summary: $(grep -E '^Plan:' "$root/tfplan.txt" || echo 'no summary line')"
  echo "sha256 of summary: $(sha256sum "$root/tfplan.txt" | cut -d' ' -f1)"
  bash scripts/gcp/check-production-safeguards.sh "$root/tfplan.txt" >/dev/null
}

apply() {
  say "terraform apply (approved plan only)"
  local root="infrastructure/gcp/environments/$ENV"
  [[ -f "$root/tfplan.binary" ]] || { echo "no saved plan; run deploy.sh plan first" >&2; exit 1; }
  local expected; expected="$(sha256sum "$root/tfplan.txt" | cut -d' ' -f1)"
  [[ "${LSK_APPROVED_PLAN:-}" == "$expected" ]] || { echo "LSK_APPROVED_PLAN does not match the reviewed plan summary" >&2; exit 1; }
  (cd "$root" && terraform apply -input=false tfplan.binary)
  (cd "$root" && terraform output -json > outputs.json)
}

workloads() {
  say "cluster credentials and trust"
  bash scripts/gcp/cluster-access.sh
  say "add-ons"
  bash scripts/gcp/platform-addons.sh "$ENV"
  say "database grants"
  bash scripts/gcp/bootstrap-databases.sh "$ENV"
  say "images (tag $LSK_IMAGE_TAG)"
  bash scripts/gcp/build-push.sh "$LSK_IMAGE_TAG"
  say "render and Helm deploy"
  bash scripts/gcp/render-values.sh "$ENV" "$LSK_IMAGE_TAG"
  bash scripts/gcp/helm-deploy.sh "$ENV"
  say "regression tests"
  bash scripts/gcp/tests/test-ingress.sh
}

case "$cmd" in
  plan) preflight; reconcile_cidr; plan ;;
  apply) apply ;;
  workloads) preflight; workloads ;;
  all) preflight; reconcile_cidr; plan; apply; workloads ;;
  *) echo "unknown command: $cmd" >&2; exit 1 ;;
esac
echo; echo "done: $cmd"
