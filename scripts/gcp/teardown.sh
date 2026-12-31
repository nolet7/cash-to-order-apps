#!/usr/bin/env bash
# DESTROY the billable GCP development environment. Development only. Plan is the default and deletes nothing.
#
#   scripts/gcp/teardown.sh plan                                  inventory, destruction plan and data-loss list (no changes)
#   LSK_APPROVED_DESTROY=<sha256 of destroy.txt> scripts/gcp/teardown.sh destroy [--backup <label>]
#
# Order matters. Ingresses are deleted and the Google load balancers they created are confirmed gone before the cluster is
# destroyed, so no load balancer keeps billing. Persistent volume claims are deleted so their disks are not left behind.
# Never removed by this script: the GCP project, the Terraform state bucket (bootstrap), the GitHub repository, protected local
# configuration, DNS records (delete the seven A records at GoDaddy by hand), and production.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mode="${1:-plan}"
[[ "$LSK_ENV" == "development" ]] || die "teardown is for the development environment only (LSK_ENV=$LSK_ENV)"

inventory() {
  echo "  GKE clusters:         $(gcloud container clusters list --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | wc -l)"
  echo "  Cloud SQL instances:  $(gcloud sql instances list --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | wc -l)"
  echo "  Load balancer rules:  $(gcloud compute forwarding-rules list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | wc -l) global"
  echo "  Reserved addresses:   $(gcloud compute addresses list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | wc -l) global"
  echo "  Persistent disks:     $(kubectl get pvc -A --no-headers 2>/dev/null | wc -l) claim(s) (cluster reachable only)"
  echo "  Artifact images:      $(gcloud artifacts docker images list "$LSK_GCP_REGION-docker.pkg.dev/$LSK_GCP_PROJECT_ID/lsk" --format='value(package)' 2>/dev/null | wc -l) image package(s)"
  echo "  Secret Manager:       $(gcloud secrets list --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | wc -l) secret(s)"
  echo "  KMS keys:             $(gcloud kms keys list --keyring lsk-development-keys --location "$LSK_GCP_REGION" --project "$LSK_GCP_PROJECT_ID" --format='value(name)' 2>/dev/null | wc -l)"
}

plan_destroy() {
  say "identity and project"
  echo "  account: $(gcloud auth list --filter=status:ACTIVE --format='value(account)' | sed 's/@.*/@<redacted>/')"
  echo "  project: $LSK_GCP_PROJECT_ID (environment $LSK_ENV)"
  say "inventory before teardown"
  inventory
  say "data that will be lost"
  echo "  Cloud SQL: seven application databases (erp, wms, tms, crm, knowledge, analytics, edi) and their demo data"
  echo "  Persistent disks: one data volume per application (uploads and local files)"
  echo "  Recoverable only from a Cloud SQL backup taken before destroy (--backup <label>)"
  say "destruction plan (nothing is deleted by this step)"
  load_demo_password
  tf init -reconfigure -backend-config=backend.hcl -input=false -no-color >/dev/null
  tf plan -destroy -input=false -no-color -var-file=terraform.tfvars -out=destroy.binary > /dev/null
  tf show -no-color destroy.binary > "$ENV_DIR/destroy.txt"
  echo "  $(grep -E '^Plan:' "$ENV_DIR/destroy.txt" || echo 'no summary line')"
  echo "  destruction plan: $ENV_DIR/destroy.txt"
  echo "  approval token:   $(sha256sum "$ENV_DIR/destroy.txt" | cut -d' ' -f1)"
  say "remains after destroy (see docs/gcp/TEARDOWN_RUNBOOK.md)"
  echo "  Terraform state bucket (bootstrap, not in this plan), KMS key ring and key (Google does not delete them; negligible cost)."
  echo "  Google APIs stay enabled: they are removed from Terraform state only (disable_on_destroy = false)."
  echo "  Removed: Artifact Registry and images, Secret Manager secrets, budget, static addresses, networking, cluster, Cloud SQL."
  echo "  Check billing after destroy as described in the runbook."
  echo
  echo "To destroy: LSK_APPROVED_DESTROY=$(sha256sum "$ENV_DIR/destroy.txt" | cut -d' ' -f1) scripts/gcp/teardown.sh destroy"
}

# Removes Kubernetes-created load balancers before the cluster goes. Waits (bounded) until none remain.
gke_load_balancers_remaining() {
  local n
  n="$(gcloud compute forwarding-rules list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | grep -c '^k8s' || true)"
  n=$(( n + $(gcloud compute target-https-proxies list --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | grep -c '^k8s' || true) ))
  n=$(( n + $(gcloud compute url-maps list --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | grep -c '^k8s' || true) ))
  n=$(( n + $(gcloud compute backend-services list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' | grep -c '^k8s' || true) ))
  echo "$n"
}
no_load_balancers() { [[ "$(gke_load_balancers_remaining)" == "0" ]]; }

destroy() {
  [[ -f "$ENV_DIR/destroy.binary" && -f "$ENV_DIR/destroy.txt" ]] || die "no reviewed destruction plan; run scripts/gcp/teardown.sh plan first"
  local expected; expected="$(sha256sum "$ENV_DIR/destroy.txt" | cut -d' ' -f1)"
  [[ "${LSK_APPROVED_DESTROY:-}" == "$expected" ]] || die "LSK_APPROVED_DESTROY does not match the reviewed destruction plan"

  if [[ "${2:-}" == "--backup" ]]; then
    say "database backup before destroy"
    bash scripts/gcp/db-backup.sh "$LSK_ENV" "${3:?--backup needs a label}"
  fi

  say "remove ingresses and their load balancers (requires cluster access)"
  bash scripts/gcp/cluster-access.sh || die "cannot reach the cluster to remove ingresses; fix access (reconcile-admin-cidr.sh) before destroying"
  local app
  for app in $APPS; do
    kubectl -n "lsk-$app" delete ingress "$app" --ignore-not-found --wait=true --timeout=10m
  done
  wait_until 1200 20 no_load_balancers || die "Google load balancers from ingresses still exist; check gcloud compute forwarding-rules list --global before retrying"
  echo "load balancers removed"

  say "remove application releases, external secrets and persistent volume claims"
  for app in $APPS; do
    helm -n "lsk-$app" uninstall "$app" --wait --timeout 10m >/dev/null 2>&1 || echo "  $app: no release"
    kubectl -n "lsk-$app" delete pvc --all --wait=true --timeout=10m --ignore-not-found
  done
  helm -n external-secrets uninstall external-secrets --wait --timeout 10m >/dev/null 2>&1 || echo "  external-secrets: no release"

  say "destroy infrastructure (saved, reviewed plan only)"
  load_demo_password
  tf apply -input=false -no-color destroy.binary
  # Outputs and the destruction summary describe the destroyed environment; a rebuild must not read them.
  rm -f "$ENV_DIR/destroy.binary" "$ENV_DIR/destroy.txt" "$ENV_DIR/outputs.json"

  say "post-destroy inventory (should show nothing billable)"
  inventory
  echo
  echo "Next: delete the seven application A records at GoDaddy (docs/gcp/TEARDOWN_RUNBOOK.md, section 4)."
  echo "Then confirm charges stop in the billing report, as described in the runbook."
}

case "$mode" in
  plan) plan_destroy ;;
  destroy) destroy "$@" ;;
  *) die "usage: teardown.sh <plan|destroy [--backup <label>]>" ;;
esac
