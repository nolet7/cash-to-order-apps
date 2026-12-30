#!/usr/bin/env bash
# Read-only status of the GCP development environment: infrastructure, cluster, addresses, certificates, secrets, releases,
# pods, public DNS, HTTPS, shared login and billable inventory. Changes nothing. Add --drift to also run a plan (no apply).
# Usage: scripts/gcp/status.sh [--drift]
set -uo pipefail
source "$(dirname "$0")/lib.sh"

fails=0
ok()   { printf '  ok    %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; fails=$((fails + 1)); }
warn() { printf '  WARN  %s\n' "$*"; }

echo "LSK GCP environment status: project $LSK_GCP_PROJECT_ID, environment $LSK_ENV, $(date -u '+%Y-%m-%d %H:%M UTC')"

say "identity and cluster"
[[ "$(gcloud config get-value project 2>/dev/null)" == "$LSK_GCP_PROJECT_ID" ]] && ok "active project" || bad "active project differs"
cluster_status="$(gcloud container clusters describe "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" --format='value(status)' 2>/dev/null)"
[[ "$cluster_status" == "RUNNING" ]] && ok "GKE cluster $LSK_CLUSTER RUNNING" || bad "GKE cluster status: ${cluster_status:-not found}"
ready_nodes="$(kubectl get nodes --no-headers 2>/dev/null | awk '$2=="Ready"' | wc -l)"
(( ready_nodes >= 1 )) && ok "$ready_nodes node(s) Ready" || bad "no Ready nodes (or cluster unreachable from this machine)"

say "static addresses, ingress and load balancers"
for app in $APPS; do
  ip="$(reserved_ip "$app")"
  if [[ -z "$ip" ]]; then bad "$app: reserved address missing"; continue; fi
  live="$(kubectl get ingress -n "lsk-$app" "$app" -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null)"
  [[ "$live" == "$ip" ]] && ok "$app ingress $ip" || bad "$app ingress address '${live:-none}' differs from reserved $ip"
done

say "managed certificates and secrets"
for app in $APPS; do
  st="$(kubectl get managedcertificate -n "lsk-$app" "$app-cert" -o jsonpath='{.status.certificateStatus}' 2>/dev/null)"
  [[ "$st" == "Active" ]] && ok "$app certificate Active" || bad "$app certificate: ${st:-not found}"
  es="$(kubectl get externalsecret -n "lsk-$app" -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)"
  [[ "$es" == "True" ]] && ok "$app external secret synchronised" || bad "$app external secret not Ready"
done

say "releases and pods"
for app in $APPS; do
  rel="$(helm -n "lsk-$app" status "$app" -o json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["info"]["status"])' 2>/dev/null)"
  [[ "$rel" == "deployed" ]] && ok "$app release deployed" || bad "$app release: ${rel:-not found}"
done
not_running="$(kubectl get pods -A --no-headers 2>/dev/null | awk '$4!="Running" && $4!="Completed"' | wc -l)"
(( not_running == 0 )) && ok "all pods Running or Completed" || bad "$not_running pod(s) not Running"

say "public DNS and HTTPS"
for app in $APPS; do
  host="$app.$LSK_DOMAIN"
  dns="$(public_a_record "$host")"
  [[ "$dns" == "$(reserved_ip "$app")" ]] && ok "$host resolves to its reserved address" || bad "$host resolves to '${dns:-nothing}'"
  h="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "https://$host/healthz")"
  r="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "https://$host/readyz")"
  [[ "$h" == "200" && "$r" == "200" ]] && ok "$host health $h, readiness $r" || bad "$host health $h, readiness $r"
done

say "shared login (read-only sign-in, no data written)"
if [[ -f "$LSK_DEMO_PASSWORD_FILE" ]] && bash "$(dirname "$0")/verify-demo-logins.sh" "$LSK_DEMO_PASSWORD_FILE" >/dev/null 2>&1; then
  ok "shared demo login accepted on all seven hosts"
else
  bad "shared demo login check failed or password file missing (run scripts/gcp/verify-demo-logins.sh for details)"
fi

if [[ "${1:-}" == "--drift" ]]; then
  say "Terraform drift (plan only)"
  load_demo_password
  tf init -reconfigure -backend-config=backend.hcl -input=false -no-color >/dev/null 2>&1
  rc=0
  tf plan -input=false -no-color -detailed-exitcode -var-file=terraform.tfvars -out=drift.binary >/dev/null 2>&1 || rc=$?
  case "$rc" in
    0) ok "no drift" ;;
    2) bad "drift present: run scripts/gcp/deploy.sh plan" ;;
    *) bad "drift check could not complete (plan exit $rc)" ;;
  esac
  rm -f "$ENV_DIR/drift.binary"
fi

say "billable inventory (estimate from docs/gcp/COST_72H.md)"
echo "  GKE nodes:            $(kubectl get nodes --no-headers 2>/dev/null | wc -l) (node pool bills per VM hour)"
echo "  Cloud SQL instance:   $(gcloud sql instances describe "lsk-${LSK_ENV}-pg" --project "$LSK_GCP_PROJECT_ID" --format='value(state)' 2>/dev/null || echo none)"
echo "  Load balancer rules:  $(gcloud compute forwarding-rules list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' 2>/dev/null | wc -l)"
echo "  Reserved addresses:   $(gcloud compute addresses list --global --project "$LSK_GCP_PROJECT_ID" --format='value(name)' 2>/dev/null | wc -l)"
echo "  Persistent disks:     $(kubectl get pvc -A --no-headers 2>/dev/null | wc -l) claim(s)"
echo "  Running estimate:     about \$10-12 per day while the environment runs (see docs/gcp/COST_72H.md)"

echo
if (( fails == 0 )); then echo "RESULT: healthy, no failed checks"; else echo "RESULT: $fails check(s) failed"; fi
exit 0
