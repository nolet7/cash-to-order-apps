#!/usr/bin/env bash
# GCP development environment: the single START entry point. Git Bash on Windows. Every step is idempotent and safe to re-run.
#
#   scripts/gcp/deploy.sh start [--from STEP]   provision or restore the environment and verify it
#   scripts/gcp/deploy.sh status                read-only health report (scripts/gcp/status.sh)
#   scripts/gcp/deploy.sh plan                  refresh the plan and print its summary; changes nothing
#   scripts/gcp/deploy.sh apply                 apply the reviewed plan; needs LSK_APPROVED_PLAN=<sha256 of tfplan.txt>
#   scripts/gcp/deploy.sh verify                public HTTPS, shared login and demo data
#
# Steps in order: preflight cidr plan apply access addons databases images helm dns certs verify report
# Resume a failed run with --from <step>; steps before it are skipped and nothing is recreated.
# Exit codes: 0 done; 2 a manual DNS change is needed (records are printed); 3 plan approval needed; other = failed step.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
cd "$ROOT"

STEPS=(preflight cidr plan apply access addons databases images helm dns certs verify report)
ENV_ROOT="infrastructure/gcp/environments/$LSK_ENV"

step_preflight() {
  for t in helm kubectl gcloud docker python3 curl git jq; do
    command -v "$t" >/dev/null 2>&1 || die "missing tool: $t"
  done
  command -v terraform >/dev/null 2>&1 || echo "note: host terraform not used; Terraform runs in the pinned container (scripts/gcp/tf.sh)"
  docker info >/dev/null 2>&1 || die "Docker is not running (needed for Terraform and image builds)"
  [[ -f "$ENV_ROOT/backend.hcl" ]] || die "missing $ENV_ROOT/backend.hcl (copy backend.hcl.example; local only)"
  [[ -f "$ENV_ROOT/terraform.tfvars" ]] || die "missing $ENV_ROOT/terraform.tfvars (copy the example; local only)"
  local account project
  account="$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"
  project="$(gcloud config get-value project 2>/dev/null)"
  [[ -n "$account" ]] || die "no active gcloud account (run gcloud auth login)"
  [[ "$project" == "$LSK_GCP_PROJECT_ID" ]] || die "active gcloud project '$project' is not $LSK_GCP_PROJECT_ID (gcloud config set project)"
  gcloud billing projects describe "$LSK_GCP_PROJECT_ID" --format='value(billingEnabled)' | grep -qi true || die "billing is not enabled on the project"
  echo "ok: account, project, billing, docker"
}

step_cidr() {
  bash scripts/gcp/reconcile-admin-cidr.sh --apply
}

step_plan() {
  load_demo_password
  tf fmt -check -recursive ../.. >/dev/null
  tf init -reconfigure -backend-config=backend.hcl -input=false -no-color >/dev/null
  tf validate -no-color >/dev/null
  tf plan -input=false -no-color -var-file=terraform.tfvars -out=tfplan.binary >/dev/null
  tf show -no-color tfplan.binary > "$ENV_ROOT/tfplan.txt"
  local summary; summary="$(grep -E '^Plan:|^No changes' "$ENV_ROOT/tfplan.txt" || true)"
  echo "plan: ${summary:-no summary line}"
  bash scripts/gcp/check-production-safeguards.sh "$ENV_ROOT/tfplan.txt" >/dev/null
  if grep -q '^No changes' "$ENV_ROOT/tfplan.txt"; then
    echo "nothing to apply"
    return 0
  fi
  echo "review the plan: $ENV_ROOT/tfplan.txt"
  echo "approve with: LSK_APPROVED_PLAN=$(sha256sum "$ENV_ROOT/tfplan.txt" | cut -d' ' -f1) scripts/gcp/deploy.sh start --from apply"
  if [[ "${LSK_APPROVED_PLAN:-}" != "$(sha256sum "$ENV_ROOT/tfplan.txt" | cut -d' ' -f1)" ]]; then
    echo "approval required before apply"
    exit 3
  fi
}

step_apply() {
  load_demo_password
  if [[ ! -f "$ENV_ROOT/tfplan.binary" ]] || grep -q '^No changes' "$ENV_ROOT/tfplan.txt" 2>/dev/null; then
    echo "no pending changes; apply skipped"
    return 0
  fi
  local expected; expected="$(sha256sum "$ENV_ROOT/tfplan.txt" | cut -d' ' -f1)"
  [[ "${LSK_APPROVED_PLAN:-}" == "$expected" ]] || die "LSK_APPROVED_PLAN does not match the reviewed plan summary"
  tf apply -input=false -no-color tfplan.binary
  tf output -json > "$ENV_ROOT/outputs.json"
  rm -f "$ENV_ROOT/tfplan.binary"
}

