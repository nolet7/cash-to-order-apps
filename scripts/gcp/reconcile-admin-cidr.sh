#!/usr/bin/env bash
# Detect the current public IP and reconcile it with the GKE control-plane allowlist and the local Terraform value.
# Dry run by default. With --apply it updates the live allowlist (single /32, nothing wider) and the local tfvars copy.
# Usage: scripts/gcp/reconcile-admin-cidr.sh [--apply]
set -euo pipefail
MODE="${1:-dry-run}"
: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID}"
: "${LSK_CLUSTER:=lsk-development}"
: "${LSK_GCP_ZONE:=us-central1-a}"
TFVARS="infrastructure/gcp/environments/development/terraform.tfvars"

ip="$(curl -s --max-time 20 https://checkip.amazonaws.com | tr -d '\r\n')"
[[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "could not detect public IP" >&2; exit 1; }
want="$ip/32"
echo "current public IP: $ip"

live="$(gcloud container clusters describe "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" \
  --format='value(masterAuthorizedNetworksConfig.cidrBlocks[].cidrBlock)' | tr ';' ' ')"
echo "cluster allowlist: ${live:-empty}"

if [[ "$live" == "$want" ]]; then
  echo "allowlist matches the current address"
else
  echo "allowlist differs from $want"
  if [[ "$MODE" == "--apply" ]]; then
    gcloud container clusters update "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" \
      --enable-master-authorized-networks --master-authorized-networks "$want" --quiet >/dev/null
    echo "allowlist updated to $want"
  else
    echo "dry run: would set the allowlist to $want (re-run with --apply)"
  fi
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
