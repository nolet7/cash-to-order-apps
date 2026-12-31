#!/usr/bin/env bash
# Detect the current public IP and reconcile it with the GKE control-plane allowlist and the local Terraform value.
# Dry run by default. With --apply it updates the live allowlist (single /32, nothing wider) when a cluster exists, and always
# the local tfvars copy, so a cluster created later (after a teardown) starts with the current address.
# Usage: scripts/gcp/reconcile-admin-cidr.sh [--apply]
set -euo pipefail
source "$(dirname "$0")/lib.sh"
MODE="${1:-dry-run}"
TFVARS="$ENV_DIR/terraform.tfvars"

ip="$(curl -s --max-time 20 https://checkip.amazonaws.com | tr -d '\r\n')"
[[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "could not detect public IP" >&2; exit 1; }
want="$ip/32"
echo "current public IP: $ip"

if gcloud container clusters describe "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" >/dev/null 2>&1; then
  live="$(gcloud container clusters describe "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" \
    --format='value(masterAuthorizedNetworksConfig.cidrBlocks[].cidrBlock)' | tr ';' ' ')"
  echo "cluster allowlist: ${live:-empty}"
  if [[ "$live" == "$want" ]]; then
    echo "allowlist matches the current address"
  elif [[ "$MODE" == "--apply" ]]; then
    gcloud container clusters update "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" \
      --enable-master-authorized-networks --master-authorized-networks "$want" --quiet >/dev/null
    echo "allowlist updated to $want"
  else
    echo "dry run: would set the allowlist to $want (re-run with --apply)"
  fi
else
  echo "no cluster $LSK_CLUSTER (fresh or torn-down environment): the allowlist is set from terraform.tfvars when it is created"
fi

if [[ -f "$TFVARS" ]]; then
  current_tf="$(grep -E '^admin_cidrs' "$TFVARS" || true)"
  if [[ "$current_tf" == *"\"$want\""* ]]; then
    echo "terraform.tfvars already has $want"
  elif [[ "$MODE" == "--apply" ]]; then
    python3 -c "import re,sys; p=sys.argv[1]; s=open(p).read(); s=re.sub(r'^admin_cidrs\s*=.*$', 'admin_cidrs        = [\"'+sys.argv[2]+'\"]', s, flags=re.M); open(p,'w').write(s)" "$TFVARS" "$want"
    echo "terraform.tfvars updated to $want (local, git-ignored)"
  else
    echo "dry run: would update admin_cidrs in $TFVARS"
  fi
else
  echo "no local $TFVARS; create it from terraform.tfvars.example"
fi