step_access()    { bash scripts/gcp/cluster-access.sh; }
step_addons()    { bash scripts/gcp/platform-addons.sh "$LSK_ENV"; }
step_databases() { bash scripts/gcp/bootstrap-databases.sh "$LSK_ENV"; }
step_images()    { bash scripts/gcp/build-push.sh "$LSK_IMAGE_TAG"; }

step_helm() {
  bash scripts/gcp/render-values.sh "$LSK_ENV" "$LSK_IMAGE_TAG"
  bash scripts/gcp/helm-deploy.sh "$LSK_ENV"
  bash scripts/gcp/tests/test-ingress.sh
}

# Every host must resolve to its reserved static address. A mismatch is a manual GoDaddy change, so the step prints the
# records and waits a bounded time for them to propagate. Only then does it stop with exit 2.
dns_matches() {
  local app ok=0
  for app in $APPS; do
    [[ "$(public_a_record "$app.$LSK_DOMAIN")" == "$(reserved_ip "$app")" ]] || ok=1
  done
  return $ok
}

step_dns() {
  say "DNS records (GoDaddy, $LSK_DOMAIN, A records, TTL 300)"
  local app
  for app in $APPS; do printf '  %-10s %-26s -> %s\n' "$app" "$app.$LSK_DOMAIN" "$(reserved_ip "$app")"; done
  if wait_until 60 10 dns_matches; then echo "public DNS matches the reserved addresses"; return 0; fi
  echo "public DNS does not yet match. Create or correct the A records above at GoDaddy (do not change other records),"
  echo "then re-run: scripts/gcp/deploy.sh start --from dns   (DNS checks wait up to 20 minutes per run)"
  wait_until 1200 30 dns_matches || exit 2
  echo "public DNS now matches"
}

certs_active() {
  local n
  n="$(kubectl get managedcertificate -A -o jsonpath='{range .items[*]}{.status.certificateStatus}{"\n"}{end}' | grep -c '^Active$' || true)"
  [[ "$n" == "7" ]]
}

ingress_addresses_present() {
  [[ "$(kubectl get ingress -A -o jsonpath='{range .items[*]}{.status.loadBalancer.ingress[0].ip}{"\n"}{end}' | grep -cE '^[0-9.]+$' || true)" == "7" ]]
}

step_certs() {
  say "load balancers and managed certificates (bounded wait, up to 45 minutes)"
  wait_until 2700 60 ingress_addresses_present || die "not all seven ingresses have a load balancer address; see docs/gcp/TROUBLESHOOTING.md"
  wait_until 2700 60 certs_active || { kubectl get managedcertificate -A; die "certificates not all Active; see docs/gcp/TROUBLESHOOTING.md"; }
  echo "seven load balancers and seven certificates are ready"
}

step_verify() {
  say "public HTTPS and shared login"
  bash scripts/gcp/verify-demo-logins.sh "$LSK_DEMO_PASSWORD_FILE"
}

step_report() {
  local out="$LSK_PLANS_DIR/acceptance-$(date +%Y%m%d-%H%M%S).txt"
  bash scripts/gcp/status.sh > "$out" 2>&1 || true
  say "acceptance report written (protected, outside the repository): $out"
  grep -E '^(RESULT|  (ok|FAIL|WARN))' "$out" || true
}

run_from() {
  local from="$1" started=0 step
  for step in "${STEPS[@]}"; do
    [[ "$step" == "$from" ]] && started=1
    (( started )) || continue
    say "step: $step"
    "step_$step"
  done
}

cmd="${1:?usage: deploy.sh <start [--from STEP]|status|plan|apply|verify>}"
shift || true
case "$cmd" in
  start)
    from="preflight"
    if [[ "${1:-}" == "--from" ]]; then from="${2:?--from needs a step name}"; fi
    [[ " ${STEPS[*]} " == *" $from "* ]] || die "unknown step: $from (steps: ${STEPS[*]})"
    started_at=$(date +%s)
    run_from "$from"
    echo; echo "done: start (elapsed $(( $(date +%s) - started_at )) s)"
    ;;
  status) bash scripts/gcp/status.sh "$@" ;;
  plan)   step_preflight; bash scripts/gcp/reconcile-admin-cidr.sh; step_plan ;;
  apply)  step_apply ;;
  verify) step_verify ;;
  *) die "unknown command: $cmd" ;;
esac
